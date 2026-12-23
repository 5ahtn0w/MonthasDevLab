"""Configurazione locale e diagnostiche per VS Code, senza dipendenze aggiuntive."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path, PureWindowsPath
from typing import Any

ROOT = "${workspaceFolder}"
PROJECT = "${env:MDM_PROJECT}"
MODULE = "monthasdevmind.integrations.vscode"
PATTERN = r"^(.+?):(\d+):(\d+): (error|warning|info) ([A-Za-z0-9_.-]+): (.+)$"


def launch(*args: str) -> list[str]:
    """Argomenti distinti anche per percorsi con spazi, senza shell."""
    return [
        "run",
        "--offline",
        "--no-sync",
        "--directory",
        PROJECT,
        "python",
        "-I",
        "-m",
        *args,
    ]


def configuration() -> dict[str, dict[str, Any]]:
    """Restituisce i due documenti portabili, senza incorporare percorsi locali."""
    product = "monthasdevmind"
    server = {
        "type": "stdio",
        "command": "uv",
        "args": launch(
            product,
            "mcp",
            "--repository",
            ROOT,
            "--tools",
            "index_status",
            "search",
            "symbols",
            "impact",
            "list_recommendations",
        ),
    }
    matcher = {
        "owner": product,
        "fileLocation": ["relative", ROOT],
        "pattern": {
            "regexp": PATTERN,
            "file": 1,
            "line": 2,
            "column": 3,
            "severity": 4,
            "code": 5,
            "message": 6,
        },
    }
    tasks = []
    for label, args in [
        ("Check", [MODULE, "check", ROOT]),
        (
            "Search",
            [
                product,
                "search",
                "--repository",
                ROOT,
                "--mode",
                "lexical",
                "--",
                "${input:query}",
            ],
        ),
        (
            "Symbols",
            [product, "symbols", "--repository", ROOT, "--", "${relativeFile}"],
        ),
        ("Impact", [product, "impact", "--repository", ROOT, "--", "${input:target}"]),
        (
            "Recommendations",
            [product, "recommendations", "score", "--repository", ROOT, "--no-ruff"],
        ),
        ("Analyze changes", [MODULE, "changes", ROOT]),
    ]:
        tasks.append(
            {
                "label": "MonthasDevMind: " + label,
                "type": "process",
                "command": "uv",
                "args": launch(*args),
                "problemMatcher": [matcher] if label == "Analyze changes" else [],
            }
        )
    inputs = [
        {"id": name, "type": "promptString", "description": label}
        for name, label in [("query", "Testo da cercare"), ("target", "Simbolo o file")]
    ]
    return {
        "mcp.json": {"servers": {product: server}},
        "tasks.json": {"version": "2.0.0", "tasks": tasks, "inputs": inputs},
    }


def setup(root: Path, write: bool = False) -> str:
    """Convalida entrambi i file prima di creare esclusivamente quelli mancanti."""
    folder = root / ".vscode"
    if (
        folder.is_symlink()
        or folder.is_junction()
        or (folder.exists() and not folder.is_dir())
    ):
        raise ValueError("directory .vscode non valida")
    missing = {}
    for name, expected in configuration().items():
        path = folder / name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"{name}: percorso non valido")
        if not path.exists():
            missing[path] = expected
        else:
            try:
                current = json.loads(path.read_text(encoding="utf-8"))
            except (UnicodeError, json.JSONDecodeError) as exc:
                raise ValueError(
                    f"{name}: verificare JSON o unire manualmente"
                ) from exc
            if current != expected:
                raise ValueError(f"{name}: configurazione diversa, unire manualmente")
    if missing and not write:
        raise ValueError(
            "configurazione assente: esaminare preview e confermare con install --write"
        )
    if missing:
        folder.mkdir(exist_ok=True)
        for path, data in missing.items():
            with path.open("x", encoding="utf-8") as stream:
                json.dump(data, stream, indent=2)
                stream.write("\n")
    return "Configurazione verificata"


def diagnostic(item: dict[str, Any]) -> str:
    """Converte una segnalazione quality in una riga Problems relativa alla radice."""
    file = item["file"].replace(chr(92), "/")
    if (
        not file
        or PureWindowsPath(file).anchor
        or ".." in file.split("/")
        or not file.isprintable()
        or ":" in file
    ):
        raise ValueError("percorso diagnostico non valido")
    level = {
        "critical": "error",
        "high": "error",
        "error": "error",
        "info": "info",
        "low": "info",
    }.get(item["severity"].lower(), "warning")
    message = " ".join(item["message"].split())
    line = f"{file}:{max(1, item['line'])}:{max(1, item['column'])}: {level} {item['rule_id']}: {message}"
    if not re.fullmatch(PATTERN, line) or not line.isprintable():
        raise ValueError("diagnostica non valida")
    return line


def changes(root: Path) -> int:
    """Analizza i file tracciati modificati rispetto a HEAD e ancora presenti."""

    def run(*argv: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            argv, cwd=root, capture_output=True, timeout=120, check=False
        )

    diff = run(
        "git",
        "diff",
        "--no-ext-diff",
        "--name-only",
        "--diff-filter=ACMRT",
        "-z",
        "HEAD",
        "--",
    )
    if diff.returncode:
        raise ValueError("verificare repository Git e HEAD")
    paths = {os.fsdecode(p) for p in diff.stdout.split(bytes(1)) if p}
    if not paths:
        print("Nessuna modifica tracciata analizzabile")
        return 0
    result = run(
        sys.executable,
        "-I",
        "-m",
        "monthasdevmind",
        "quality",
        "--repository",
        str(root),
        "--no-ruff",
        "--json",
        "--max-findings",
        "10000",
    )
    if result.returncode not in (0, 7):
        raise ValueError("quality non disponibile, verificare indice e configurazione")
    doc = json.loads(result.stdout)
    lines = [diagnostic(f) for f in doc["findings"] if f["file"] in paths]
    for line in lines:
        print(line)
    if result.returncode or not doc["complete"] or doc["findings_truncated"]:
        print("Analisi parziale", file=sys.stderr)
        return 7
    print(f"File modificati: {len(paths)}, segnalazioni: {len(lines)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Anteprima, installazione esplicita, verifica locale o diagnostiche."""
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["preview", "install", "check", "changes"])
    parser.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve(strict=True)
        if not root.is_dir():
            raise ValueError("specificare la cartella di lavoro")
        if args.action == "preview":
            print(json.dumps(configuration(), indent=2))
            return 0
        if args.action == "changes":
            return changes(root)
        if args.action == "install" and not args.write:
            raise ValueError("confermare con --write")
        if args.action == "check":
            if not shutil.which("uv"):
                raise ValueError("installare uv e aggiungerlo al PATH")
            if not shutil.which("code") and os.environ.get("TERM_PROGRAM") != "vscode":
                raise ValueError("aprire VS Code o aggiungere code al PATH")
            project = Path(os.environ.get("MDM_PROJECT", ""))
            if not project.is_absolute() or not (project / "pyproject.toml").is_file():
                raise ValueError("impostare MDM_PROJECT sulla radice del prodotto")
        print(setup(root, args.action == "install"))
        if args.action == "check":
            print("Stato runtime da verificare in MCP: List Servers con index_status")
        return 0
    except subprocess.TimeoutExpired:
        print("Tempo scaduto", file=sys.stderr)
        return 124
    except KeyboardInterrupt:
        return 130
    except OSError:
        print("Verificare permessi, percorsi e disponibilità di Git", file=sys.stderr)
    except (KeyError, TypeError, json.JSONDecodeError):
        print("Risposta CLI non valida", file=sys.stderr)
    except ValueError as exc:
        print(exc, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
