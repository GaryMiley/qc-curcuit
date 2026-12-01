"""Rotatable projection of a joint quantum state."""

import math
import tkinter as tk
from dataclasses import dataclass
from functools import cache
from itertools import pairwise
from tkinter import font, ttk

import numpy as np

from .artwork import ACCENT, BORDER, INK, MUTED, PAPER, SELECTION, TWO_INK

MAX_QSPHERE_QUBITS = 5
_DEFAULT_VIEW = (0.65, 0.27)
_PHASE_COLORS = (ACCENT, '#8bb4ff', SELECTION, TWO_INK)
_PHASE_TICKS = ('0°', '90°', '180°', '270°', '360°')
_PROBABILITY_FLOOR = 1e-24
_CIRCLE_ANGLES = np.linspace(0, math.tau, 97)


@dataclass(frozen=True)
class _BasisPoint:
    label: str
    position: tuple[float, float, float]
    probability: float
    phase: float | None


def _qsphere_points(state, count):
    probabilities = np.abs(state) ** 2
    peak = np.max(probabilities)
    # Prefer the lowest basis index when probabilities agree within roundoff.
    reference = int(np.flatnonzero(np.isclose(probabilities, peak, rtol=1e-12, atol=0))[0])
    gauge = np.exp(-1j * np.angle(state[reference]))
    points = []
    ranks = [0] * (count + 1)
    for index, (amplitude, probability) in enumerate(zip(state, probabilities)):
        weight = index.bit_count()
        z = 1 - 2 * weight / count
        radius = math.sqrt(1 - z * z)
        angle = math.tau * ranks[weight] / math.comb(count, weight)
        ranks[weight] += 1
        position = (radius * math.cos(angle), radius * math.sin(angle), z)
        phase = float(np.angle(amplitude * gauge) % math.tau) if probability else None
        if phase is not None and math.isclose(phase, math.tau, rel_tol=0, abs_tol=1e-12):
            phase = 0.0
        points.append(_BasisPoint(format(index, f'0{count}b'), position, probability, phase))
    return points, points[reference].label


def _blend(first, second, fraction):
    channels = (round(int(first[i:i + 2], 16) * (1 - fraction)
                      + int(second[i:i + 2], 16) * fraction) for i in (1, 3, 5))
    return '#' + ''.join(f'{channel:02x}' for channel in channels)


def _phase_color(phase):
    position = phase / math.tau * len(_PHASE_COLORS)
    first = int(position)
    return _blend(_PHASE_COLORS[first % len(_PHASE_COLORS)],
                  _PHASE_COLORS[(first + 1) % len(_PHASE_COLORS)], position - first)


@cache
def _latitude(z):
    radius = math.sqrt(1 - z * z)
    return np.column_stack((radius * np.cos(_CIRCLE_ANGLES),
                            radius * np.sin(_CIRCLE_ANGLES), np.full_like(_CIRCLE_ANGLES, z)))


