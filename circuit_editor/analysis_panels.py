"""Floating gate-angle sweep and its computational-basis picker."""

import colorsys
import tkinter as tk
from tkinter import simpledialog, ttk

import numpy as np
from PIL import Image, ImageDraw

from .artwork import GATE_FILL, MUTED, SURFACE
from .line_plot import ANGLES, LinePlot
from .model import Circuit
from .simulator import scan_angle

LEGEND_PAGE = 24
BASIS_PAGE = 24
CURVE_COLORS = ('#77b8ff', '#ffa46f', '#74e1be', '#f790c2', '#f5da73', '#ab9afa',
                '#53d4e8', '#ffa1a5', '#a9e282', '#d1afff', '#f4b077', '#80daf3')


def curve_color(index):
    if index < len(CURVE_COLORS):
        return CURVE_COLORS[index]
    hue = (0.61803398875 * index) % 1.0
    saturation = 0.48 + 0.17 * (index % 3)
    rgb = colorsys.hsv_to_rgb(hue, saturation, 0.83 + 0.07 * (index % 3))
    return '#{:02x}{:02x}{:02x}'.format(*(round(channel * 255) for channel in rgb))


def _render_curves(sweep, indices):
    width, height = 1001, 501
    image = Image.new('RGBA', (width, height))
    draw = ImageDraw.Draw(image)
    coefficients = sweep.coefficients[:, indices]
    upper = coefficients[0].real + 2 * np.abs(coefficients[1:]).sum(axis=0)
    order = np.argsort(upper, kind='stable')
    visible = indices[order[upper[order] * (height - 1) >= 0.5]]
    if visible.size < indices.size:
        draw.line((0, height - 1, width - 1, height - 1), fill=MUTED, width=2)
    x = np.linspace(0, width - 1, len(ANGLES))
    for start in range(0, visible.size, 128):
        batch = visible[start:start + 128]
        for index, values in zip(batch, sweep.probabilities(ANGLES, batch)):
            y = (1 - values) * (height - 1)
            draw.line(list(zip(x, y)), fill=curve_color(int(index)), width=3)
    return image


