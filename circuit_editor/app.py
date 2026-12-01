"""Desktop window and editor interactions."""

import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import document, theme
from .artwork import (ACCENT, BORDER, GATE_BORDER, GATE_FILL, INK, PALETTE, PHASE_BORDER, PHASE_FILL,
                      TWO_BORDER, TWO_FILL, Symbols, draw_gate_label, gate_font)
from .board import Board
from .gates import BASIC_GATES, GATES, GLOBAL_GATES, ROTATION_GATES
from .inspector import Inspector
from .model import Circuit, Node
from .panels import GateDialog, Results
from .simulator import calculate

NAME = '量子线路编辑器'
PALETTE_MIN_WIDTH = 148
CENTER_MIN_WIDTH = 488
PARAMETER_MIN_WIDTH = 180
VIEW_CONTROLS = (
    ('缩放', 65, 180, 100, '%'),
    ('门大小', 75, 160, 100, '%'),
    ('列间距', 100, 280, Board.COLUMN, ''),
    ('行间距', 48, 145, Board.ROW, ''),
)


def _splitter(parent, orient):
    pane = tk.PanedWindow(parent, orient=orient, background=BORDER, sashwidth=11, sashpad=1,
                          sashrelief='flat', showhandle=True, handlesize=8, borderwidth=0,
                          relief='flat', opaqueresize=True)

    def center_handle(event):
        side = event.width if orient == 'vertical' else event.height
        position = max(0, side // 2 - 4)
        if int(pane.cget('handlepad')) != position:
            pane.configure(handlepad=position)

    pane.bind('<Configure>', center_handle)
    return pane


class Editor:
    def __init__(self, root):
        self.root = root
        self.circuit = Circuit()
        self._document = self.circuit.to_json()
        self._saved_document = self._document
        self._undo = []
        self._redo = []
        self.path = None
        self.dirty = False
        self.selected: dict[Node | int, None] = {}
        self.result = None
        self.pending_pair = None
        self.pair_kind = None
        self.edit_node = None
        self.edit_second_node = None
        self.edit_gate_id = None
        self.batch_add = tk.BooleanVar(root, False)
        self.drag_kind = None
        self.drag_origin = None
        self.drag = False
        self.armed_gate = None
        self.inspect_column = None
        self.inspect_tab = None
        self.future = None
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='circuit')
        self.compact = tk.BooleanVar(root, False)
        self.select_mode = tk.StringVar(root, '')
        self.include_final = tk.BooleanVar(root, True)
        self.view_values = [tk.IntVar(root, default) for _, _, _, default, _ in VIEW_CONTROLS]
        self.view_update = None
        self.status = tk.StringVar(root, '点击门和节点添加操作，也可把单比特门直接拖到线路上。')
        self.symbols = Symbols(root)
        self.palette_font = gate_font(root)
        self.palette_subscript = gate_font(root, size=7)
        self._build()
        self._title()
        self.board.draw()
        root.bind('<Escape>', self.cancel_action)
        for modifier in ('Control', 'Command') if root.tk.call('tk', 'windowingsystem') == 'aqua' else ('Control',):
            root.bind(f'<{modifier}-z>', self.undo)
            root.bind(f'<{modifier}-y>', self.redo)
            root.bind(f'<{modifier}-Shift-Z>', self.redo)
        root.bind('<Destroy>', self._shutdown, add='+')
        root.protocol('WM_DELETE_WINDOW', self.close)

    def _build(self):
        width = min(1460, round(self.root.winfo_screenwidth() * 0.94))
        height = min(770, round(self.root.winfo_screenheight() * 0.82))
        self.root.geometry(f'{width}x{height}')
        self.root.minsize(930, 570)
        theme.configure(self.root)
        shell = ttk.Frame(self.root, padding=(16, 12))
        shell.pack(expand=True, fill='both')
        header = ttk.Frame(shell)
        header.pack(fill='x', pady=(0, 11))
        ttk.Label(header, text='量子线路工作台', style='WorkbenchTitle.TLabel').pack(side='left')
        self.run_button = ttk.Button(header, text='运行仿真', command=self.start_calculation,
                                     style='Primary.TButton')
        self.run_button.pack(side='right')
        ttk.Button(header, text='保存', command=self.save).pack(side='right', padx=6)
        ttk.Button(header, text='打开', command=self.open).pack(side='right')

        workbench = self.workbench = _splitter(shell, 'horizontal')
        workbench.pack(fill='both', expand=True)
        palette = self.palette_panel = ttk.Frame(workbench, style='Palette.TFrame', padding=(11, 10))
        ttk.Label(palette, text='量子门', style='PanelTitle.TLabel').pack(anchor='w')
        self._build_palette(palette)
        center = self.center = ttk.Frame(workbench)
        self.inspector = Inspector(workbench, self)
        self.side_widths = (152, 190)
        workbench.add(center, minsize=CENTER_MIN_WIDTH, stretch='always')
        self._restore_side_panels()
        self._build_center(center)
        ttk.Label(shell, textvariable=self.status, padding=(2, 8, 0, 0)).pack(fill='x')

    def _build_palette(self, palette):
        gates_area = ttk.Frame(palette, style='Palette.TFrame')
        gates_area.pack(fill='x', pady=(8, 0))
        self.palette = {}
        groups = (
            ('基础门', BASIC_GATES, (GATE_FILL, GATE_BORDER)),
            ('旋转门', ROTATION_GATES, (PHASE_FILL, PHASE_BORDER)),
            ('两比特门', tuple(gate for gate, spec in GATES.items() if spec.arity == 2),
             (TWO_FILL, TWO_BORDER)),
        )
        for label, gates, colors in groups:
            group = ttk.Frame(gates_area, style='Palette.TFrame')
            group.pack(anchor='w', pady=(0, 7))
            ttk.Label(group, text=label, style='Palette.TLabel').pack(anchor='w', pady=(0, 4))
            row = ttk.Frame(group, style='Palette.TFrame')
            row.pack(anchor='w')
            for index, gate in enumerate(gates):
                tile = self._palette_tile(row, gate, *colors)
                tile.grid(row=index // 3, column=index % 3, padx=(0, 3), pady=(0, 3))
                if GATES[gate].arity == 1:
                    tile.bind('<ButtonPress-1>', lambda event, kind=gate: self.drag_start(event, kind))
                    tile.bind('<B1-Motion>', self.drag_move)
                    tile.bind('<ButtonRelease-1>', self.drag_end)
                else:
                    tile.bind('<Button-1>', lambda _event, kind=gate: self.arm_gate(kind))
                tile.bind('<Return>', lambda _event, kind=gate: self.arm_gate(kind))
                tile.bind('<space>', lambda _event, kind=gate: self.arm_gate(kind))
                self.palette[gate] = tile

        actions = ttk.Frame(palette, style='Palette.TFrame')
        actions.pack(side='bottom', fill='x')
        for label, command in (
            ('新建', self.new), ('另存为…', lambda: self.save(save_as=True)),
            ('导出线路图…', self.export_image), ('导出 QASM…', self.export_qasm),
            ('OpenQASM 编辑器', self.show_qasm),
        ):
            ttk.Button(actions, text=label, command=command, style='Compact.Panel.TButton').pack(fill='x', pady=(3, 0))

    def _build_center(self, center):
        heading = ttk.Frame(center, padding=(9, 6), style='Palette.TFrame')
        heading.pack(fill='x')
        heading.columnconfigure(2, weight=1)
        ttk.Label(heading, text='线路编辑', style='PanelTitle.TLabel').grid(row=0, column=0, sticky='w')
        self.focus_view = ttk.Button(heading, text='展开工作区', command=self._focus_view,
                                     style='Compact.Panel.TButton')
        self.focus_view.grid(row=0, column=3, sticky='e')
        self.circuit_summary = ttk.Label(heading, style='Palette.TLabel')
        self.circuit_summary.grid(row=0, column=2, sticky='e', padx=(3, 8))
        self._build_zoom(heading)
        controls = ttk.Frame(center)
        controls.pack(fill='x', pady=(0, 6))
        ttk.Button(controls, text='＋ 比特', command=self.add_qubit, style='Compact.TButton').pack(side='left')
        self.undo_button = ttk.Button(controls, text='撤销', command=self.undo, style='Compact.TButton')
        self.undo_button.pack(side='left', padx=(8, 2))
        self.redo_button = ttk.Button(controls, text='重做', command=self.redo, style='Compact.TButton')
        self.redo_button.pack(side='left')
        ttk.Checkbutton(controls, text='逐列查看', variable=self.select_mode, onvalue='inspect', offvalue='',
                        command=self.selection_mode_changed).pack(side='left', padx=(12, 0))
        self.inspect_previous = ttk.Button(controls, text='‹', width=3, command=lambda: self.step_inspect(-1))
        self.inspect_next = ttk.Button(controls, text='›', width=3, command=lambda: self.step_inspect(1))
        self.inspect_previous.pack(side='left', padx=(7, 2))
        self.inspect_next.pack(side='left')
        self.inspect_label = ttk.Label(controls)
        self.inspect_label.pack(side='left', padx=7)
        ttk.Checkbutton(controls, text='最简化图', variable=self.compact,
                        command=self.layout_changed).pack(side='right')
        self.view_button = ttk.Button(controls, text='画布设置', style='Compact.TButton',
                                      command=self._toggle_view_controls)
        self.view_button.pack(side='right', padx=(0, 8))
        self._history_buttons()
        self._build_view_controls(center)
        panes = self.panes = _splitter(center, 'vertical')
        panes.pack(fill='both', expand=True)
        self.board = Board(panes, self)
        panes.add(self.board, minsize=118, height=240, stretch='always')
        self._inspect_controls()
        lower = self.results_pane = ttk.Frame(panes, padding=(0, 4, 0, 0))
        panes.add(lower, minsize=252, height=300, stretch='never')
        result_heading = ttk.Frame(lower, style='Palette.TFrame', padding=(9, 5))
        result_heading.pack(fill='x', pady=(0, 5))
        ttk.Label(result_heading, text='仿真结果', style='PanelTitle.TLabel').pack(side='left')
        options = ttk.Frame(result_heading, style='Palette.TFrame')
        options.pack(side='right')
        for mode, label in (('node', '选择节点'), ('column', '选择整列')):
            ttk.Checkbutton(options, text=label, variable=self.select_mode, onvalue=mode, offvalue='',
                            style='Choice.TCheckbutton',
                            command=self.selection_mode_changed).pack(side='left', padx=(0, 4))
        self.calculate_button = ttk.Button(options, text='计算', command=self.start_calculation,
                                           style='Compact.Panel.TButton')
        self.calculate_button.pack(
            side='left', padx=(5, 8))
        ttk.Checkbutton(options, text='计算全线路结果', variable=self.include_final, style='Palette.TCheckbutton',
                        command=self.output_changed).pack(side='left')
        self.results = Results(lower)
        self.results.pack(fill='both', expand=True)

    def _focus_view(self):
        if len(self.workbench.panes()) == 3:
            self.side_widths = self.palette_panel.winfo_width(), self.inspector.winfo_width()
            self.workbench.forget(self.palette_panel)
            self.workbench.forget(self.inspector)
            self.focus_view.configure(text='还原三栏')
        else:
            self._restore_side_panels()
            self.focus_view.configure(text='展开工作区')

    def _restore_side_panels(self):
        left, right = self.side_widths
        self.workbench.add(self.palette_panel, before=self.center, minsize=PALETTE_MIN_WIDTH,
                           width=left, stretch='never')
        self.workbench.add(self.inspector, after=self.center, minsize=PARAMETER_MIN_WIDTH,
                           width=right, stretch='never')

    def _build_zoom(self, heading):
        group = ttk.Frame(heading, style='Palette.TFrame', padding=(8, 0, 3, 0))
        group.grid(row=0, column=1)
        name, minimum, maximum, default, suffix = VIEW_CONTROLS[0]
        value = self.view_values[0]
        label = ttk.Label(group, text=f'{name} {default}{suffix}', width=9, style='Palette.TLabel')
        label.pack(side='left')
        self.zoom_slider = ttk.Scale(group, from_=minimum, to=maximum, length=88,
                                     variable=value, style='Palette.Horizontal.TScale')
        self.zoom_slider.pack(side='left')
        self._bind_view_value(value, label, name, suffix)

    def _bind_view_value(self, value, label, name, suffix):
        def update(*_args):
            label.configure(text=f'{name} {value.get()}{suffix}')
            self._queue_view()

        value.trace_add('write', update)

    def _build_view_controls(self, center):
        self.view_controls = ttk.Frame(center, padding=(7, 4))
        settings = zip(self.view_values[1:], VIEW_CONTROLS[1:])
        for index, (value, (name, minimum, maximum, default, suffix)) in enumerate(settings):
            row, column = divmod(index, 2)
            self.view_controls.columnconfigure(column, weight=1)
            group = ttk.Frame(self.view_controls)
            group.grid(row=row, column=column, sticky='ew', padx=(0, 10), pady=2)
            label = ttk.Label(group, width=12, text=f'{name} {default}{suffix}')
            label.pack(side='left')
            ttk.Scale(group, from_=minimum, to=maximum, variable=value).pack(side='left', expand=True, fill='x')
            self._bind_view_value(value, label, name, suffix)
        ttk.Button(self.view_controls, text='重置', command=self._reset_view,
                   style='Compact.TButton').grid(row=0, column=2, rowspan=2)
        ttk.Label(self.view_controls, text='拖动列号下方的虚线可调整这一列的宽度。').grid(
            row=2, column=0, columnspan=3, sticky='w', pady=(2, 0))

    def _toggle_view_controls(self):
        if self.view_controls.winfo_manager():
            self.view_controls.pack_forget()
            self.view_button.configure(text='画布设置')
            self.root.minsize(930, 570)
        else:
            self.root.minsize(930, 640)
            self.view_controls.pack(fill='x', before=self.panes)
            self.view_button.configure(text='收起设置')

    def _reset_view(self):
        self.board.custom_widths.clear()
        for variable, (_, _, _, default, _) in zip(self.view_values, VIEW_CONTROLS):
            variable.set(default)

    def zoom_by(self, step):
        zoom = self.view_values[0]
        _, minimum, maximum, _, _ = VIEW_CONTROLS[0]
        zoom.set(max(minimum, min(maximum, zoom.get() + step)))

    def _queue_view(self):
        if self.view_update is None:
            self.view_update = self.root.after_idle(self._apply_view)

    def _apply_view(self):
        self.view_update = None
        zoom, gate_size, columns, rows = (value.get() for value in self.view_values)
        self.board.set_view(zoom / 100, gate_size / 100, columns, rows)

    def _palette_tile(self, parent, gate, fill, border):
        width = 46 if len(gate) >= 4 else 33
        tile = tk.Canvas(parent, width=width, height=34, background=PALETTE,
                         highlightthickness=1, highlightbackground=PALETTE, highlightcolor=ACCENT,
                         takefocus=True, cursor='hand2')
        tile.create_image(width // 2, 17, image=self.symbols.image(width, 34, 9, fill, border))
        draw_gate_label(tile, width / 2, 17, gate, INK, self.palette_font, self.palette_subscript)
        return tile

    def _title(self):
        label = self.path.name if self.path else '未命名线路'
        self.root.title(f'{NAME} · {label}{" *" if self.dirty else ""}')

    def _confirm_discard(self):
        return not self.dirty or messagebox.askyesno('放弃更改', '线路有未保存的更改。放弃更改？',
                                                      parent=self.root)

    def _replace(self, circuit, path=None):
        self.circuit, self.path, self.dirty = circuit, path, False
        self._document = self._saved_document = circuit.to_json()
        self._undo.clear()
        self._redo.clear()
        self._history_buttons()
        self.compact.set(False)
        self.include_final.set(True)
        self.board.canvas.xview_moveto(0)
        self.board.canvas.yview_moveto(0)
        self.layout_changed()
        self._title()

    def new(self):
        if self._confirm_discard():
            self._replace(Circuit())

    def open(self):
        filename = filedialog.askopenfilename(parent=self.root, filetypes=[
            ('量子线路', ('*.json', '*.qasm')), ('线路 JSON', '*.json'), ('OpenQASM 3', '*.qasm')])
        if not filename:
            return
        path = Path(filename)
        try:
            if path.suffix.lower() == '.qasm':
                from . import qasm
                with path.open(encoding='utf-8-sig') as stream:
                    circuit = qasm.loads(stream.read(1_000_001))
            else:
                circuit = document.load(path)
        except (OSError, ValueError) as error:
            messagebox.showerror('打开失败', str(error), parent=self.root)
            return
        if self._confirm_discard():
            if path.suffix.lower() == '.qasm':
                self._replace(circuit)
                self.status.set(f'已导入 {path.name}，可保存为线路 JSON。')
            else:
                self._replace(circuit, path)

    def export_image(self):
        from .export_image import save as save_image

        filename = filedialog.asksaveasfilename(parent=self.root, defaultextension='.svg',
                                                filetypes=[('SVG 矢量图', '*.svg'), ('PNG 图片', '*.png')])
        if filename:
            try:
                save_image(Path(filename), self.circuit, self.compact.get())
            except (OSError, ValueError) as error:
                messagebox.showerror('导出失败', str(error), parent=self.root)
            else:
                self.status.set(f'已导出 {Path(filename).name}')

    def export_qasm(self):
        from . import qasm

        filename = filedialog.asksaveasfilename(parent=self.root, defaultextension='.qasm',
                                                filetypes=[('OpenQASM 3', '*.qasm')])
        if filename:
            try:
                Path(filename).write_text(qasm.dumps(self.circuit, self.compact.get()), encoding='utf-8')
            except (OSError, ValueError) as error:
                messagebox.showerror('导出失败', str(error), parent=self.root)
            else:
                self.status.set(f'已导出 {Path(filename).name}')

    def show_qasm(self):
        from . import qasm
        from .artwork import PAPER

        window = tk.Toplevel(self.root, background=PALETTE)
        window.title('OpenQASM 3')
        window.transient(self.root)
        content = ttk.Frame(window, padding=12)
        content.pack(expand=True, fill='both')
        text = tk.Text(content, background=PAPER, foreground=INK, insertbackground=INK,
                       selectbackground=GATE_FILL, selectforeground=INK,
                       font='TkFixedFont', width=64, height=23, wrap='none', padx=10, pady=8)
        text.insert('1.0', qasm.dumps(self.circuit, self.compact.get()))
        scroll = ttk.Scrollbar(content, orient='vertical', command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        text.grid(row=0, column=0, sticky='nsew')
        scroll.grid(row=0, column=1, sticky='ns')
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)

        def apply():
            try:
                circuit = qasm.loads(text.get('1.0', 'end-1c'))
            except ValueError as error:
                messagebox.showerror('无法应用代码', str(error), parent=window)
                return
            self.circuit = circuit
            self._changed()
            self.status.set('已应用 OpenQASM 线路')
            window.destroy()

        ttk.Button(content, text='应用到线路', command=apply).grid(row=1, column=0, sticky='e', pady=(8, 0))
        window.grab_set()
        text.focus_set()

    def save(self, save_as=False):
        path = self.path
        if path is None or save_as:
            filename = filedialog.asksaveasfilename(parent=self.root, defaultextension='.json',
                                                    filetypes=[('量子线路', '*.json')])
            if not filename:
                return
            path = Path(filename)
        try:
            document.save(path, self.circuit)
        except OSError as error:
            messagebox.showerror('保存失败', str(error), parent=self.root)
            return
        self.path, self.dirty = path, False
        self._saved_document = self._document
        self._title()
        self.status.set(f'已保存 {path.name}')

    def close(self):
        if self._confirm_discard():
            self.root.destroy()

    def _shutdown(self, event):
        if event.widget is self.root:
            self.executor.shutdown(wait=False, cancel_futures=True)

    def _reset_result(self):
        if self.future is not None:
            self.future.cancel()
            self.future = None
        self.run_button.state(['!disabled'])
        self.result = None
        self.results.clear()

    def layout_changed(self):
        self.pending_pair = self.pair_kind = None
        self.drag_kind = None
        self.armed_gate = None
        self._clear_edit_selection()
        self.inspect_column = None
        self.inspect_tab = None
        self._inspect_controls()
        self.selected.clear()
        self.select_mode.set('')
        self._reset_result()
        self.board.draw()
        self.status.set('点击节点插门，或使用「选择节点」查看中间态。')

    def _changed(self):
        self._undo.append(self._document)
        self._undo = self._undo[-60:]
        self._redo.clear()
        self._document = self.circuit.to_json()
        self._refresh_document()

    def _refresh_document(self):
        self.dirty = self._document != self._saved_document
        self._history_buttons()
        self._title()
        self.layout_changed()

    def _history_buttons(self):
        self.undo_button.state(['!disabled' if self._undo else 'disabled'])
        self.redo_button.state(['!disabled' if self._redo else 'disabled'])

    def _restore_history(self, source, destination, status):
        if source:
            destination.append(self._document)
            self._document = source.pop()
            self.circuit = Circuit.from_json(self._document)
            self._refresh_document()
            self.status.set(status)
        return 'break'

    def undo(self, _event=None):
        return self._restore_history(self._undo, self._redo, '已撤销')

    def redo(self, _event=None):
        return self._restore_history(self._redo, self._undo, '已重做')

    def add_qubit(self):
        try:
            qubit = self.circuit.add_qubit()
        except ValueError as error:
            self.status.set(str(error))
            return
        self._changed()
        self.status.set(f'已添加 q{qubit}')

    def toggle_initial(self, qubit):
        self.circuit.toggle_initial(qubit)
        self._changed()
        self.status.set(f'q{qubit} 初态为 |{self.circuit.initial[qubit]}⟩')

    def click_initial(self, qubit):
        if not self.select_mode.get() and self.pending_pair is None:
            self.toggle_initial(qubit)

    def _remove_qubit(self, qubit):
        if len(self.circuit.initial) == 1:
            self.status.set('至少保留一个比特')
            return
        affected = [f'第 {gate.column} 列 {gate.kind}（' +
                    '、'.join(f'q{operand}' for operand in gate.qubits) + '）'
                    for gate in self.circuit.gates.values() if qubit in gate.qubits]
        if affected and not messagebox.askyesno(
                '删除比特', f'删除 q{qubit} 会同时删除以下 {len(affected)} 道门：\n\n'
                + '\n'.join(affected[:15]) + (f'\n…另有 {len(affected) - 15} 道门'
                                            if len(affected) > 15 else ''), parent=self.root):
            return
        self.circuit.remove_qubit(qubit)
        self._changed()

    def _clear_edit_selection(self):
        self.edit_node = self.edit_second_node = self.edit_gate_id = None
        self.batch_add.set(False)
        self.inspector.clear()

    def click_node(self, node):
        if self.select_mode.get() == 'node':
            self.select_node(node)
            return
        if self.select_mode.get() in ('column', 'inspect'):
            self.status.set('请点击画布上方的列号。')
            return
        if self.pending_pair is not None:
            self.finish_pair(node)
            return
        if self.armed_gate is not None:
            kind, self.armed_gate = self.armed_gate, None
            self._place_gate(node, kind)
            return
        self.edit_gate_id = None
        self.edit_node = node
        self.edit_second_node = None
        self.batch_add.set(False)
        self.inspector.show_node(node)
        self.board.draw()

    def _place_gate(self, node, kind):
        if GATES[kind].arity == 2:
            if len(self.circuit.initial) >= 2:
                self.start_pair(node, kind)
            else:
                self.status.set('请先添加第二个比特。')
        elif self.batch_add.get() and kind in GLOBAL_GATES:
            self.insert_global(node, kind)
        elif GATES[kind].angled:
            self.edit_gate_id = None
            self.edit_node = node
            self.edit_second_node = None
            self.inspector.show_gate(
                kind, (node.qubit,), node.boundary + 1, None,
                apply=lambda degrees, _reverse: self.insert_gate(node, kind, degrees=degrees),
            )
            self.board.draw()
        else:
            self.insert_gate(node, kind)

    def start_pair(self, node, kind):
        self.edit_gate_id = None
        self.edit_node = self.edit_second_node = None
        self.inspector.clear()
        self.pending_pair, self.pair_kind = node, kind
        self.board.draw()
        self.status.set(f'{kind} · 在节点 {node.label} 同列点击第二个比特。Esc 取消。')

    def finish_pair(self, second):
        first, kind = self.pending_pair, self.pair_kind
        if first.boundary != second.boundary or first.qubit == second.qubit:
            self.status.set('请选择同列的另一个比特。Esc 取消。')
            return
        self.pending_pair = self.pair_kind = None
        self.edit_node = first
        self.edit_second_node = second
        self.board.draw()
        self.inspector.show_gate(
            kind, (first.qubit, second.qubit), first.boundary + 1, None,
            apply=lambda degrees, reverse: self.insert_gate(
                first, kind, second=second.qubit, degrees=degrees, reverse=reverse),
        )

    def insert_global(self, node, kind):
        dialog = GateDialog(self.root, kind, tuple(self.circuit.initial), choose_targets=True)
        if dialog.result is not None:
            _, degrees, _ = dialog.result
            self.insert_gate(node, kind, targets=dialog.targets, degrees=degrees)

    def insert_gate(self, node, kind, *, second=None, targets=None, degrees=None, reverse=False):
        try:
            gate_id = self.circuit.insert(node, kind, second=second, targets=targets, degrees=degrees,
                                          reverse=reverse, compact=self.compact.get())
        except ValueError as error:
            self.status.set(str(error))
            return
        self._changed()
        self.status.set(f'已添加 {kind}')
        if targets is None:
            self.click_gate(gate_id)
        return gate_id

    def click_gate(self, gate_id):
        if self.select_mode.get() or self.pending_pair is not None:
            return
        gate = self.circuit.gates[gate_id]
        self.armed_gate = self.edit_node = self.edit_second_node = None
        self.edit_gate_id = gate_id
        self.inspector.show_gate(
            gate.kind, gate.qubits, self.circuit.positions(self.compact.get())[gate_id], gate.degrees,
            apply=lambda degrees, reverse: self._edit_gate(gate_id, degrees, reverse),
            delete=lambda: self._delete_gate(gate_id),
            gate_id=gate_id,
        )
        self.board.draw()

    def _edit_gate(self, gate_id, degrees, reverse):
        gate = self.circuit.gates[gate_id]
        if gate.degrees != degrees or reverse:
            self.circuit.edit_gate(gate_id, degrees, reverse)
            self._changed()
            self.click_gate(gate_id)
        self.status.set('已应用修改。')

    def _delete_gate(self, gate_id):
        self.circuit.remove_gate(gate_id)
        self._changed()
        self.status.set('已删除门。')

    def drag_start(self, event, kind):
        if not self.select_mode.get() and self.pending_pair is None:
            self.drag_kind = kind
            self.drag_origin = event.x_root, event.y_root
            self.drag = False

    def arm_gate(self, kind):
        if self.select_mode.get() or self.pending_pair is not None:
            return
        if self.edit_node is not None:
            self._place_gate(self.edit_node, kind)
            return
        self.armed_gate = kind
        self.status.set(f'{kind} · 点击线路上要插入门的节点。Esc 取消。')

    def drag_move(self, event):
        if self.drag_kind is None:
            return
        x, y = self.drag_origin
        if abs(x - event.x_root) + abs(y - event.y_root) >= 5:
            self.drag = True
        if self.drag:
            self.board.highlight_drop(self.board.node_at_screen(event.x_root, event.y_root))

    def drag_end(self, event):
        kind = self.drag_kind
        self.drag_kind = None
        self.board.highlight_drop(None)
        if kind is None:
            return
        node = self.board.node_at_screen(event.x_root, event.y_root)
        if self.drag and node is not None:
            self.armed_gate = None
            self._place_gate(node, kind)
        elif not self.drag:
            self.arm_gate(kind)
        else:
            self.status.set('将单比特门拖到列虚线与比特线的交点。')

    def cancel_action(self, _event=None):
        self.drag_kind = None
        self.select_mode.set('')
        self.selection_mode_changed()
        self.status.set('已退出当前操作')

    def selection_mode_changed(self):
        self.pending_pair = self.pair_kind = None
        self.armed_gate = None
        self._clear_edit_selection()
        if self.select_mode.get() == 'inspect':
            self.inspect(0)
            return
        if self.inspect_column is not None:
            self._reset_result()
        self.inspect_column = None
        self.inspect_tab = None
        self._inspect_controls()
        self.board.draw()
        hints = {
            'node': '点击虚线与比特线的交点选取节点，再点一次取消。',
            'column': '点击列号选取所有比特的联合布居，再点一次取消。',
            '': '已退出选择。',
        }
        self.status.set(hints[self.select_mode.get()])

    def _inspect_controls(self):
        column = self.inspect_column
        depth = len(self.board.layers)
        self.inspect_previous.state(['!disabled' if column is not None and column > 0 else 'disabled'])
        self.inspect_next.state(['!disabled' if column is not None and column < depth else 'disabled'])
        self.inspect_label.configure(text=f'{column} / {depth} 列' if column is not None else '')

    def inspect(self, column):
        if self.select_mode.get() != 'inspect':
            return
        self.inspect_column = max(0, min(column, len(self.board.layers)))
        tab_id = self.results.select()
        if tab_id and self.result is not None:
            self.inspect_tab = self.results.tab(tab_id, 'text')
        self.board.draw()
        self.board.reveal_column(self.inspect_column)
        self._inspect_controls()
        self._run((), (self.inspect_column,), False, inspect_locals=True)

    def step_inspect(self, step):
        if self.inspect_column is not None:
            self.inspect(self.inspect_column + step)

    def select_node(self, node):
        if not node.selectable(len(self.board.layers)):
            self.status.set('末端由「计算全线路结果」控制。')
            return
        self._toggle_selection(node)

    def select_column(self, column):
        self._toggle_selection(column)

    def _toggle_selection(self, target):
        if target in self.selected:
            del self.selected[target]
        else:
            self.selected[target] = None
        self.board.draw()
        self.output_changed()

    def output_changed(self):
        self._reset_result()
        self.status.set('计算选项已更新，点击「计算」查看结果。')

    def start_calculation(self):
        if self.inspect_column is not None:
            self.inspect(self.inspect_column)
            return
        nodes = tuple(target for target in self.selected if isinstance(target, Node))
        columns = tuple(target for target in self.selected if isinstance(target, int))
        include_final = self.include_final.get()
        if not self.selected and not include_final:
            self._reset_result()
            self.status.set('没有选中节点')
            return
        self._run(nodes, columns, include_final)

    def _run(self, nodes, columns, include_final, inspect_locals=False):
        self._reset_result()
        snapshot = Circuit.from_json(self.circuit.to_json())
        self.future = self.executor.submit(calculate, snapshot, self.compact.get(), nodes, include_final,
                                           columns, inspect_locals=inspect_locals)
        self.run_button.state(['disabled'])
        self.status.set('正在计算…')
        self.root.after(30, self._poll, self.future, tuple(snapshot.initial), nodes)

    def _poll(self, future, qubits, nodes):
        if self.future is not future:
            return
        if not future.done():
            self.root.after(30, self._poll, future, qubits, nodes)
            return
        self.future = None
        self.run_button.state(['!disabled'])
        try:
            self.result = future.result()
        except Exception as error:
            self.status.set(f'计算失败：{error}')
            return
        self.results.display(self.result, qubits, nodes, preferred=self.inspect_tab)
        self.status.set('计算完成')


def main():
    root = tk.Tk()
    if root.tk.call('tk', 'windowingsystem') == 'aqua':
        root.tk.call('tk', 'appname', NAME)
    Editor(root)
    root.mainloop()
