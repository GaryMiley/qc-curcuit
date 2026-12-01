"""Exchange straight-line OpenQASM 3 circuits using the standard gate library."""

import json
import math
import re
from dataclasses import asdict

from .gates import GATES
from .layout import schedule
from .model import FILE_VERSION, MAX_COLUMNS, MAX_GATES, MAX_QUBITS, Circuit, Gate


_QASM_NAMES = {'CNOT': 'cx', 'I': 'id'}
_EDITOR_NAMES = {_QASM_NAMES.get(kind, kind.lower()): kind for kind in GATES}
_EDITOR_NAMES.update({'CX': 'CNOT', 'cphase': 'CP'})
_MAX_SOURCE_LENGTH = 1_000_000
_PRESET_RADIANS = {0: '0.0', 22.5: 'pi/8', 30: 'pi/6', 45: 'pi/4', 60: 'pi/3',
                   90: 'pi/2', 135: '3*pi/4', 180: 'pi', 270: '3*pi/2', 360: '2*pi'}
_NUMBER = r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?'
_SIGNED_NUMBER = rf'[+-]?\s*{_NUMBER}'
_RADIANS = re.compile(_SIGNED_NUMBER)
_DEGREE_CONVERSION = re.compile(rf'({_SIGNED_NUMBER})\s*\*\s*\(\s*(?:pi|π)\s*/\s*180\s*\)')
_PI_MULTIPLE = re.compile(rf'(?P<sign>[+-]?)\s*(?:(?P<factor>{_NUMBER})\s*\*\s*)?'
                          rf'(?:pi|π)(?:\s*/\s*(?P<divisor>{_NUMBER}))?')
_COMMENT_OR_STRING = re.compile(r'"[^"\r\n]*"|//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)')
_STATEMENT = re.compile(r'[^;]+;?|;')
_REGISTER = re.compile(r'qubit\s*\[\s*([0-9]+)\s*\]\s*q')
_OPERAND = re.compile(r'q\s*\[\s*([0-9]+)\s*\]')
_OPERATION = re.compile(
    r'([A-Za-z][A-Za-z0-9]*)\b\s*(?:\((.*)\)\s*)?(q\s*\[.*)', re.DOTALL,
)


def dumps(circuit: Circuit, compact: bool = False) -> str:
    """Write the visible gate order and prepare the circuit's saved initial bits."""
    indices = {qubit: index for index, qubit in enumerate(circuit.initial)}
    lines = ['OPENQASM 3.0;', 'include "stdgates.inc";', f'qubit[{len(indices)}] q;', 'reset q;']
    lines.extend(f'x q[{indices[qubit]}];' for qubit, bit in circuit.initial.items() if bit)
    for layer in circuit.layers(compact):
        if layer:
            lines.append('')
        for gate_id in layer:
            gate = circuit.gates[gate_id]
            name = _QASM_NAMES.get(gate.kind, gate.kind.lower())
            if gate.degrees is not None:
                angle = _PRESET_RADIANS.get(abs(gate.degrees))
                if angle is None:
                    radians = math.radians(gate.degrees)
                    # Retain the original precision if converting a decimal radian
                    # literal back to degrees would change the entered value.
                    angle = (repr(radians) if math.degrees(radians) == gate.degrees
                             else f'{gate.degrees!r}*(pi/180)')
                elif gate.degrees < 0:
                    angle = '-' + angle
                name = f'{name}({angle})'
            operands = ', '.join(f'q[{indices[qubit]}]' for qubit in gate.qubits)
            lines.append(f'{name} {operands};')
    return '\n'.join(lines) + '\n'


def _error(line, message):
    return ValueError(f'OpenQASM 第 {line} 行：{message}')


def _statements(source):
    source = source.removeprefix('\ufeff').replace('\r\n', '\n').replace('\r', '\n')

    def replace_comment(match):
        comment = match[0]
        if comment.startswith('"'):
            return comment
        if comment.startswith('/*') and not comment[2:].endswith('*/'):
            raise _error(source.count('\n', 0, match.start()) + 1, '块注释未结束')
        return re.sub(r'[^\n]', ' ', comment)

    line = 1
    for match in _STATEMENT.finditer(_COMMENT_OR_STRING.sub(replace_comment, source)):
        segment = match[0]
        statement_line = line + segment[:len(segment) - len(segment.lstrip())].count('\n')
        line += segment.count('\n')
        statement = segment.strip()
        if statement:
            if not statement.endswith(';'):
                raise _error(statement_line, '语句缺少分号')
            yield statement_line, statement[:-1].rstrip()