class _Sphere(ttk.Frame):
    def __init__(self, parent, width):
        super().__init__(parent, style='Result.TFrame')
        self.yaw, self.pitch = _DEFAULT_VIEW
        self._drag_origin = None
        self._caption = ''
        self.detail = tk.StringVar(self)
        self.caption_font = font.nametofont('TkSmallCaptionFont', root=self)
        self._footer = ttk.Label(self, textvariable=self.detail, foreground=MUTED,
                                 style='Result.TLabel', font=self.caption_font, width=1, padding=(7, 3))
        self._footer.pack(side='bottom', fill='x')
        self.plot = tk.Canvas(self, width=width, height=154, background=PAPER, highlightthickness=0)
        self.plot.pack(expand=True, fill='both')
        self.bind('<Configure>', self._resize_footer)
        self.plot.bind('<Configure>', self._draw)
        self.plot.bind('<ButtonPress-1>', self._start_rotation)
        self.plot.bind('<B1-Motion>', self._rotate)
        self.plot.bind('<ButtonRelease-1>', self._end_rotation)
        self.plot.bind('<Double-Button-1>', self._reset_rotation)

    def _set_caption(self, text):
        self._caption = text
        self.detail.set(text)

    def _resize_footer(self, event):
        if event.width > 14:
            self._footer.configure(wraplength=event.width - 14)

    def _start_rotation(self, event):
        self._drag_origin = event.x, event.y
        self.plot.configure(cursor='fleur')
        self.detail.set(self._caption)

    def _rotate(self, event):
        if self._drag_origin is None:
            return
        x, y = self._drag_origin
        self._drag_origin = event.x, event.y
        self.yaw = (self.yaw - (event.x - x) * 0.018) % math.tau
        self.pitch = max(-math.pi / 2, min(math.pi / 2, self.pitch + (event.y - y) * 0.018))
        self._draw()

    def _end_rotation(self, _event):
        self._drag_origin = None
        self.plot.configure(cursor='')

    def _reset_rotation(self, _event):
        self.yaw, self.pitch = _DEFAULT_VIEW
        self._draw()

    def _set_projection(self, center_x, center_y, radius):
        self.center = np.array((center_x, center_y, 0))
        self.radius = radius
        sy, cy = math.sin(self.yaw), math.cos(self.yaw)
        sp, cp = math.sin(self.pitch), math.cos(self.pitch)
        self.camera = np.array(((-sy, sp * cy, cp * cy),
                                (cy, sp * sy, cp * sy),
                                (0, -cp, sp)))

    def _project(self, points):
        return (np.asarray(points) @ self.camera) * self.radius + self.center

    def _draw_shell(self, rings):
        x, y, _ = self.center
        r = self.radius
        self.plot.create_oval(x - r, y - r, x + r, y + r, width=1.2,
                              outline=_blend(BORDER, MUTED, 0.32), fill=_blend(PAPER, BORDER, 0.14))
        for ring in rings:
            projected = self._project(ring)
            front = projected[:, 2] >= 0
            changes = np.flatnonzero(front[1:] != front[:-1]) + 1
            for start, end in pairwise((0, *changes, len(projected) - 1)):
                if end > start:
                    options = {'fill': _blend(BORDER, MUTED, 0.19)} if front[start] else {
                        'fill': _blend(PAPER, MUTED, 0.31), 'dash': (2, 4)}
                    self.plot.create_line(*projected[start:end + 1, :2].ravel(), **options)


