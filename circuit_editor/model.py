"""Editable circuit and versioned file format, independent of the UI."""

import json
import math
from dataclasses import asdict, dataclass, replace

from .gates import GATES, GLOBAL_GATES
from .layout import group_layers, schedule

MAX_QUBITS = 16
MAX_GATES = 200
MAX_COLUMNS = 400
FILE_VERSION = 1


@dataclass(frozen=True)
class Node:
    qubit: int
    boundary: int

    @property
    def label(self):
        return f'q{self.qubit} · {self.boundary}'

    def selectable(self, depth: int):
        # With no gates, the initial node is also the endpoint.
        return 0 <= self.boundary < max(1, depth)


@dataclass(frozen=True)
class Gate:
    id: int
    kind: str
    qubits: tuple[int, ...]
    degrees: float | None
    column: int
    compact_min: int = 1


def validate_angle(kind, degrees):
    if not GATES[kind].angled:
        if degrees is not None:
            raise ValueError('该门没有角度参数')
        return None
    if type(degrees) not in (float, int):
        raise ValueError('请输入有限的角度数值')
    try:
        degrees = float(degrees)
    except OverflowError as error:
        raise ValueError('请输入有限的角度数值') from error
    if not math.isfinite(degrees):
        raise ValueError('请输入有限的角度数值')
    return degrees


