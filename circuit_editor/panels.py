"""Gate parameter dialog and paginated result views."""

import csv
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import numpy as np

from .artwork import ACCENT, GATE_FILL, MUTED, SURFACE
from .choices import AngleChoices, choices
from .gates import DIRECTIONAL, GATES
from .line_plot import ANGLES, LinePlot
from .population_chart import PopulationChart
from .simulator import parity_oscillation
from .state_views import QSphere

PAGE_SIZE = 200
CHART_PAGE_SIZE = 16
NUMERIC_DECIMALS = 4
PARITY_VIEW = 'Parity Oscillation'


class GateDialog(simpledialog.Dialog):
    def __init__(self, parent, kind, qubits, degrees=None, editing=False, choose_targets=False):
        self.kind = kind
        self.qubits = qubits
        self.degrees = degrees
        self.editing = editing
        self.choose_targets = choose_targets
        self.targets = qubits
        super().__init__(parent, title=f'{kind} 参数')

    def body(self, parent):
        self.delete = False
        self.reverse = tk.BooleanVar(parent, False)
        self.error = tk.StringVar(parent)
        caption = ' · '.join(f'q{qubit}' for qubit in self.qubits)
        if self.kind in DIRECTIONAL:
            caption = f'控制 q{self.qubits[0]} → 目标 q{self.qubits[1]}'
        if self.choose_targets:
            ttk.Label(parent, text=f'批量添加 {self.kind} · 选择比特').pack(anchor='w', pady=(0, 8))
            self._target_controls(parent)
        else:
            ttk.Label(parent, text=f'{self.kind}   {caption}', wraplength=330).pack(anchor='w', pady=(0, 8))
        if self.kind in DIRECTIONAL:
            ttk.Checkbutton(parent, text='交换控制位与目标位', variable=self.reverse).pack(anchor='w')
        if GATES[self.kind].angled:
            ttk.Label(parent, text='角度（°）').pack(anchor='w', pady=(7, 4))
            self.angle = AngleChoices(parent, self.degrees)
            self.angle.pack(fill='x')
        ttk.Label(parent, textvariable=self.error, foreground='#ffadad').pack(anchor='w', pady=(5, 0))
        return None

    def _target_controls(self, parent):
        grid = ttk.Frame(parent)
        grid.pack(fill='x')
        self.target_vars = {qubit: tk.BooleanVar(parent, True) for qubit in self.qubits}
        for index, (qubit, variable) in enumerate(self.target_vars.items()):
            ttk.Checkbutton(grid, text=f'q{qubit}', variable=variable).grid(
                row=index // 4, column=index % 4, sticky='w', padx=(0, 10), pady=2)
        buttons = ttk.Frame(parent)
        buttons.pack(fill='x', pady=(4, 0))
        ttk.Button(buttons, text='全选', command=lambda: self._set_targets(True)).pack(side='left')
        ttk.Button(buttons, text='清空', command=lambda: self._set_targets(False)).pack(side='left', padx=5)

    def _set_targets(self, selected):
        for variable in self.target_vars.values():
            variable.set(selected)

    def buttonbox(self):
        buttons = ttk.Frame(self, padding=(8, 2, 8, 8))
        if self.editing:
            ttk.Button(buttons, text='删除门', command=self.remove).pack(side='left', padx=3)
        ttk.Button(buttons, text='取消', command=self.cancel).pack(side='right', padx=3)
        ttk.Button(buttons, text='确定', command=self.ok).pack(side='right', padx=3)
        self.bind('<Return>', self.ok)
        self.bind('<Escape>', self.cancel)
        buttons.pack(fill='x')

    def remove(self):
        self.result = ('delete', None, False)
        self.cancel()

    def validate(self):
        if self.choose_targets:
            self.targets = tuple(qubit for qubit, variable in self.target_vars.items() if variable.get())
            if not self.targets:
                self.error.set('请至少选择一个比特')
                return False
        value = None
        if GATES[self.kind].angled:
            try:
                value = self.angle.value()
            except ValueError as error:
                self.error.set(str(error))
                return False
        self.result = ('apply', value, self.reverse.get())
        return True


def number(value, *, decimals=None):
    if decimals is not None:
        rendered = f'{value:.{decimals}f}'
        return rendered.lstrip('-') if float(rendered) == 0 else rendered
    return f'{value:.8g}' if value else '0'


def amplitude(value, *, decimals=None):
    real = number(value.real, decimals=decimals)
    imaginary = number(value.imag, decimals=decimals)
    zero = number(0, decimals=decimals)
    if imaginary == zero:
        return real
    if real == zero:
        return f'{imaginary}i'
    sign = '' if imaginary.startswith('-') else '+'
    return f'{real}{sign}{imaginary}i'


class Results(ttk.Notebook):
    def __init__(self, parent):
        super().__init__(parent, height=255)
        self.placeholder = ttk.Frame(self, padding=16, style='Result.TFrame')
        ttk.Label(self.placeholder, text='点击「计算」查看结果。', style='Result.TLabel').pack(anchor='w')
        self.add(self.placeholder, text='结果')
        self._tables = []
        self._local_preferences = {}

    def clear(self):
        for widget in self._tables:
            self.forget(widget)
            widget.destroy()
        self._tables.clear()
        self.add(self.placeholder, text='结果')
        self.select(self.placeholder)

    def _tab(self, label):
        tab = ttk.Frame(self, padding=8, style='Result.TFrame')
        self._tables.append(tab)
        self.add(tab, text=label)
        return tab

    @staticmethod
    def _toolbar(tab):
        bar = ttk.Frame(tab, padding=(4, 3))
        bar.pack(fill='x', pady=(0, 6))
        return bar

    @staticmethod
    def _tree(parent, columns, widths):
        table = ttk.Treeview(parent, columns=columns, show='headings', height=7)
        scroll = ttk.Scrollbar(parent, orient='vertical', command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        table.pack(side='left', expand=True, fill='both')
        for name, width in zip(columns, widths):
            table.heading(name, text=name)
            table.column(name, width=width, minwidth=62, anchor='w')
        return table

    def _local(self, title, rows):
        tab = self._tab(title)
        labels, matrices = zip(*rows)
        header = self._toolbar(tab)
        last_label = self._local_preferences.get(title)
        selector = tk.StringVar(header, last_label if last_label in labels else labels[0])

        details = ttk.Frame(tab, style='Result.TFrame')
        details.pack(side='right', anchor='n', padx=(14, 10))
        probabilities = ttk.Label(details, foreground=ACCENT, style='Result.TLabel')
        probabilities.pack(anchor='w', pady=(0, 7))
        ttk.Label(details, text='约化密度矩阵 ρ', style='Result.TLabel').pack(anchor='w')
        matrix = ttk.Frame(details, style='Result.TFrame')
        matrix.pack(fill='x', pady=(4, 0))
        for axis, label in enumerate(('0', '1'), 1):
            ttk.Label(matrix, text=label, foreground=MUTED, style='Result.TLabel').grid(row=0, column=axis)
            ttk.Label(matrix, text=label, foreground=MUTED, style='Result.TLabel').grid(
                row=axis, column=0, padx=(0, 6))
        cells = []
        for row in range(2):
            for column in range(2):
                cell = ttk.Label(matrix, font='TkFixedFont', width=15, anchor='center',
                                 background=GATE_FILL if row == column else SURFACE)
                cell.grid(row=row + 1, column=column + 1, ipadx=2, ipady=4)
                cells.append(cell)
        chart = PopulationChart(tab)
        chart.pack(side='left', fill='both', expand=True)

        def refresh():
            rho = matrices[labels.index(selector.get())]
            populations = rho.diagonal().real
            self._local_preferences[title] = selector.get()
            chart.set_data(('0', '1'), populations)
            probabilities.configure(text=f'P(0) = {populations[0]:.1%}    P(1) = {populations[1]:.1%}')
            if len(labels) > 1:
                index = labels.index(selector.get())
                previous.state(['disabled'] if index == 0 else ['!disabled'])
                following.state(['disabled'] if index == len(labels) - 1 else ['!disabled'])
            for cell, value in zip(cells, rho.flat):
                cell.configure(text=amplitude(value, decimals=NUMERIC_DECIMALS))

        if len(labels) > 1:
            def step(change):
                index = labels.index(selector.get()) + change
                if 0 <= index < len(labels):
                    selector.set(labels[index])
                    refresh()

            following = ttk.Button(header, text='›', style='Compact.TButton', command=lambda: step(1))
            following.pack(side='right')
            ttk.Label(header, textvariable=selector, anchor='center', width=max(map(len, labels)) + 3).pack(
                side='right', padx=4)
            previous = ttk.Button(header, text='‹', style='Compact.TButton', command=lambda: step(-1))
            previous.pack(side='right')
        else:
            ttk.Label(header, text=labels[0]).pack(side='right', padx=5)
        refresh()

    def display(self, result, qubits, nodes, preferred=None):
        self.clear()
        self.hide(self.placeholder)
        if result.intermediate:
            self._local('选中节点', ((node.label, result.intermediate[node]) for node in nodes))
        if result.columns:
            self._global('整列布居', qubits, {f'第 {column} 列': state
                                             for column, state in result.columns.items()})
        if result.inspected:
            self._local('逐列单比特', ((f'q{qubit}', rho) for qubit, rho in result.inspected.items()))
        if result.final is not None:
            self._global('全线路末端', qubits, {'末端': result.final})
            self._local('各比特末端', ((f'q{qubit} · 末端', rho) for qubit, rho in result.ends.items()))
        active = next((tab for tab in self._tables if self.tab(tab, 'text') == preferred), self._tables[0])
        self.select(active)

    def _global(self, title, qubits, states):
        tab = self._tab(title)
        bar = self._toolbar(tab)
        view_names = ('布居柱状图', '数值表', 'Q-sphere', PARITY_VIEW)
        mode = tk.StringVar(bar, view_names[0])
        context = ttk.Frame(tab, style='Result.TFrame')
        context.pack(fill='x', padx=4)
        chart = PopulationChart(tab)
        chart.pack(expand=True, fill='both')
        sphere = QSphere(tab)
        parity = LinePlot(tab, lower=-1, ordinate='Parity  ⟨Π⟩', abscissa='测量轴相位 φ')
        table_panel = ttk.Frame(tab)
        table = self._tree(table_panel, ('计算基', '概率', '复振幅'), (195, 155, 285))
        page = 0
        state = populations = indices = None

        def refresh(change=0):
            nonlocal page
            view = mode.get()
            actions.pack_forget()
            basis_label.pack_forget()
            pager.pack_forget()
            parity_readout.pack_forget()
            if view == PARITY_VIEW:
                parity_readout.pack(side='left', padx=3)
                parity.set_curve(parity_oscillation(state, ANGLES))
                return
            if view == 'Q-sphere':
                sphere.set_state(state, qubits)
                basis_label.pack(side='left')
                return
            is_chart = view == '布居柱状图'
            page_size = CHART_PAGE_SIZE if is_chart else PAGE_SIZE
            end_page = (len(state) - 1) // page_size
            page = min(end_page, max(0, page + change))
            start = page * page_size
            visible = indices[start:start + page_size] if is_chart else range(start, min(len(state), start + page_size))
            labels = [format(index, f'0{len(qubits)}b') for index in visible]
            if is_chart:
                chart.set_data(labels, populations[visible])
            else:
                table.delete(*table.get_children())
                for label, index in zip(labels, visible):
                    table.insert('', 'end', values=(label, number(populations[index], decimals=NUMERIC_DECIMALS),
                                                    amplitude(state[index], decimals=NUMERIC_DECIMALS)))
                table.yview_moveto(0)
            counter.configure(text=f'{page + 1} / {end_page + 1} 页')
            if end_page:
                pager.pack(side='right', padx=(6, 0))
            actions.pack(side='left')
            basis_label.pack(side='left', padx=(5, 0))
            previous.state(['disabled'] if page == 0 else ['!disabled'])
            next_page.state(['disabled'] if page == end_page else ['!disabled'])

        def switch_mode():
            nonlocal page
            page = 0
            views = (chart, table_panel, sphere, parity)
            for view in views:
                view.pack_forget()
            views[view_names.index(mode.get())].pack(expand=True, fill='both')
            refresh()

        def switch_state(state_key):
            nonlocal page, state, populations, indices
            page = 0
            state = states[state_key]
            populations = np.abs(state) ** 2
            indices = np.arange(len(state))
            if len(state) > CHART_PAGE_SIZE:
                indices = np.argsort(-populations, kind='stable')
            refresh()

        def export_csv():
            path = filedialog.asksaveasfilename(parent=self, defaultextension='.csv',
                                               filetypes=[('CSV', '*.csv')])
            if path:
                try:
                    with open(path, 'w', newline='', encoding='utf-8-sig') as stream:
                        writer = csv.writer(stream)
                        writer.writerow(['basis (q' + ' q'.join(map(str, qubits)) + ')',
                                         'probability', 'amplitude_real', 'amplitude_imag'])
                        writer.writerows((format(index, f'0{len(qubits)}b'), probability,
                                          value.real, value.imag)
                                         for index, (probability, value) in enumerate(zip(populations, state)))
                except OSError as error:
                    messagebox.showerror('导出失败', str(error), parent=self)

        def sample():
            shots = simpledialog.askinteger('抽样测量', '测量次数', parent=self, initialvalue=1024,
                                            minvalue=1, maxvalue=1_000_000)
            if shots is None:
                return
            counts = np.random.default_rng().multinomial(shots, populations / populations.sum())
            results = tk.Toplevel(self)
            results.title(f'{title} · {shots:,} 次抽样')
            results.transient(self.winfo_toplevel())
            results.geometry('590x370')
            table = self._tree(results, ('计算基', '频数', '样本频率'), (190, 130, 180))
            indices = np.flatnonzero(counts)
            for index in indices[np.argsort(-counts[indices], kind='stable')]:
                table.insert('', 'end', values=(format(index, f'0{len(qubits)}b'), counts[index],
                                                number(counts[index] / shots)))

        choices(bar, view_names, mode, switch_mode, columns=len(view_names)).pack(side='left')
        actions = ttk.Frame(context, style='Result.TFrame')
        ttk.Button(actions, text='抽样…', style='Compact.TButton', command=sample).pack(side='left')
        ttk.Button(actions, text='导出 CSV', style='Compact.TButton', command=export_csv).pack(side='left', padx=4)
        pager = ttk.Frame(context, style='Result.TFrame')
        previous = ttk.Button(pager, text='‹', style='Compact.TButton', command=lambda: refresh(-1))
        previous.pack(side='left')
        counter = ttk.Label(pager)
        counter.pack(side='left', padx=4)
        next_page = ttk.Button(pager, text='›', style='Compact.TButton', command=lambda: refresh(1))
        next_page.pack(side='left')
        if title == '整列布居':
            state_keys = tuple(states)
            column = tk.StringVar(context, state_keys[0])
            if len(state_keys) > 1:
                def step_column(change):
                    index = state_keys.index(column.get()) + change
                    if 0 <= index < len(state_keys):
                        column.set(state_keys[index])
                        switch_state(state_keys[index])
                        back.state(['disabled'] if index == 0 else ['!disabled'])
                        forward.state(['disabled'] if index == len(state_keys) - 1 else ['!disabled'])

                forward = ttk.Button(context, text='›', style='Compact.TButton', command=lambda: step_column(1))
                forward.pack(side='right')
                ttk.Label(context, textvariable=column, style='Result.TLabel').pack(side='right', padx=5)
                back = ttk.Button(context, text='‹', style='Compact.TButton', command=lambda: step_column(-1))
                back.pack(side='right')
                back.state(['disabled'])
            else:
                ttk.Label(context, textvariable=column, style='Result.TLabel').pack(side='right')
        basis_label = ttk.Label(context, text='位序  ' + ' '.join(f'q{qubit}' for qubit in qubits),
                                foreground=MUTED, style='Result.TLabel', font='TkSmallCaptionFont')
        parity_readout = ttk.Label(context, style='Result.TLabel')

        def read_parity(angle, value):
            text = '移动光标读取 φ 和 parity' if value is None else f'{angle:g}°  ·  {number(value, decimals=4)}'
            parity_readout.configure(text=text)

        parity.on_read = read_parity
        switch_state(next(iter(states)))
