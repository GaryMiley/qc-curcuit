"""Schedule gates from the order on each participating wire."""


def schedule(gates, floor):
    latest = {}
    positions = {}
    for gate in gates:
        ready = max(latest.get(qubit, 0) for qubit in gate.qubits) + 1
        column = max(ready, floor(gate))
        positions[gate.id] = column
        for qubit in gate.qubits:
            latest[qubit] = column
    return positions


def group_layers(positions):
    columns = [[] for _ in range(max(positions.values(), default=0))]
    for gate_id, column in positions.items():
        columns[column - 1].append(gate_id)
    return tuple(map(tuple, columns))
