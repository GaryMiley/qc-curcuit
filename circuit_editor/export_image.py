"""Export the complete circuit using the editor's left-to-right layout."""

import os
import tempfile
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

from .artwork import (ACCENT, BORDER, GATE_BORDER, GATE_FILL, INK, MUTED, PAPER,
                      PHASE_BORDER, PHASE_FILL, PHASE_INK, TWO_BORDER, TWO_FILL, TWO_INK, WIRE,
                      angle_text)
from .board import Board
from .gates import DIRECTIONAL, PHASE_GATES
from .model import Circuit, Gate


def save(path: Path, circuit: Circuit, compact: bool) -> None:
    suffix = path.suffix.lower()
    if suffix not in {'.svg', '.png'}:
        raise ValueError('请选择 SVG 或 PNG 图片格式')

    layers = circuit.layers(compact)
    end_x = Board.FIRST_NODE + len(layers) * Board.COLUMN
    end_y = Board.FIRST_ROW + (len(circuit.initial) - 1) * Board.ROW
    picture = (_Svg if suffix == '.svg' else _Png)(end_x + 48, end_y + 60)
    _draw_circuit(picture, circuit, layers, end_x, end_y)

    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            picture.write(stream)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _draw_circuit(picture, circuit, layers, end_x, end_y):
    rows = {qubit: Board.FIRST_ROW + index * Board.ROW
            for index, qubit in enumerate(circuit.initial)}
    boundaries = [Board.FIRST_NODE + column * Board.COLUMN for column in range(len(layers) + 1)]
    for column, x in enumerate(boundaries):
        picture.line(x, 34, x, end_y + 22, BORDER, 1, dashed=True)
        picture.text(x, Board.HEADER_Y, str(column), MUTED, 11)
    for qubit, bit in circuit.initial.items():
        y = rows[qubit]
        picture.text(19, y, f'q{qubit}', INK, 13, start=True)
        picture.line(91, y, end_x + 17, y, WIRE, 2)
        picture.chip(91, y, 46, 46, GATE_FILL, GATE_BORDER)
        picture.text(91, y, f'|{bit}⟩', ACCENT, 14)

    for column, layer in enumerate(layers):
        x = boundaries[column] + Board.COLUMN / 2
        gates = [circuit.gates[gate_id] for gate_id in layer]
        paired = [gate for gate in gates if len(gate.qubits) == 2]
        for lane, gate in enumerate(paired):
            offset = (lane - (len(paired) - 1) / 2) * 11
            _draw_pair(picture, gate, x + offset, rows)
        for gate in gates:
            if len(gate.qubits) == 1:
                colors = ((PHASE_INK, PHASE_FILL, PHASE_BORDER) if gate.kind in PHASE_GATES
                          else (ACCENT, PAPER if gate.kind == 'I' else GATE_FILL, GATE_BORDER))
                _draw_gate_chip(picture, gate, x, rows[gate.qubits[0]], *colors)

    for y in rows.values():
        for x in boundaries:
            picture.dot(x, y, 4, PAPER, ACCENT)


