"""Antialiased circuit symbols shared by the canvas and the gate palette."""

from collections.abc import Callable
from tkinter import font

from PIL import Image, ImageDraw, ImageTk

PAPER = '#15171b'
SURFACE = '#101115'
PALETTE = '#1e2026'
INK = '#f3f5fb'
MUTED = '#b4bbcc'
BORDER = '#383d49'
WIRE = '#707989'
ACCENT = '#a4c7ff'
SELECTION = '#d9c1ff'
SELECTION_FILL = '#382a52'
GATE_FILL = '#243752'
GATE_BORDER = '#729bdf'
TWO_FILL = '#47331f'
TWO_BORDER = '#c38c52'
TWO_INK = '#ffe0aa'
PHASE_INK = '#ebd9ff'
PHASE_FILL = '#3b2d50'
PHASE_BORDER = '#a884d1'


def angle_text(degrees):
    return f'{degrees:.8g}°'.replace('-', '−')


def gate_font(master, size=10):
    families = set(font.families(master))
    family = next((name for name in ('Georgia', 'DejaVu Serif', 'Times New Roman') if name in families),
                  font.nametofont('TkDefaultFont', root=master).actual('family'))
    return font.Font(master, family=family, size=size, weight='bold', slant='italic')


def draw_gate_label(canvas, x, y, kind, color, face, subscript, *, degrees=None, numbers=None):
    axis = kind[-1].lower() if kind in ('RX', 'RY', 'RZ', 'CRX') else ''
    symbol = kind[:-1] if axis else kind
    pieces = [(symbol, face, 0)]
    if axis:
        pieces.append((axis, subscript, round(face.metrics('ascent') * 0.23)))
    if degrees is not None:
        pieces.append((f' {angle_text(degrees)}', numbers, 0))
    baseline = y + (face.metrics('ascent') - face.metrics('descent')) / 2
    widths = [typeface.measure(label) for label, typeface, _ in pieces]
    left = x - sum(widths) / 2
    items = []
    for (label, typeface, drop), width in zip(pieces, widths):
        top = baseline - typeface.metrics('ascent') + drop
        items.append(canvas.create_text(left, top, text=label, font=typeface, fill=color, anchor='nw'))
        left += width
    return items


def render_symbol(width: int, height: int, radius: int, fill: str, border: str,
                  stroke: float, circle: bool = False, background: str | None = None) -> Image.Image:
    scale = 6
    image = Image.new('RGBA', (width * scale, height * scale), background or (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    # Leave room for the filter to blend the outer edge into the canvas.
    padding = scale
    bounds = (padding, padding, image.width - padding - 1, image.height - padding - 1)
    shape: Callable = draw.ellipse if circle else draw.rounded_rectangle
    corners = {} if circle else {'radius': radius * scale}
    shape(bounds, fill=fill, outline=border, width=round(stroke * scale), **corners)
    return image.resize((width, height), Image.Resampling.LANCZOS)


class Symbols:
    def __init__(self, master):
        self.master = master
        self.images = {}

    def image(self, width, height, radius, fill, border, stroke=1.25, *, circle=False, background=None):
        key = width, height, radius, fill, border, stroke, circle, background
        if key not in self.images:
            self.images[key] = ImageTk.PhotoImage(render_symbol(*key), master=self.master)
        return self.images[key]

    def dashed_ring(self, size, color, stroke):
        key = ('dashed_ring', size, color, stroke)
        if key not in self.images:
            scale = 6
            extent = size * scale
            image = Image.new('RGBA', (extent, extent))
            draw = ImageDraw.Draw(image)
            bounds = (scale, scale, extent - scale - 1, extent - scale - 1)
            for start in range(0, 360, 45):
                draw.arc(bounds, start, start + 28, fill=color, width=round(stroke * scale))
            self.images[key] = ImageTk.PhotoImage(
                image.resize((size, size), Image.Resampling.LANCZOS), master=self.master)
        return self.images[key]
