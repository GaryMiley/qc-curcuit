"""Linear population plots for discrete computational-basis states."""

import tkinter as tk
from tkinter import font, ttk

from .artwork import ACCENT, BORDER, INK, MUTED, PAPER


class PopulationChart(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, style='Result.TFrame')
        self.labels = ()
        self.values = ()
        self.value_font = font.nametofont('TkSmallCaptionFont', root=self).copy()
        self.value_font.configure(weight='bold')
        self.label_font = font.nametofont('TkFixedFont', root=self)
        self.plot = tk.Canvas(self, height=152, background=PAPER, highlightthickness=0)
        self.plot.pack(expand=True, fill='both')
        self.plot.bind('<Configure>', self._draw)
        self.plot.bind('<Motion>', self._show_basis)
        self.plot.bind('<Leave>', lambda _event: self.plot.delete('basis_tooltip'))
        self.slots = None

    def set_data(self, labels, values):
        self.labels, self.values = tuple(labels), tuple(values)
        self._draw()

    def _draw(self, _event=None):
        self.plot.delete('all')
        self.slots = None
        left, right = 12, self.plot.winfo_width() - 12
        if not self.values or right <= left:
            return
        step = (right - left) / len(self.values)
        values = tuple(f'{probability:.1%}' for probability in self.values)
        value_width = max(map(self.value_font.measure, values))
        height = self.plot.winfo_height()
        value_height = value_width if value_width + 4 > step else self.value_font.metrics('linespace')
        label_limit = max(22, height - value_height - 36)
        visible_labels = []
        for label in self.labels:
            display = label
            if self.label_font.measure(label) > max(step - 4, label_limit):
                available_digits = max(1, (label_limit - self.label_font.measure('…'))
                                       // self.label_font.measure('0'))
                display = f'…{label[-available_digits:]}'
            visible_labels.append(display)
        label_width = max(map(self.label_font.measure, visible_labels))
        value_angle = 90 if value_width + 4 > step else 0
        label_angle = 90 if label_width + 4 > step else 0
        label_height = label_width if label_angle else self.label_font.metrics('linespace')
        top = value_height + 9
        bottom = height - label_height - 9
        if bottom <= top:
            return
        self.plot.create_line(left, bottom, right, bottom, fill=BORDER, tags='baseline')
        self.slots = left, bottom, step, tuple(visible_labels)
        half_bar = min(step * 0.29, 37)
        for index, (label, probability, value) in enumerate(zip(visible_labels, self.values, values)):
            x = left + (index + 0.5) * step
            y = bottom - probability * (bottom - top)
            if y < bottom:
                self.plot.create_rectangle(x - half_bar, y, x + half_bar, bottom,
                                           fill=ACCENT, width=0)
            height = self.value_font.measure(value) if value_angle else value_height
            self.plot.create_text(x, y - 4 - height / 2, text=value, angle=value_angle,
                                  fill=INK, font=self.value_font, tags='probability')
            height = self.label_font.measure(label) if label_angle else label_height
            self.plot.create_text(x, bottom + 5 + height / 2, text=label, angle=label_angle,
                                  fill=MUTED, font=self.label_font)

    def _show_basis(self, event):
        self.plot.delete('basis_tooltip')
        if self.slots is None:
            return
        left, bottom, step, visible_labels = self.slots
        slot = (event.x - left) / step
        if event.y < bottom or not 0 <= slot < len(self.labels):
            return
        index = int(slot)
        label = self.labels[index]
        if label == visible_labels[index]:
            return
        width = self.label_font.measure(label) + 12
        x = max(4, min(event.x - width / 2, self.plot.winfo_width() - width - 4))
        top = bottom - self.label_font.metrics('linespace') - 10
        self.plot.create_rectangle(x, top, x + width, bottom - 4, fill=PAPER,
                                   outline=BORDER, tags='basis_tooltip')
        self.plot.create_text(x + width / 2, (top + bottom - 4) / 2, text=label,
                              fill=INK, font=self.label_font, tags='basis_tooltip')
