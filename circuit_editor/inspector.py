"""Inline circuit editing controls for the right pane."""

import tkinter as tk
from tkinter import ttk

from .analysis_panels import AngleWindow
from .artwork import INK, PALETTE, draw_gate_label
from .choices import AngleChoices
from .gates import DIRECTIONAL, GATES, ROTATION_GATES


class Inspector(ttk.Frame):
    def __init__(self, parent, editor):
        super().__init__(parent, padding=(12, 11), style='Palette.TFrame')
        self.editor = editor
        self.grid_propagate(False)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        ttk.Label(self, text='参数调节区域', style='PanelTitle.TLabel').grid(row=0, column=0, sticky='w')
        self.body = ttk.Frame(self, style='Palette.TFrame')
        self.body.grid(row=1, column=0, sticky='new', pady=(13, 2))
        self.angle_scan = None
        self.wrap_width = 156
        self.body.bind('<Configure>', self._wrap_labels)
        self.clear()

    def _wrap_labels(self, event):
        if event.width > 1 and event.width != self.wrap_width:
            self.wrap_width = event.width
            for widget in self.body.winfo_children():
                if isinstance(widget, ttk.Label):
                    widget.configure(wraplength=self.wrap_width)

    def _reset(self):
        self.close_angle_scan()
        for widget in self.body.winfo_children():
            widget.destroy()

    def open_angle_scan(self, gate_id):
        if self.angle_scan is not None and self.angle_scan.winfo_exists():
            self.angle_scan.lift()
            return
        self.angle_scan = AngleWindow(self.editor, gate_id)

    def close_angle_scan(self):
        if self.angle_scan is not None:
            if self.angle_scan.winfo_exists():
                self.angle_scan.destroy()
            self.angle_scan = None

    def label(self, text, *, bold=False):
        label = ttk.Label(self.body, text=text, wraplength=self.wrap_width, justify='left',
                          style='PanelTitle.TLabel' if bold else 'Palette.TLabel')
        label.pack(anchor='w', pady=(0, 7))
        return label

    def clear(self):
        self._reset()
        self.label('点击线路上的门查看参数。')
        self.label('点击节点选择插入位置，再从左侧门库添加门。')

    def show_node(self, node):
        self._reset()
        self.label(f'节点 {node.label}', bold=True)
        self.label('从左侧门库选择要插入的门。')
        ttk.Checkbutton(self.body, text='批量添加单比特门', variable=self.editor.batch_add,
                        style='Palette.TCheckbutton').pack(anchor='w', pady=(0, 8))
        ttk.Button(self.body, text='插入空位 I', style='Panel.TButton',
                   command=lambda: self.editor.insert_gate(node, 'I')).pack(
            fill='x', pady=(4, 0))
        ttk.Button(self.body, text=f'删除 q{node.qubit}', style='Panel.TButton',
                   command=lambda: self.editor._remove_qubit(node.qubit)).pack(
            fill='x', pady=(4, 0))

    def show_gate(self, kind, qubits, column, degrees, *, apply, delete=None, gate_id=None):
        self._reset()
        if kind in ROTATION_GATES or kind == 'CRX':
            heading = ttk.Frame(self.body, style='Palette.TFrame')
            heading.pack(anchor='w', pady=(0, 7))
            canvas = tk.Canvas(heading, background=PALETTE, width=33, height=22, highlightthickness=0)
            canvas.pack(side='left')
            draw_gate_label(canvas, 16, 11, kind, INK, self.editor.palette_font, self.editor.palette_subscript)
            ttk.Label(heading, text=f'/  第 {column} 列', style='PanelTitle.TLabel').pack(side='left')
        else:
            self.label(f'{kind}  /  第 {column} 列', bold=True)
        reverse = tk.BooleanVar(self, False)
        operands = self.label('')

        def describe():
            shown = qubits[::-1] if reverse.get() else qubits
            if kind in DIRECTIONAL:
                operands.configure(text=f'控制 q{shown[0]}   →   目标 q{shown[1]}')
            else:
                operands.configure(text='作用比特  ' + '、'.join(f'q{qubit}' for qubit in shown))

        describe()
        if kind in DIRECTIONAL:
            ttk.Checkbutton(self.body, text='交换控制位与目标位', variable=reverse,
                            command=describe, style='Palette.TCheckbutton').pack(anchor='w', pady=(0, 8))
        angle = None
        if GATES[kind].angled:
            self.label('旋转角度（°）')
            angle = AngleChoices(self.body, degrees)
            angle.pack(fill='x')
        error_label = self.label('')
        error_label.configure(foreground='#ffadad')

        def submit():
            try:
                value = angle.value() if angle is not None else None
            except ValueError as error:
                error_label.configure(text=str(error))
                return
            apply(value, reverse.get())

        if angle is not None or kind in DIRECTIONAL or delete is None:
            ttk.Button(self.body, text='应用修改' if delete else '添加到线路', command=submit,
                       style='PanelPrimary.TButton').pack(fill='x')
        if gate_id is not None and angle is not None:
            ttk.Button(self.body, text='扫描角度 0°–360°', style='Panel.TButton',
                       command=lambda: self.open_angle_scan(gate_id)).pack(fill='x', pady=(7, 0))
        if delete is not None:
            ttk.Button(self.body, text='删除门', command=delete, style='Panel.TButton').pack(fill='x', pady=(7, 0))
