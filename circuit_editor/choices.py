"""Visible radio choices and angle presets for the workbench."""

import math
import tkinter as tk
from tkinter import ttk

from .gates import DEFAULT_ANGLE, PRESETS

CUSTOM = '自定义'


def choices(parent, labels, variable, command, *, columns):
    group = ttk.Frame(parent)
    for index, label in enumerate(labels):
        row, column = divmod(index, columns)
        ttk.Radiobutton(group, text=label, value=label, variable=variable, command=command,
                        style='Choice.TRadiobutton').grid(row=row, column=column, sticky='ew',
                                                         padx=(0, 4), pady=(0, 4))
    return group


class AngleChoices(ttk.Frame):
    def __init__(self, parent, degrees):
        super().__init__(parent)
        value = DEFAULT_ANGLE if degrees is None else degrees
        self.presets = {label.split(' (')[0]: angle for label, angle in PRESETS.items()}
        self.selection = tk.StringVar(self, next((label for label, angle in self.presets.items()
                                                if angle == value), CUSTOM))
        self.custom = tk.StringVar(self, str(value))
        choices(self, (*self.presets, CUSTOM), self.selection, self._change, columns=3).pack(anchor='w')
        self.entry = ttk.Entry(self, textvariable=self.custom)
        self.entry.pack(fill='x')
        self._change(focus=False)

    def _change(self, focus=True):
        custom = self.selection.get() == CUSTOM
        self.entry.configure(state='normal' if custom else 'disabled')
        if custom and focus:
            self.entry.focus_set()
            self.entry.selection_range(0, 'end')

    def value(self):
        selected = self.selection.get()
        if selected != CUSTOM:
            return self.presets[selected]
        try:
            degrees = float(self.custom.get().strip().replace('−', '-').removesuffix('°'))
            if math.isfinite(degrees):
                return degrees
        except ValueError:
            pass
        raise ValueError('请输入有限的角度，例如 −22.5')
