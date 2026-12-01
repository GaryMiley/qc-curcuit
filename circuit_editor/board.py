"""Scrollable circuit drawing and canvas hit testing."""

from bisect import bisect_left
from itertools import accumulate
import tkinter as tk
from tkinter import font, ttk

from .artwork import (ACCENT, BORDER, GATE_BORDER, GATE_FILL, INK, MUTED, PAPER, PHASE_BORDER, PHASE_FILL,
                      PHASE_INK, SELECTION, SELECTION_FILL,
                      TWO_BORDER, TWO_FILL, TWO_INK, WIRE, Symbols, draw_gate_label, gate_font)
from .gates import DIRECTIONAL, GATES, PHASE_GATES
from .model import Node


class Board(ttk.Frame):
    FIRST_NODE = 146
    FIRST_ROW = 59
    COLUMN = 150
    ROW = 67
    HIT_RADIUS = 14
    HEADER_Y = 21

    def __init__(self, parent, editor):
        super().__init__(parent, padding=(1, 1, 0, 0))
        self.editor = editor
        self.canvas = tk.Canvas(self, background=PAPER, highlightthickness=0,
                                takefocus=True, width=850, height=200)
        self.symbols = Symbols(self.canvas)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        x_scroll = ttk.Scrollbar(self, orient='horizontal', command=self.canvas.xview)
        y_scroll = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        x_scroll.grid(row=1, column=0, sticky='ew')
        y_scroll.grid(row=0, column=1, sticky='ns')
        self.canvas.configure(xscrollcommand=x_scroll.set, yscrollcommand=y_scroll.set)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas.bind('<Button-1>', self._on_click)
        self.canvas.bind('<MouseWheel>', self._scroll)
        self.canvas.bind('<Shift-MouseWheel>', self._scroll_horizontal)
        self.rows = {}
        self.layers = ()
        self.clicks = {}
        self.zoom = 1.0
        self.gate_scale = 1.0
        self.column_width = self.COLUMN
        self.row_height = self.ROW
        self.custom_widths = {}
        self.boundaries = (self.FIRST_NODE,)
        self.column_resize = None
        self.canvas.bind('<B1-Motion>', self._resize_column)
        self.canvas.bind('<ButtonRelease-1>', self._finish_resize)
        self.canvas.bind('<Motion>', self._show_resize_cursor)
        self.canvas.bind('<Control-MouseWheel>', self._zoom_scroll)
        if self.tk.call('tk', 'windowingsystem') == 'aqua':
            self.canvas.bind('<Command-MouseWheel>', self._zoom_scroll)
        self.fonts = {}
        for name in ('TkSmallCaptionFont', 'TkFixedFont', 'TkHeadingFont', 'TkDefaultFont'):
            self.fonts[name] = font.nametofont(name, root=self).copy()
        self.gate_font = gate_font(self)
        self.gate_subscript = gate_font(self, size=7)

    def set_view(self, zoom, gate_scale, column_width, row_height):
        if self.column_width != column_width:
            self.custom_widths.clear()
        if (self.zoom, self.gate_scale) != (zoom, gate_scale):
            self.symbols.images.clear()
        self.zoom = zoom
        self.gate_scale = gate_scale
        self.column_width = column_width
        self.row_height = row_height
        self.draw()

    def _zoom_scroll(self, event):
        self.editor.zoom_by(10 if event.delta > 0 else -10)
        return 'break'

    @property
    def symbol_scale(self):
        return self.zoom * self.gate_scale

    def _scale(self, value):
        return max(1, round(value * self.zoom))

    def _symbol(self, value):
        return max(1, round(value * self.symbol_scale))

    def _minimum_column(self):
        return max(100, round(124 * self.gate_scale))

    def _column_at(self, x):
        index = bisect_left(self.boundaries, x)
        return min((max(0, index - 1), min(index, len(self.boundaries) - 1)),
                   key=lambda i: abs(self.boundaries[i] - x))

    def _resize_handle(self, x, y):
        column = self._column_at(x)
        if (column and self._scale(36) <= y < self.first_row - self._scale(6)
                and abs(x - self.boundaries[column]) <= 8):
            return column
        return None

    def _show_resize_cursor(self, event):
        handle = self._resize_handle(self.canvas.canvasx(event.x), self.canvas.canvasy(event.y))
        node = self.node_at_screen(event.x_root, event.y_root)
        self.canvas.configure(cursor='sb_h_double_arrow' if handle else 'hand2' if node else '')

    def _resize_column(self, event):
        if self.column_resize is None:
            return
        column, start_x, width = self.column_resize
        delta = (self.canvas.canvasx(event.x) - start_x) / self.zoom
        self.custom_widths[column] = max(self._minimum_column(), min(600, round(width + delta)))
        self.draw()

    def _finish_resize(self, _event):
        self.column_resize = None

    def _scroll(self, event):
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')
        return 'break'

    def _scroll_horizontal(self, event):
        self.canvas.xview_scroll(-1 if event.delta > 0 else 1, 'units')
        return 'break'

    def node_position(self, node):
        return (self.boundaries[node.boundary], self.first_row + self.rows[node.qubit] * self.row_step)

    def node_at_screen(self, screen_x, screen_y):
        canvas = self.canvas
        x, y = screen_x - canvas.winfo_rootx(), screen_y - canvas.winfo_rooty()
        if not (0 <= x < canvas.winfo_width() and 0 <= y < canvas.winfo_height()):
            return None
        x, y = canvas.canvasx(x), canvas.canvasy(y)
        boundary = self._column_at(x)
        row = round((y - self.first_row) / self.row_step)
        if 0 <= boundary <= len(self.layers) and 0 <= row < len(self.rows):
            node = Node(tuple(self.rows)[row], boundary)
            nx, ny = self.node_position(node)
            if max(abs(x - nx), abs(y - ny)) <= self._scale(self.HIT_RADIUS):
                return node
        return None

    def _on_click(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        handle = self._resize_handle(x, y)
        if handle:
            width = (self.boundaries[handle] - self.boundaries[handle - 1]) / self.zoom
            self.column_resize = (handle, x, width)
            return
        column = self._column_at(x)
        mode = self.editor.select_mode.get()
        if (mode in ('column', 'inspect') and 0 <= column <= len(self.layers)
                and abs(y - self._scale(self.HEADER_Y)) <= self._scale(12)
                and abs(x - self.boundaries[column]) <= self._scale(20)):
            if mode == 'inspect':
                self.editor.inspect(column)
            else:
                self.editor.select_column(column)
            return
        node = self.node_at_screen(event.x_root, event.y_root)
        if node is not None:
            self.editor.click_node(node)
            return
        for item in reversed(self.canvas.find_overlapping(x, y, x, y)):
            if item in self.clicks:
                action, target = self.clicks[item]
                if action == 'initial':
                    self.editor.click_initial(target)
                else:
                    self.editor.click_gate(target)
                return

    def draw(self):
        canvas = self.canvas
        canvas.delete('all')
        self.clicks.clear()
        circuit = self.editor.circuit
        self.rows = {qubit: index for index, qubit in enumerate(circuit.initial)}
        self.layers = circuit.layers(self.editor.compact.get())
        depth = len(self.layers)
        widths = (self._scale(max(self._minimum_column(), self.custom_widths.get(i, self.column_width)))
                  for i in range(1, depth + 1))
        self.initial_x = self._scale(max(91, 33 + 28 * self.gate_scale))
        first_node = self.initial_x + self._scale(max(55, 35 * self.gate_scale + 12))
        self.boundaries = tuple(accumulate(widths, initial=first_node))
        self.first_row = self._scale(max(self.FIRST_ROW, 44 + 24 * self.gate_scale - 9))
        self.row_step = self._scale(max(self.row_height, 58 * self.gate_scale))
        for name, face in self.fonts.items():
            size = font.nametofont(name, root=self).cget('size')
            scale = self.symbol_scale if name in ('TkHeadingFont', 'TkDefaultFont') else self.zoom
            face.configure(size=max(7, round(abs(size) * scale)) * (1 if size > 0 else -1))
        self.gate_font.configure(size=max(7, self._symbol(10)))
        self.gate_subscript.configure(size=max(5, self._symbol(7)))
        self.editor.circuit_summary.configure(
            text=f'{len(self.rows)} 比特 · {len(circuit.gates)} 门 · {depth} 层')
        end_x = self.boundaries[-1]
        end_y = self.first_row + (len(self.rows) - 1) * self.row_step
        canvas.configure(scrollregion=(0, 0, end_x + self._scale(75), end_y + self._symbol(60)))
        mode = self.editor.select_mode.get()
        for boundary in range(depth + 1):
            x = self.boundaries[boundary]
            current = boundary == self.editor.inspect_column
            selected = current or boundary in self.editor.selected
            color = SELECTION if selected else MUTED
            if current:
                canvas.create_rectangle(x - self._scale(11), self._scale(34),
                                        x + self._scale(11), end_y + self._scale(22),
                                        fill=SELECTION_FILL, width=0)
            canvas.create_line(x, self._scale(36), x, end_y + self._scale(22),
                               fill=color if selected else BORDER,
                               dash=(2, 3))
            if selected or mode in ('column', 'inspect'):
                self._chip(x, self._scale(self.HEADER_Y), self._scale(40), self._scale(24),
                           SELECTION_FILL if selected else GATE_FILL,
                           color if selected else GATE_BORDER)
            canvas.create_text(x, self._scale(self.HEADER_Y), text=str(boundary),
                               fill=color,
                               font=self.fonts['TkSmallCaptionFont'])
        for qubit, bit in circuit.initial.items():
            _, y = self.node_position(Node(qubit, 0))
            canvas.create_text(self._scale(19), y, anchor='w', text=f'q{qubit}', fill=INK,
                               font=self.fonts['TkFixedFont'])
            canvas.create_line(self.initial_x, y, end_x + self._scale(17), y, fill=WIRE, width=self._scale(2))
            face = self._chip(self.initial_x, y, self._symbol(46), self._symbol(46), GATE_FILL, GATE_BORDER)
            label = canvas.create_text(self.initial_x, y, text=f'|{bit}⟩', fill=ACCENT,
                                       font=self.fonts['TkHeadingFont'])
            for item in (face, label):
                self.clicks[item] = ('initial', qubit)
        for index, layer in enumerate(self.layers):
            x = (self.boundaries[index] + self.boundaries[index + 1]) / 2
            gates = [circuit.gates[gate_id] for gate_id in layer]
            two = [gate for gate in gates if GATES[gate.kind].arity == 2]
            for lane, gate in enumerate(two):
                offset = (lane - (len(two) - 1) / 2) * self._symbol(11)
                self._draw_two(gate, x + offset)
            for gate in gates:
                if GATES[gate.kind].arity == 1:
                    self._draw_single(gate, x)
        selected_nodes = dict.fromkeys(target for target in self.editor.selected if isinstance(target, Node))
        for node in (self.editor.edit_node, self.editor.edit_second_node, self.editor.pending_pair):
            if node is not None:
                selected_nodes[node] = None
        for node in selected_nodes:
            self._mark_node(node)

    def _mark_node(self, node):
        x, y = self.node_position(node)
        ring = self.symbols.dashed_ring(self._scale(11), SELECTION, self._scale(1))
        self.canvas.create_image(x, y, image=ring, tags='selected_node')

    def _chip(self, x, y, width, height, fill, border):
        image = self.symbols.image(width, height, self._scale(9), fill, border)
        return self.canvas.create_image(x, y, image=image)

    def _dot(self, x, y, radius, fill, border, tags=()):
        size = radius * 2 + 3
        image = self.symbols.image(size, size, 0, fill, border, 1.5, circle=True)
        return self.canvas.create_image(x, y, image=image, tags=tags)

    def _draw_single(self, gate, x):
        _, y = self.node_position(Node(gate.qubits[0], 0))
        width = 106 if gate.degrees is not None else 43
        colors = ((PHASE_INK, PHASE_FILL, PHASE_BORDER) if gate.kind in PHASE_GATES
                  else (INK, GATE_FILL if gate.kind != 'I' else PAPER, GATE_BORDER))
        self._gate_chip(gate, x, y, width, *colors)

    def _gate_chip(self, gate, x, y, width, color, fill, border):
        width = self._symbol(width)
        height = self._symbol(35)
        if gate.id == self.editor.edit_gate_id:
            self.canvas.create_rectangle(x-width/2-3, y-height/2-3, x+width/2+3, y+height/2+3,
                                         outline=SELECTION, dash=(3, 2))
        face = self._chip(x, y, width, height, fill, border)
        labels = draw_gate_label(self.canvas, x, y, gate.kind, color, self.gate_font, self.gate_subscript,
                                 degrees=gate.degrees, numbers=self.fonts['TkDefaultFont'])
        for item in (face, *labels):
            self.clicks[item] = ('gate', gate.id)

    def _draw_two(self, gate, x):
        canvas = self.canvas
        first, second = (self.node_position(Node(qubit, 0))[1] for qubit in gate.qubits)
        color = SELECTION if gate.id == self.editor.edit_gate_id else TWO_INK
        line = canvas.create_line(x, first, x, second, fill=color, width=self._scale(2))
        self.clicks[line] = ('gate', gate.id)
        for y in (first, second):
            if gate.kind == 'SWAP':
                size = self._symbol(5)
                for dy in (-size, size):
                    mark = canvas.create_line(x-size, y-dy, x+size, y+dy, fill=TWO_INK, width=self._scale(2))
                    self.clicks[mark] = ('gate', gate.id)
            else:
                endpoint = self._dot(x, y, self._symbol(5), TWO_INK, TWO_INK)
                self.clicks[endpoint] = ('gate', gate.id)
        if gate.kind in DIRECTIONAL:
            label_y = second
            if gate.kind == 'CNOT':
                endpoint = self._dot(x, second, self._symbol(9), TWO_FILL, TWO_INK)
                self.clicks[endpoint] = ('gate', gate.id)
                size = self._symbol(6)
                for dx, dy in ((size, 0), (0, size)):
                    mark = canvas.create_line(x-dx, second-dy, x+dx, second+dy, fill=TWO_INK)
                    self.clicks[mark] = ('gate', gate.id)
        else:
            label_y = max(first, second)
        if gate.degrees is None:
            text = canvas.create_text(x, label_y + self._symbol(18), text=gate.kind, fill=TWO_INK,
                                      font=self.gate_font)
            self.clicks[text] = ('gate', gate.id)
        else:
            label_center = label_y if gate.kind == 'CRX' else label_y + self._symbol(25)
            self._gate_chip(gate, x, label_center, 106, TWO_INK, TWO_FILL, TWO_BORDER)

    def highlight_drop(self, node):
        canvas = self.canvas
        canvas.delete('drop')
        if node is None:
            return
        x, y = self.node_position(node)
        height = self.first_row + (len(self.rows) - 1) * self.row_step + self._scale(21)
        canvas.create_line(x, self._scale(33), x, height, fill=SELECTION, width=2, dash=(4, 3), tags='drop')
        next_x = self.boundaries[node.boundary + 1] if node.boundary < len(self.layers) else x + self._scale(70)
        canvas.create_line(self.boundaries[0] - self._scale(20), y, (x + next_x) / 2, y,
                           fill=SELECTION, width=2, tags='drop')

    def reveal_column(self, column):
        x = self.boundaries[column]
        view_left = self.canvas.canvasx(0)
        width = self.canvas.winfo_width()
        if not view_left + 25 <= x <= view_left + width - 25:
            right = int(self.canvas.cget('scrollregion').split()[2])
            self.canvas.xview_moveto(max(0, x - width // 2) / right)
