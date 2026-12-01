"""Shared angle axes and pointer readout for the analysis plots."""

import tkinter as tk

import numpy as np
from PIL import Image, ImageTk

from .artwork import ACCENT, BORDER, MUTED, PAPER

ANGLES = np.arange(361)


class LinePlot(tk.Canvas):
    def __init__(self, parent, *, lower, ordinate, abscissa):
        super().__init__(parent, width=360, height=195, background=PAPER, highlightthickness=0)
        self.lower = lower
        self.ordinate = ordinate
        self.abscissa = abscissa
        self.image = None
        self.raster = None
        self.values = None
        self.color = ACCENT
        self.bounds = None
        self.angle = None
        self.rest_angle = None
        self.on_read = None
        self.bind('<Configure>', self.draw)
        self.bind('<Motion>', self._pointer)
        self.bind('<Leave>', self._leave)

    def destroy(self):
        self.on_read = None
        self.image = None
        super().destroy()

    def set_raster(self, raster):
        self.raster = raster
        self.draw()

    def set_curve(self, values, color=ACCENT):
        self.values, self.color = values, color
        self.draw()

    def draw(self, _event=None):
        self.delete('all')
        width, height = self.winfo_width(), self.winfo_height()
        left, top, right, bottom = 45, 25, width - 19, height - 39
        self.bounds = None
        if right <= left or bottom <= top:
            return
        self.bounds = left, top, right, bottom
        self.create_line(left, top, left, bottom, right, bottom, fill=BORDER)
        self.create_text(left, 11, text=self.ordinate, fill=MUTED, anchor='w')
        self.create_text((left + right) / 2, height - 8, text=self.abscissa,
                         fill=MUTED, font='TkSmallCaptionFont')
        for angle in (0, 90, 180, 270, 360):
            x = left + (right - left) * angle / 360
            self.create_text(x, bottom + 4, text=f'{angle}°', fill=MUTED, anchor='n',
                             font='TkSmallCaptionFont')
        for value in ((1, 0, -1) if self.lower == -1 else (1, 0)):
            self.create_text(left - 6, self._y(value), text=str(value), fill=MUTED, anchor='e',
                             font='TkSmallCaptionFont')
            if self.lower == -1 and value == 0:
                self.create_line(left, self._y(0), right, self._y(0), fill=BORDER, dash=(3, 3))
        if self.raster is not None:
            resized = self.raster.resize((right - left + 1, bottom - top + 1), Image.Resampling.LANCZOS)
            self.image = ImageTk.PhotoImage(resized, master=self)
            self.create_image(left, top, image=self.image, anchor='nw')
        if self.values is not None:
            x = np.linspace(left, right, len(self.values))
            y = self._y(self.values)
            self.create_line(*np.column_stack((x, y)).ravel(), fill=self.color, width=2)
        self._draw_pointer()

    def _y(self, value):
        _, top, _, bottom = self.bounds
        return bottom - (value - self.lower) / (1 - self.lower) * (bottom - top)

    def _pointer(self, event):
        if self.bounds is None:
            return
        left, top, right, bottom = self.bounds
        if left <= event.x <= right and top <= event.y <= bottom:
            self.angle = round(360 * (event.x - left) / (right - left))
            self._draw_pointer()
        else:
            self._leave()

    def _leave(self, _event=None):
        self.angle = self.rest_angle
        self._draw_pointer()

    def _draw_pointer(self):
        self.delete('pointer')
        value = None
        if self.bounds is not None and self.angle is not None:
            left, top, right, bottom = self.bounds
            x = left + self.angle / 360 * (right - left)
            self.create_line(x, top, x, bottom, fill=MUTED, dash=(3, 4), tags='pointer')
            if self.values is not None:
                value = np.interp(self.angle, ANGLES, self.values)
                y = self._y(value)
                self.create_oval(x-4, y-4, x+4, y+4, fill=self.color, outline=PAPER, tags='pointer')
        if self.on_read is not None:
            self.on_read(self.angle, value)
