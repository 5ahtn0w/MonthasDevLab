"""Singola chiamata isolata, interrompibile senza lasciare thread di ricerca."""

import json
import sys
from pathlib import Path

from .tools import execute

if __name__ == "__main__":
    root, state, name, args = json.load(sys.stdin)
    print(json.dumps(execute(Path(root), Path(state), name, args), allow_nan=False))