class Circuit:
    def __init__(self):
        self.initial = {0: 0}
        self.gates: dict[int, Gate] = {}
        self._next_qubit = 1
        self._next_gate = 0

    @classmethod
    def with_qubits(cls, count):
        if not 1 <= count <= MAX_QUBITS:
            raise ValueError('比特数量超出范围')
        circuit = cls()
        for _ in range(count - 1):
            circuit.add_qubit()
        return circuit

    def add_qubit(self):
        if len(self.initial) >= MAX_QUBITS:
            raise ValueError(f'最多支持 {MAX_QUBITS} 个比特')
        qubit = self._next_qubit
        self.initial[qubit] = 0
        self._next_qubit += 1
        return qubit

    def toggle_initial(self, qubit):
        self.initial[qubit] ^= 1

    def remove_qubit(self, qubit):
        if len(self.initial) == 1:
            raise ValueError('至少保留一个比特')
        del self.initial[qubit]
        self.gates = {gate.id: gate for gate in self.gates.values() if qubit not in gate.qubits}
        self._remove_empty_columns()

    def remove_gate(self, gate_id):
        del self.gates[gate_id]
        self._remove_empty_columns()

    def _remove_empty_columns(self):
        occupied = sorted({gate.column for gate in self.gates.values()})
        new_columns = {column: index for index, column in enumerate(occupied, 1)}
        self.gates = {
            gate.id: replace(gate, column=new_columns[gate.column],
                             compact_min=min(gate.compact_min, new_columns[gate.column]))
            for gate in self.gates.values()
        }

    def _ordered(self):
        return sorted(self.gates.values(), key=lambda gate: (gate.column, gate.id))

    def positions(self, compact=False):
        ordered = self._ordered()
        if compact:
            return schedule(ordered, lambda gate: gate.compact_min)
        return {gate.id: gate.column for gate in ordered}

    def layers(self, compact=False):
        return group_layers(self.positions(compact))

    def _validate_operands(self, kind, qubits):
        if (kind not in GATES or not qubits
                or (kind not in GLOBAL_GATES and len(qubits) != GATES[kind].arity)
                or any(type(qubit) is not int or qubit not in self.initial for qubit in qubits)
                or len(set(qubits)) != len(qubits)):
            raise ValueError('量子门与所选比特不匹配')

    def edit_gate(self, gate_id, degrees, reverse=False):
        gate = self.gates[gate_id]
        self.gates[gate_id] = replace(gate, degrees=validate_angle(gate.kind, degrees),
                                      qubits=gate.qubits[::-1] if reverse else gate.qubits)

    def insert(self, node, kind, *, second=None, targets=None, degrees=None, reverse=False, compact=False):
        operands = (node.qubit,) if second is None else (node.qubit, second)
        if targets is not None:
            if second is not None or kind not in GLOBAL_GATES:
                raise ValueError('请选择可批量添加的单比特门')
            operands = tuple(targets)
        self._validate_operands(kind, operands)
        count = len(operands) if targets is not None else 1
        if len(self.gates) + count > MAX_GATES:
            raise ValueError(f'最多支持 {MAX_GATES} 道门（含空门）')
        degrees = validate_angle(kind, degrees)
        positions = self.positions(compact)
        if not 0 <= node.boundary <= max(positions.values(), default=0):
            raise ValueError('请选择线路上的有效节点')
        target = node.boundary + 1
        new = Gate(self._next_gate, kind, operands[::-1] if reverse else operands,
                   degrees, target, target if compact else 1)
        affected = set(operands)
        ordered = self._ordered()
        if compact:
            # Compact columns are a topological order even when a predecessor
            # appears later in the ordinary view on a different wire.
            ordered.sort(key=lambda gate: positions[gate.id])
            successor = next((index for index, gate in enumerate(ordered)
                              if positions[gate.id] >= target), len(ordered))
            new = replace(new, column=min(target, max((gate.column for gate in ordered), default=0) + 1))
            ordered.insert(successor, new)
            columns = schedule(ordered, lambda gate: gate.column)
            updated = [replace(gate, column=columns[gate.id]) for gate in ordered]
        else:
            collision = any(gate.column == target and affected.intersection(gate.qubits)
                            for gate in ordered)
            updated = [replace(gate, column=gate.column + 1)
                       if collision and gate.column >= target else gate for gate in ordered]
            updated.append(new)
        compact_columns = schedule(sorted(updated, key=lambda gate: (gate.column, gate.id)),
                                   lambda gate: gate.compact_min)
        if max(max(compact_columns.values()), max(gate.column for gate in updated)) > MAX_COLUMNS:
            raise ValueError(f'线路超过 {MAX_COLUMNS} 列，请删除部分占位或门')
        self.gates = {gate.id: gate for gate in updated}
        self._next_gate += 1
        self._split_batch(self.gates[new.id])
        return new.id

    def _split_batch(self, gate):
        if gate.kind not in GLOBAL_GATES or len(gate.qubits) == 1:
            return
        self.gates[gate.id] = replace(gate, qubits=(gate.qubits[0],))
        for qubit in gate.qubits[1:]:
            self.gates[self._next_gate] = replace(gate, id=self._next_gate, qubits=(qubit,))
            self._next_gate += 1

    def to_json(self):
        return json.dumps({'version': FILE_VERSION,
                           'qubits': [{'id': qubit, 'initial': bit} for qubit, bit in self.initial.items()],
                           'gates': [asdict(gate) for gate in self._ordered()]},
                          indent=2, allow_nan=False) + '\n'

    @classmethod
    def from_json(cls, content):
        circuit = cls()
        try:
            data = json.loads(content)
            if type(data['version']) is not int or data['version'] != FILE_VERSION:
                raise ValueError('不支持此线路文件版本')
            qubits, gates = data['qubits'], data['gates']
            if (not isinstance(qubits, list) or not isinstance(gates, list)
                    or not 1 <= len(qubits) <= MAX_QUBITS or len(gates) > MAX_GATES * MAX_QUBITS):
                raise ValueError('线路文件超出支持的比特或门数量')
            circuit.initial.clear()
            for row in qubits:
                qubit, bit = row['id'], row['initial']
                if type(qubit) is not int or qubit < 0 or qubit in circuit.initial:
                    raise ValueError('无效或重复的比特编号')
                if type(bit) is not int or bit not in (0, 1):
                    raise ValueError('初态必须是 0 或 1')
                circuit.initial[qubit] = bit
            occupied = set()
            for row in gates:
                gate = Gate(**row)
                if (type(gate.id) is not int or gate.id < 0 or gate.id in circuit.gates
                        or type(gate.column) is not int or not 1 <= gate.column <= MAX_COLUMNS
                        or type(gate.compact_min) is not int or not 1 <= gate.compact_min <= gate.column
                        or not isinstance(gate.qubits, list)):
                    raise ValueError('无效的门编号或列位置')
                circuit._validate_operands(gate.kind, gate.qubits)
                cells = {(qubit, gate.column) for qubit in gate.qubits}
                if occupied.intersection(cells):
                    raise ValueError('同一列中的门占用了同一比特')
                occupied.update(cells)
                circuit.gates[gate.id] = replace(gate, qubits=tuple(gate.qubits),
                                                 degrees=validate_angle(gate.kind, gate.degrees))
        except (TypeError, KeyError, RecursionError, json.JSONDecodeError) as error:
            raise ValueError('无法读取线路 JSON 文件') from error
        if len(circuit.layers(True)) > MAX_COLUMNS:
            raise ValueError('线路列数超出范围')
        circuit._next_qubit = max(circuit.initial) + 1
        circuit._next_gate = max(circuit.gates, default=-1) + 1
        for gate in tuple(circuit.gates.values()):
            circuit._split_batch(gate)
        return circuit
