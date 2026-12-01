"""Read and atomically replace circuit documents."""

import os
import tempfile
from pathlib import Path

from .model import Circuit


def load(path: Path):
    with path.open(encoding='utf-8-sig') as stream:
        text = stream.read(1_000_001)
    if len(text) > 1_000_000:
        raise ValueError('线路文件过大')
    return Circuit.from_json(text)


def save(path: Path, circuit: Circuit):
    content = circuit.to_json()
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n',
                                         dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
