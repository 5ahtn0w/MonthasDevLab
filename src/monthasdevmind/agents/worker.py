"""Una chiamata di strumento isolata in un processo, terminabile senza lasciare thread."""

import json
import sys
from pathlib import Path

from monthasdevmind.agents.tools import execute_tool

if __name__ == "__main__":
    root, state, name, args = json.load(sys.stdin)
    print(
        json.dumps(execute_tool(Path(root), Path(state), name, args), allow_nan=False)
    )