def _draw_gate_chip(picture, gate: Gate, x, y, color, fill, border):
    label = gate.kind
    if gate.degrees is not None:
        label += f' {angle_text(gate.degrees)}'
    width = 43 if gate.degrees is None else 106
    font_size = min(13, (width - 8) * 2 // len(label))
    picture.chip(x, y, width, 35, fill, border)
    picture.text(x, y, label, color, font_size)


def _draw_pair(picture, gate: Gate, x, rows):
    first, second = (rows[qubit] for qubit in gate.qubits)
    picture.line(x, first, x, second, TWO_INK, 2)
    for y in (first, second):
        if gate.kind == 'SWAP':
            picture.line(x - 5, y - 5, x + 5, y + 5, TWO_INK, 2)
            picture.line(x - 5, y + 5, x + 5, y - 5, TWO_INK, 2)
        elif gate.kind == 'CNOT' and y == second:
            picture.dot(x, y, 9, TWO_FILL, TWO_INK)
            picture.line(x - 6, y, x + 6, y, TWO_INK, 1)
            picture.line(x, y - 6, x, y + 6, TWO_INK, 1)
        else:
            picture.dot(x, y, 5, TWO_INK, TWO_INK)

    label_y = second if gate.kind in DIRECTIONAL else max(first, second)
    if gate.degrees is None:
        picture.text(x, label_y + 18, gate.kind, TWO_INK, 11)
    else:
        label_center = label_y if gate.kind == 'CRX' else label_y + 25
        _draw_gate_chip(picture, gate, x, label_center, TWO_INK, TWO_FILL, TWO_BORDER)


class _Svg:
    def __init__(self, width, height):
        self.root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg',
                                       'width': str(width), 'height': str(height),
                                       'viewBox': f'0 0 {width} {height}',
                                       'font-family': 'Segoe UI, Segoe UI Symbol, DejaVu Sans, sans-serif'})
        self._shape('rect', width=width, height=height, fill=PAPER)

    def _shape(self, tag, **attributes):
        return ET.SubElement(self.root, tag, {key.replace('_', '-'): str(value)
                                              for key, value in attributes.items()})

    def line(self, x1, y1, x2, y2, color, width, *, dashed=False):
        line = self._shape('line', x1=x1, y1=y1, x2=x2, y2=y2, stroke=color, stroke_width=width)
        if dashed:
            line.set('stroke-dasharray', '2 3')

    def chip(self, x, y, width, height, fill, border):
        self._shape('rect', x=x - width / 2, y=y - height / 2, width=width, height=height, rx=9,
                    fill=fill, stroke=border, stroke_width=1.25)

    def dot(self, x, y, radius, fill, border):
        self._shape('circle', cx=x, cy=y, r=radius, fill=fill, stroke=border, stroke_width=1.5)

    def text(self, x, y, text, color, size, *, start=False):
        element = self._shape('text', x=x, y=y, fill=color, font_size=size,
                              text_anchor='start' if start else 'middle', dominant_baseline='central')
        element.text = text

    def write(self, stream):
        ET.ElementTree(self.root).write(stream, encoding='utf-8', xml_declaration=True)


@lru_cache(maxsize=32)
def _font(size):
    # Segoe UI Symbol includes angle brackets used for the initial kets.
    for name in ('seguisym.ttf', 'DejaVuSans.ttf',
                 '/System/Library/Fonts/Supplemental/Arial.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


class _Png:
    def __init__(self, width, height):
        # Keep supersampling memory bounded for the widest supported circuits.
        area = width * height
        self.scale = 4 if area <= 2_000_000 else 2 if area <= 8_000_000 else 1
        self.image = Image.new('RGB', (width * self.scale, height * self.scale), PAPER)
        self.draw = ImageDraw.Draw(self.image)

    def _coords(self, *values):
        return tuple(round(value * self.scale) for value in values)

    def line(self, x1, y1, x2, y2, color, width, *, dashed=False):
        if dashed:
            # Boundary guides are vertical.
            for y in range(y1, y2, 5):
                self.line(x1, y, x2, min(y + 1, y2), color, width)
        else:
            self.draw.line(self._coords(x1, y1, x2, y2), fill=color, width=width * self.scale)

    def chip(self, x, y, width, height, fill, border):
        bounds = self._coords(x - width / 2, y - height / 2, x + width / 2, y + height / 2)
        self.draw.rounded_rectangle(bounds, radius=9 * self.scale, fill=fill,
                                    outline=border, width=round(1.25 * self.scale))

    def dot(self, x, y, radius, fill, border):
        bounds = self._coords(x - radius, y - radius, x + radius, y + radius)
        self.draw.ellipse(bounds, fill=fill, outline=border, width=round(1.5 * self.scale))

    def text(self, x, y, text, color, size, *, start=False):
        x, y = self._coords(x, y)
        font = _font(size * self.scale)
        if text.endswith('⟩') and bytes(font.getmask('⟩')) == bytes(font.getmask('\u0378')):
            text = text[:-1] + '>'
        left, top, right, bottom = font.getbbox(text)
        text_x = x - (left if start else (left + right) / 2)
        self.draw.text((text_x, y - (top + bottom) / 2), text, font=font, fill=color)

    def write(self, stream):
        image = self.image
        if self.scale > 1:
            image = image.resize((image.width // 2, image.height // 2), Image.Resampling.LANCZOS)
        image.save(stream, format='PNG')
