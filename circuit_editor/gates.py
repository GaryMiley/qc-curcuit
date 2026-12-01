"""Gate definitions in operand order, with the control as the first operand."""

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class GateSpec:
    arity: int
    angled: bool = False


GATES = {
    'H': GateSpec(1), 'X': GateSpec(1), 'Y': GateSpec(1), 'Z': GateSpec(1),
    'S': GateSpec(1), 'T': GateSpec(1),
    'RX': GateSpec(1, True), 'RY': GateSpec(1, True), 'RZ': GateSpec(1, True),
    'CZ': GateSpec(2), 'CNOT': GateSpec(2), 'CP': GateSpec(2, True),
    'CRX': GateSpec(2, True), 'SWAP': GateSpec(2), 'I': GateSpec(1),
}
BASIC_GATES = ('H', 'X', 'Y', 'Z', 'S', 'T')
ROTATION_GATES = ('RX', 'RY', 'RZ')
PHASE_GATES = ('Z', 'S', 'T', 'RZ')
PRESETS = {
    '0° (0)': 0, '45° (π/4)': 45, '−45° (−π/4)': -45,
    '90° (π/2)': 90, '180° (π)': 180, '270° (3π/2)': 270,
}
DEFAULT_ANGLE = 90
DIRECTIONAL = {'CNOT', 'CRX'}
GLOBAL_GATES = BASIC_GATES + ROTATION_GATES

FIXED_MATRICES = {
    'H': np.array([[1, 1], [1, -1]]) / math.sqrt(2),
    'X': np.array([[0, 1], [1, 0]]),
    'Y': np.array([[0, -1j], [1j, 0]]),
    'Z': np.diag([1, -1]),
    'S': np.diag([1, 1j]),
    'T': np.diag([1, np.exp(1j * math.pi / 4)]),
    'CNOT': np.eye(4)[[0, 1, 3, 2]],
    'SWAP': np.eye(4)[[0, 2, 1, 3]],
    'I': np.eye(2),
}


def matrix(kind: str, degrees: float | None) -> np.ndarray:
    if kind in FIXED_MATRICES:
        return FIXED_MATRICES[kind]
    theta = math.radians(degrees) if degrees is not None else 0.0
    if kind in {'RX', 'CRX'}:
        c = math.cos(theta / 2)
        s = -1j * math.sin(theta / 2)
        rotation = np.array([[c, s], [s, c]])
        if kind == 'RX':
            return rotation
        controlled = np.eye(4, dtype=complex)
        controlled[2:, 2:] = rotation
        return controlled
    if kind == 'RZ':
        return np.diag(np.exp([-0.5j * theta, 0.5j * theta]))
    if kind == 'RY':
        c, s = math.cos(theta / 2), math.sin(theta / 2)
        return np.array([[c, -s], [s, c]])
    if kind in {'CP', 'CZ'}:
        return np.diag([1, 1, 1, -1 if kind == 'CZ' else np.exp(1j * theta)])
    raise ValueError(f'未知量子门 {kind}')