class BasisDialog(simpledialog.Dialog):
    def __init__(self, parent, count, selection):
        self.bits = count
        self.draft = selection.copy()
        self.indices = np.arange(len(selection))
        self.page = 0
        super().__init__(parent, title='修改基态')

    def body(self, parent):
        self.configure(background=SURFACE)
        parent.configure(background=SURFACE)
        controls = ttk.Frame(parent)
        controls.pack(fill='x')
        ttk.Label(controls, text='按前缀筛选').pack(side='left', padx=(0, 5))
        self.prefix = ttk.Entry(controls, width=18)
        self.prefix.pack(side='left')
        self.prefix.bind('<KeyRelease>', self._filter)
        self.prefix.bind('<Return>', self._filter)
        ttk.Button(controls, text='全选', style='Compact.TButton', command=lambda: self._set(True)).pack(
            side='right')
        ttk.Button(controls, text='清空', style='Compact.TButton', command=lambda: self._set(False)).pack(
            side='right', padx=5)
        self.grid_area = ttk.Frame(parent, width=max(350, 3 * (9 * (self.bits + 2) + 25)), height=192)
        self.grid_area.pack(fill='x', pady=8)
        self.grid_area.grid_propagate(False)
        for column in range(3):
            self.grid_area.columnconfigure(column, weight=1)
        navigation = ttk.Frame(parent)
        navigation.pack(fill='x')
        self.previous = ttk.Button(navigation, text='‹', style='Compact.TButton', command=lambda: self._step(-1))
        self.previous.pack(side='left')
        self.page_label = ttk.Label(navigation)
        self.page_label.pack(side='left', padx=6)
        self.following = ttk.Button(navigation, text='›', style='Compact.TButton', command=lambda: self._step(1))
        self.following.pack(side='left')
        self.count_label = ttk.Label(navigation)
        self.count_label.pack(side='right')
        self._draw_page()
        return self.prefix

    def buttonbox(self):
        box = ttk.Frame(self)
        box.pack(fill='x', padx=8, pady=(0, 8))
        ttk.Button(box, text='应用', command=self.ok, style='Primary.TButton').pack(side='right')
        ttk.Button(box, text='取消', command=self.cancel).pack(side='right', padx=(0, 6))
        self.bind('<Return>', self.ok)
        self.bind('<Escape>', self.cancel)

    def _filter(self, _event=None):
        prefix = self.prefix.get().strip()
        if set(prefix) - {'0', '1'} or len(prefix) > self.bits:
            self.indices = np.empty(0, dtype=np.intp)
        elif prefix:
            remaining = self.bits - len(prefix)
            start = int(prefix, 2) << remaining
            self.indices = np.arange(start, start + (1 << remaining))
        else:
            self.indices = np.arange(len(self.draft))
        self.page = 0
        self._draw_page()
        return 'break'

    def _set(self, value):
        self.draft[self.indices] = value
        self._draw_page()

    def _toggle(self, index, checked):
        self.draft[index] = checked.get()
        self._count()

    def _count(self):
        self.count_label.configure(text=f'已选 {np.count_nonzero(self.draft)} 个基态')

    def _step(self, offset):
        self.page += offset
        self._draw_page()

    def _draw_page(self):
        for widget in self.grid_area.winfo_children():
            widget.destroy()
        self.boxes = []
        pages = max(1, (len(self.indices) + BASIS_PAGE - 1) // BASIS_PAGE)
        self.page = min(max(self.page, 0), pages - 1)
        start = self.page * BASIS_PAGE
        for position, index in enumerate(self.indices[start:start + BASIS_PAGE]):
            selected = tk.BooleanVar(self, bool(self.draft[index]))
            self.boxes.append(selected)
            ttk.Checkbutton(self.grid_area, text=f'|{index:0{self.bits}b}⟩', variable=selected,
                            command=lambda i=index, checked=selected: self._toggle(i, checked)).grid(
                row=position // 3, column=position % 3, sticky='w', padx=5)
        self.page_label.configure(text=f'{self.page + 1} / {pages} 页')
        self.previous.state(['disabled'] if self.page == 0 else ['!disabled'])
        self.following.state(['disabled'] if self.page + 1 == pages else ['!disabled'])
        self._count()

    def apply(self):
        self.result = self.draft


class AngleWindow(tk.Toplevel):
    def __init__(self, editor, gate_id):
        root = editor.root
        super().__init__(root, background=SURFACE)
        self.withdraw()
        self.editor = editor
        self.future = None
        self.poll_id = None
        self.sweep = None
        self.selection = None
        self.indices = np.empty(0, dtype=np.intp)
        self.legend_page = 0
        self.focused = None
        gate = editor.circuit.gates[gate_id]
        self.title(f'角度扫描 · {gate.kind} · 线路末端')
        self.transient(root)
        width = max(610, round(root.winfo_width() * 2 / 3))
        height = max(380, round(root.winfo_height() * 2 / 3))
        x = root.winfo_rootx() + (root.winfo_width() - width) // 2
        y = root.winfo_rooty() + (root.winfo_height() - height) // 2
        self.geometry(f'{width}x{height}{x:+d}{y:+d}')
        self.minsize(600, 360)

        content = ttk.Frame(self, padding=12)
        content.pack(fill='both', expand=True)
        toolbar = ttk.Frame(content)
        toolbar.pack(fill='x', pady=(0, 8))
        ttk.Label(toolbar, text='线路末端布居', style='PanelTitle.TLabel', background=SURFACE).pack(side='left')
        self.modify = ttk.Button(toolbar, text='修改基态…', command=self._modify)
        self.modify.pack(side='right')
        self.modify.state(['disabled'])
        footer = ttk.Frame(content)
        footer.pack(fill='x', side='bottom', pady=(8, 0))
        self.message = tk.StringVar(self, '正在计算角度扫描…')
        ttk.Label(footer, textvariable=self.message).pack(side='left')
        self.readout = tk.StringVar(self)
        ttk.Label(footer, textvariable=self.readout).pack(side='right')

        legend_panel = ttk.Frame(content, padding=(10, 0, 0, 0))
        legend_panel.pack(side='right', fill='y')
        ttk.Label(legend_panel, text='计算基态').pack(anchor='w', pady=(0, 4))
        nav = ttk.Frame(legend_panel)
        nav.pack(side='bottom', fill='x', pady=(4, 0))
        self.previous = ttk.Button(nav, text='‹', style='Compact.TButton', command=lambda: self._step_legend(-1))
        self.previous.pack(side='left')
        self.following = ttk.Button(nav, text='›', style='Compact.TButton', command=lambda: self._step_legend(1))
        self.following.pack(side='right')
        self.page_label = ttk.Label(nav)
        self.page_label.pack(side='left', expand=True)
        self.legend = tk.Listbox(legend_panel, width=max(12, len(editor.circuit.initial) + 5), font='TkFixedFont',
                                 background=SURFACE, highlightthickness=0, borderwidth=0,
                                 selectbackground=GATE_FILL, exportselection=False, activestyle='none')
        scrollbar = ttk.Scrollbar(legend_panel, orient='vertical', command=self.legend.yview)
        scrollbar.pack(side='right', fill='y')
        self.legend.configure(yscrollcommand=scrollbar.set)
        self.legend.pack(side='left', fill='both', expand=True)
        self.legend.bind('<<ListboxSelect>>', self._focus_curve)
        self.plot = LinePlot(content, lower=0, ordinate='布居概率', abscissa='门角度')
        self.plot.pack(side='left', expand=True, fill='both')
        self.plot.rest_angle = gate.degrees if 0 <= gate.degrees <= 360 else None
        self.plot.angle = self.plot.rest_angle
        self.plot.on_read = self._read_value
        self.bind('<Escape>', lambda _event: self.destroy())
        self.deiconify()
        self.wait_visibility()
        self.grab_set()
        snapshot = Circuit.from_json(editor.circuit.to_json())
        self._submit(scan_angle, (snapshot, editor.compact.get(), gate_id), self._ready)

    def _submit(self, operation, arguments, ready):
        self._cancel()
        self.future = self.editor.executor.submit(operation, *arguments)
        self.poll_id = self.after(30, self._poll, ready)

    def _poll(self, ready):
        self.poll_id = None
        if not self.future.done():
            self.poll_id = self.after(30, self._poll, ready)
            return
        future, self.future = self.future, None
        try:
            result = future.result()
        except Exception as error:
            self.message.set(f'计算失败：{error}')
        else:
            ready(result)

    def _cancel(self):
        if self.poll_id is not None:
            self.after_cancel(self.poll_id)
            self.poll_id = None
        if self.future is not None:
            self.future.cancel()
            self.future = None

    def destroy(self):
        self._cancel()
        if self.editor.inspector.angle_scan is self:
            self.editor.inspector.angle_scan = None
        super().destroy()

    def _ready(self, sweep):
        self.sweep = sweep
        self.selection = np.ones(1 << len(sweep.qubits), dtype=bool)
        self.modify.state(['!disabled'])
        self._apply_selection(self.selection)

    def _modify(self):
        dialog = BasisDialog(self, len(self.sweep.qubits), self.selection)
        if not self.winfo_exists():
            return
        self.grab_set()
        if dialog.result is not None:
            self._apply_selection(dialog.result)

    def _apply_selection(self, selection):
        self.selection = selection
        self.indices = np.flatnonzero(selection)
        if self.focused is not None and not self.selection[self.focused]:
            self.focused = None
        self.legend_page = 0
        self._draw_legend()
        self.plot.set_raster(None)
        self._update_focus()
        if self.indices.size:
            self.message.set('正在更新曲线…')
            self._submit(_render_curves, (self.sweep, self.indices), self._show_curves)
        else:
            self._cancel()
            self.message.set('通过「修改基态」选择曲线')

    def _show_curves(self, image):
        self.plot.set_raster(image)
        order = ' '.join(f'q{qubit}' for qubit in self.sweep.qubits)
        self.message.set(f'{len(self.indices)} 条曲线  ·  位序 {order}')

    def _step_legend(self, change):
        self.legend_page += change
        self._draw_legend()

    def _draw_legend(self):
        self.legend.delete(0, 'end')
        pages = max(1, (len(self.indices) + LEGEND_PAGE - 1) // LEGEND_PAGE)
        self.legend_page = min(max(0, self.legend_page), pages - 1)
        start = self.legend_page * LEGEND_PAGE
        items = self.indices[start:start + LEGEND_PAGE]
        for row, index in enumerate(items):
            self.legend.insert('end', f'━  {self._label(index)}')
            color = curve_color(int(index))
            self.legend.itemconfigure(row, foreground=color, selectforeground=color)
            if self.focused == index:
                self.legend.selection_set(row)
        self.page_label.configure(text=f'{self.legend_page + 1} / {pages}' if pages > 1 else '')
        self.previous.state(['disabled'] if self.legend_page == 0 else ['!disabled'])
        self.following.state(['disabled'] if self.legend_page + 1 == pages else ['!disabled'])

    def _label(self, index):
        return f'|{index:0{len(self.sweep.qubits)}b}⟩'

    def _focus_curve(self, _event):
        selected = self.legend.curselection()
        if selected:
            self.focused = self.indices[self.legend_page * LEGEND_PAGE + selected[0]]
            self._update_focus()

    def _update_focus(self):
        if self.focused is None:
            self.plot.set_curve(None)
        else:
            index = int(self.focused)
            self.plot.set_curve(self.sweep.probabilities(ANGLES, index)[0], curve_color(index))

    def _read_value(self, angle, value):
        text = '' if angle is None else f'{angle:g}°'
        if value is not None and self.focused is not None:
            text += f'   {self._label(self.focused)}   {value:.1%}'
        self.readout.set(text)