def _degrees(expression, line):
    try:
        if _RADIANS.fullmatch(expression):
            degrees = math.degrees(float(re.sub(r'\s+', '', expression)))
        elif match := _DEGREE_CONVERSION.fullmatch(expression):
            degrees = float(re.sub(r'\s+', '', match[1]))
        elif match := _PI_MULTIPLE.fullmatch(expression):
            factor = float(match['factor'] or '1')
            divisor = float(match['divisor'] or '1')
            if not math.isfinite(factor) or not math.isfinite(divisor):
                raise ValueError
            degrees = (factor / divisor) * (-180 if match['sign'] == '-' else 180)
        else:
            raise ValueError
        if math.isfinite(degrees):
            return degrees
    except (ValueError, ZeroDivisionError):
        pass
    raise _error(line, '角度必须是有限的弧度数值或 π 的简单倍数（例如 -3*pi/4）')


def _bounded_index(token, maximum):
    digits = token.lstrip('0') or '0'
    return int(digits) if len(digits) <= len(str(maximum)) else maximum + 1


def _read_gate(statement, line, count, gate_id):
    operation = _OPERATION.fullmatch(statement)
    if operation is None or operation[1] not in _EDITOR_NAMES:
        raise _error(line, '仅支持标准库中的编辑器量子门及 q[编号] 格式的操作数')
    name, angle, operands = operation.groups()
    kind = _EDITOR_NAMES[name]
    spec = GATES[kind]
    references = [_OPERAND.fullmatch(operand.strip()) for operand in operands.split(',')]
    if len(references) != spec.arity or any(reference is None for reference in references):
        raise _error(line, f'{name} 需要 {spec.arity} 个 q[编号] 操作数')
    qubits = tuple(_bounded_index(reference[1], count) for reference in references)
    if max(qubits) >= count or len(set(qubits)) != len(qubits):
        raise _error(line, '比特编号超出寄存器范围或重复')
    if spec.angled != (angle is not None):
        raise _error(line, f'{name} ' + ('需要一个角度参数' if spec.angled else '没有角度参数'))
    degrees = _degrees(angle.strip(), line) if angle is not None else None
    return Gate(gate_id, kind, qubits, degrees, 1)


def loads(source: str) -> Circuit:
    """Read the supported unitary subset with an optional leading ``reset q``.

    The editor starts in |0…0⟩ and imports X preparations as ordinary gates.
    Dependencies on each wire are preserved when disjoint gates share a column.
    """
    if len(source) > _MAX_SOURCE_LENGTH:
        raise ValueError('OpenQASM 内容过大')
    statements = _statements(source)
    line, version = next(statements, (1, ''))
    if not re.fullmatch(r'OPENQASM\s+3(?:\.0)?', version):
        raise _error(line, '需要 OPENQASM 3.0 版本声明')
    line, include = next(statements, (line, ''))
    if not re.fullmatch(r'include\s+"stdgates\.inc"', include):
        raise _error(line, '需要 include "stdgates.inc" 声明')
    line, declaration = next(statements, (line, ''))
    register = _REGISTER.fullmatch(declaration)
    if register is None:
        raise _error(line, '需要单个 qubit[数量] q 寄存器声明')
    count = _bounded_index(register[1], MAX_QUBITS)
    if not 1 <= count <= MAX_QUBITS:
        raise _error(line, f'比特数量必须在 1 至 {MAX_QUBITS} 之间')

    gates = []
    may_reset = True
    for line, statement in statements:
        if re.fullmatch(r'reset\s+q', statement):
            if not may_reset:
                raise _error(line, 'reset q 只能在寄存器声明之后、所有门之前出现一次')
        else:
            if len(gates) >= MAX_GATES * MAX_QUBITS:
                raise _error(line, '量子门数量超出支持的范围')
            gates.append(_read_gate(statement, line, count, len(gates)))
        may_reset = False

    columns = schedule(gates, lambda gate: 1)
    if max(columns.values(), default=0) > MAX_COLUMNS:
        raise _error(line, f'线路深度超过 {MAX_COLUMNS} 列')
    return Circuit.from_json(json.dumps({
        'version': FILE_VERSION,
        'qubits': [{'id': index, 'initial': 0} for index in range(count)],
        'gates': [dict(asdict(gate), column=columns[gate.id]) for gate in gates],
    }))