class QSphere(_Sphere):
    """Display computational-basis probabilities and relative phases."""

    def __init__(self, parent):
        super().__init__(parent, width=320)
        self._count = 0
        self._points = []
        self._targets = []
        self.plot.bind('<Motion>', self._show_basis)
        self.plot.bind('<Leave>', self._clear_hover)

    def set_state(self, state, qubits):
        self._count = len(qubits)
        self._points = []
        if 0 < self._count <= MAX_QSPHERE_QUBITS:
            self._points, reference = _qsphere_points(state, self._count)
            self._set_caption(f'相位参考 |{reference}⟩   ·   拖动旋转，悬停读数')
        else:
            self._set_caption(f'Q 球最多显示 {MAX_QSPHERE_QUBITS} 个比特 · 当前 {self._count} 个')
        self._draw()

    def _draw(self, _event=None):
        self.plot.delete('all')
        self._targets = []
        self.detail.set(self._caption)
        width, height = self.plot.winfo_width(), self.plot.winfo_height()
        if not self._points:
            if self._count > MAX_QSPHERE_QUBITS:
                self.plot.create_text(width / 2, height / 2, fill=MUTED,
                                      text='请切换到柱状图或数值表查看全态。')
            return
        tick_width = self.caption_font.measure('360°') + 5
        legend_width = max(108, tick_width * 4)
        label_height = self.caption_font.metrics('linespace')
        wide = width >= legend_width + tick_width + 170 and height >= label_height * 3 + 35
        if wide:
            usable_width, usable_height = width - legend_width - tick_width - 16, height
        else:
            usable_width, usable_height = width, height - 2 * label_height - 24
            legend_width = min(legend_width, width - tick_width - 8)
        radius = min((usable_width - 50) / 2, (usable_height - 25) / 2)
        if radius < 14:
            return
        self._set_projection(usable_width / 2, height - usable_height / 2, radius)
        rings = (_latitude(1 - 2 * weight / self._count) for weight in range(1, self._count))
        self._draw_shell(rings)
        projected = self._project([point.position for point in self._points])
        ordered = sorted(zip(projected, self._points), key=lambda entry: entry[0][2])
        for (x, y, depth), point in ordered:
            if point.probability > _PROBABILITY_FLOOR:
                color = _phase_color(point.phase)
                if depth < 0:
                    color = _blend(color, PAPER, 0.48)
                self.plot.create_line(*self.center[:2], x, y, fill=color, dash=(3, 3) if depth < 0 else '')
        sparse = sum(point.probability > _PROBABILITY_FLOOR for point in self._points) <= 4
        for (x, y, depth), point in ordered:
            active = point.probability > _PROBABILITY_FLOOR
            size = max(1.5, min(radius * 0.19, 13) * math.sqrt(point.probability))
            color = _phase_color(point.phase) if active else _blend(BORDER, MUTED, 0.34)
            fill = color if active and depth >= 0 else _blend(color, PAPER, 0.80)
            self.plot.create_oval(x - size, y - size, x + size, y + size, fill=fill,
                                  outline=color, width=1.25, tags=(f'basis:{point.label}',))
            self._targets.append((x, y, max(5, size), point))
            if active and sparse:
                direction = -1 if x < self.center[0] - 1 else 1
                self.plot.create_text(x + direction * (size + 4), y, text=f'|{point.label}⟩',
                                      anchor='e' if direction < 0 else 'w', fill=INK,
                                      font='TkSmallCaptionFont')
        if wide:
            legend_x = min(width - legend_width - tick_width / 2 - 6,
                           self.center[0] + radius + tick_width / 2 + 16)
            legend_y = (height - 3 * label_height - 20) / 2
        else:
            legend_x, legend_y = (width - legend_width) / 2, 2
        self._draw_legend(legend_x, legend_y, legend_width, tick_width, label_height, wide)

    def _draw_legend(self, x, y, width, tick_width, label_height, wide):
        self.plot.create_text(x, y, anchor='nw', fill=INK, text='相位', font=self.caption_font)
        top = y + label_height + 4
        segments = 72
        for index in range(segments):
            start, stop = x + width * index / segments, x + width * (index + 1) / segments
            self.plot.create_rectangle(start, top, stop, top + 6, width=0,
                                       fill=_phase_color(math.tau * index / (segments - 1)))
        labels = _PHASE_TICKS if width >= tick_width * 4 else _PHASE_TICKS[::2]
        for index, label in enumerate(labels):
            self.plot.create_text(x + width * index / (len(labels) - 1), top + 9,
                                  anchor='n', fill=MUTED, text=label, font=self.caption_font)
        if wide:
            self.plot.create_text(x, top + 12 + label_height, anchor='nw', fill=MUTED,
                                  text='圆点面积表示概率', font=self.caption_font)

    def _show_basis(self, event):
        self._clear_hover()
        hits = ((math.hypot(x - event.x, y - event.y), x, y, size, point)
                for x, y, size, point in reversed(self._targets))
        hit = min((entry for entry in hits if entry[0] <= entry[3] + 2),
                  key=lambda entry: entry[0], default=None)
        if hit is None:
            return
        _, x, y, size, point = hit
        radius = size + 3
        self.plot.create_oval(x - radius, y - radius, x + radius, y + radius,
                              outline=INK, tags=('hover',))
        phase = '—' if point.phase is None else f'{math.degrees(point.phase):.5g}°'
        self.detail.set(f'|{point.label}⟩   P = {point.probability:.8g}   ·   相位 {phase}')

    def _clear_hover(self, _event=None):
        self.plot.delete('hover')
        self.detail.set(self._caption)
