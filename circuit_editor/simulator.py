"""Pure-state evolution and single-wire reductions at requested boundaries."""

from collections import defaultdict
from dataclasses import dataclass, field, replace

import numpy as np
from numpy.fft import rfft

from .gates import GATES, matrix
from .model import Circuit, Node


@dataclass
class Calculation:
    intermediate: dict[Node, np.ndarray]
    ends: dict[int, np.ndarray]
    final: np.ndarray | None
    columns: dict[int, np.ndarray] = field(default_factory=dict)
    inspected: dict[int, np.ndarray] = field(default_factory=dict)


def reduced_state(state, axis):
    local = np.moveaxis(state, axis, 0).reshape(2, -1)
    return local @ local.conj().T


def apply_gate(state, gate, axes):
    if gate.kind == 'I':
        return state
    operands = tuple(axes[qubit] for qubit in gate.qubits)
    transform = matrix(gate.kind, gate.degrees)
    front = tuple(range(len(operands)))
    arranged = np.moveaxis(state, operands, front)
    # A 2 × 2 or 4 × 4 operator acts only on its operand axes.
    evolved = np.einsum('ij,jk->ik', transform, arranged.reshape(len(transform), -1))
    return np.moveaxis(evolved.reshape(arranged.shape), front, operands)


def _initial_state(circuit):
    state = np.zeros((2,) * len(circuit.initial), dtype=np.complex128)
    state[tuple(circuit.initial.values())] = 1
    return state


@dataclass
class AngleSweep:
    qubits: tuple[int, ...]
    coefficients: np.ndarray

    def probabilities(self, degrees, basis):
        coefficients = self.coefficients[:, np.atleast_1d(basis)]
        phase = np.exp(0.5j * np.deg2rad(degrees))
        values = coefficients[0, :, None].real + 2 * (
            coefficients[1, :, None] * phase + coefficients[2, :, None] * phase**2
        ).real
        return np.clip(values, 0, 1)


def scan_angle(circuit: Circuit, compact: bool, gate_id: int):
    gate = circuit.gates.get(gate_id)
    if gate is None or not GATES[gate.kind].angled:
        raise ValueError('请选择可调角度的门')
    axes = {qubit: axis for axis, qubit in enumerate(circuit.initial)}
    sequence = [item for layer in circuit.layers(compact) for item in layer]
    index = sequence.index(gate_id)
    prefix = _initial_state(circuit)
    for item in sequence[:index]:
        prefix = apply_gate(prefix, circuit.gates[item], axes)

    # A single supported gate contributes frequencies 0, 1, and 2 in θ/2 to
    # probabilities. Five equally spaced samples over 720° determine them exactly.
    populations = []
    for degrees in np.arange(5) * 144:
        state = apply_gate(prefix, replace(gate, degrees=float(degrees)), axes)
        for item in sequence[index + 1:]:
            state = apply_gate(state, circuit.gates[item], axes)
        populations.append(np.abs(state.ravel()) ** 2)
    return AngleSweep(tuple(axes), rfft(populations, axis=0) / 5)


def parity_oscillation(state, degrees):
    # The equatorial Pauli flips every bit. Its phase on |b⟩ is
    # exp(iφ(n - 2w(b))), where w is the number of ones in b.
    qubits = state.size.bit_length() - 1
    weights = np.fromiter((index.bit_count() for index in range(state.size)),
                          dtype=np.intp, count=state.size)
    coherences = state[::-1].conj() * state
    harmonics = (np.bincount(weights, weights=coherences.real, minlength=qubits + 1)
                 + 1j * np.bincount(weights, weights=coherences.imag, minlength=qubits + 1))
    frequencies = qubits - 2 * np.arange(qubits + 1)
    phases = np.exp(1j * np.outer(np.deg2rad(degrees), frequencies))
    return np.clip(np.einsum('ij,j->i', phases, harmonics).real, -1, 1)


def calculate(circuit: Circuit, compact: bool, nodes: tuple[Node, ...], include_final: bool,
              columns: tuple[int, ...] = (), *, inspect_locals=False):
    layers = circuit.layers(compact)
    if not nodes and not columns and not include_final:
        raise ValueError('没有选中节点')
    if any(not 0 <= boundary <= len(layers) for boundary in columns):
        raise ValueError('请选择当前线路的列号')
    checkpoints = set(columns)
    axes = {qubit: axis for axis, qubit in enumerate(circuit.initial)}
    by_boundary = defaultdict(list)
    for node in nodes:
        if node.qubit not in axes or not node.selectable(len(layers)):
            raise ValueError('请选择当前线路的中间节点')
        by_boundary[node.boundary].append(node)
    state = _initial_state(circuit)
    through = len(layers) if include_final else max(checkpoints.union(by_boundary))
    result = Calculation({}, {}, None)
    for boundary in range(through + 1):
        if boundary:
            for gate_id in layers[boundary - 1]:
                state = apply_gate(state, circuit.gates[gate_id], axes)
        for node in by_boundary.get(boundary, ()):
            result.intermediate[node] = reduced_state(state, axes[node.qubit])
        if boundary in checkpoints:
            result.columns[boundary] = state.ravel()
    if inspect_locals:
        result.inspected = {qubit: reduced_state(state, axis) for qubit, axis in axes.items()}
    if include_final:
        result.final = state.ravel()
        result.ends = {qubit: reduced_state(state, axis) for qubit, axis in axes.items()}
    return result
