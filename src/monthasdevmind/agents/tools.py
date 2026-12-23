"""Strumenti in sola lettura degli agenti (F018 ``context.tools``), sopra le API esistenti.

Ogni strumento usa la lettura protetta F003/F004 e i motori già pronti (scanner, ricerca
lessicale F011, simboli F013, grafo F015, impatto F016, qualità F017, memoria F022 in
sola lettura): nessuno scrive
nella repo, nessuno esegue il codice analizzato. Ruff (se richiesto) è l'unico processo
esterno ed è dichiarato nel costo (``processes=1``) che il budget F023 conta.

Esecuzione: :func:`subprocess_runner` lancia ``python -m monthasdevmind.agents.worker``
per ogni chiamata, con timeout e ``kill`` alla scadenza (come il worker MCP): una
ricerca bloccante non sopravvive allo step che l'ha chiesta.

Gli errori del motore tornano come dati (``{"error": codice}``), mai come vuoto: un
indice mancante o vecchio non è «nessun problema».
"""

from __future__ import annotations

import ast
import asyncio
import json
import os
import signal
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from monthasdevmind.agents.base import Capability
from monthasdevmind.agents.policy import ToolSpec

__all__ = ["TOOL_SPECS", "execute_tool", "subprocess_runner"]

TOOL_SPECS: dict[str, ToolSpec] = {
    spec.name: spec
    for spec in (
        ToolSpec("files", Capability.READ_REPOSITORY, description="file ammessi"),
        ToolSpec(
            "search", Capability.SEARCH_KNOWLEDGE, description="ricerca lessicale"
        ),
        ToolSpec(
            "symbols", Capability.READ_REPOSITORY, description="simboli di un file"
        ),
        ToolSpec("graph", Capability.READ_REPOSITORY, description="moduli e cicli"),
        ToolSpec(
            "impact", Capability.READ_REPOSITORY, description="impatto di un simbolo"
        ),
        ToolSpec(
            "quality", Capability.READ_REPOSITORY, description="qualità senza Ruff"
        ),
        ToolSpec(
            "quality_ruff",
            Capability.READ_REPOSITORY,
            processes=1,
            description="qualità con Ruff",
        ),
        ToolSpec("docstrings", Capability.READ_REPOSITORY, description="docstring"),
        ToolSpec(
            "risky_calls", Capability.READ_REPOSITORY, description="chiamate a rischio"
        ),
        ToolSpec(
            "memory", Capability.SEARCH_KNOWLEDGE, description="note del progetto"
        ),
    )
}

MAX_OUTPUT = 4 * 1024 * 1024
MAX_ITEMS = 500


def _policy(root: Path):
    from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig

    return FileAccessPolicy(PolicyConfig(root=root))


def _files(root: Path) -> list[str]:
    from monthasdevmind.knowledge.scanner import RepositoryScanner

    scanner = RepositoryScanner(repository_path=str(root), policy=_policy(root))
    return sorted(i.relative_path.as_posix() for i in scanner.scan_with_metadata())


def _reader(root: Path):
    from monthasdevmind.knowledge.reader import ContentReader

    reader = ContentReader(_policy(root))
    return lambda rel: reader.read(root / rel)


def _graph(root: Path, state: Path):
    from monthasdevmind.knowledge.local_index import load_code_graph

    return load_code_graph(root, state)


def _tool_files(root: Path, state: Path, args: Mapping[str, Any]) -> dict[str, Any]:
    files = _files(root)
    return {
        "files": files[:MAX_ITEMS],
        "total": len(files),
        "truncated": len(files) > MAX_ITEMS,
    }


def _tool_search(root: Path, state: Path, args: Mapping[str, Any]) -> dict[str, Any]:
    from monthasdevmind.knowledge.local_index import search_repository

    query = str(args.get("query", "")).strip()
    if not query:
        return {"error": "invalid_argument"}
    top_k = int(args.get("top_k", 10))
    _, hits = search_repository(
        root, state, query, mode="lexical", top_k=min(top_k, 20)
    )
    return {
        "results": [
            {"path": h.path, "start_line": h.start_line, "score": round(h.score, 6)}
            for h in hits
        ]
    }


def _tool_symbols(root: Path, state: Path, args: Mapping[str, Any]) -> dict[str, Any]:
    from monthasdevmind.intelligence.symbols import extract_symbols
    from monthasdevmind.knowledge.changes import normalize_relative_path

    rel = normalize_relative_path(str(args.get("file", "")))
    extraction = extract_symbols(_reader(root)(rel), rel)
    return {
        "status": str(extraction.status),
        "symbols": [s.to_json() for s in extraction.symbols][:MAX_ITEMS],
    }


def _tool_graph(root: Path, state: Path, args: Mapping[str, Any]) -> dict[str, Any]:
    from monthasdevmind.intelligence.graph import NodeKind

    graph = _graph(root, state)
    modules = graph.nodes(NodeKind.MODULE)
    fan_in: dict[str, int] = {}
    for edge in graph.edges():
        if edge.kind == "imports":
            target = graph.node(edge.target)
            if target is not None and target.kind is NodeKind.MODULE:
                fan_in[target.label] = fan_in.get(target.label, 0) + 1
    top = sorted(fan_in.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    return {
        "snapshot_id": graph.snapshot_id,
        "modules": len(modules),
        "cycles": [sorted(c) for c in graph.module_cycles()][:50],
        "top_imported": [{"module": m, "importers": n} for m, n in top],
    }


def _tool_impact(root: Path, state: Path, args: Mapping[str, Any]) -> dict[str, Any]:
    from monthasdevmind.intelligence.impact import ImpactAnalyzer, ImpactError
    from monthasdevmind.knowledge.local_index import search_repository

    target = str(args.get("target", "")).strip()
    if not target:
        return {"error": "invalid_argument"}
    graph = _graph(root, state)

    def search(name: str):
        return search_repository(root, state, name, mode="lexical", top_k=20)[1]

    try:
        report = ImpactAnalyzer(graph, search=search).analyze([target])
    except ImpactError as error:
        return {"error": getattr(error, "code", type(error).__name__)}
    return report.to_json()


def _quality(root: Path, state: Path, ruff: bool) -> dict[str, Any]:
    from monthasdevmind.intelligence.quality import (
        AstMetricsPlugin,
        CodeQualityAnalyzer,
        GraphRulesPlugin,
        RuffPlugin,
    )

    files = _files(root)
    read = _reader(root)
    plugins = [
        AstMetricsPlugin(read),
        GraphRulesPlugin(lambda: _graph(root, state), read),
    ]
    if ruff:
        plugins.append(RuffPlugin())
    doc = CodeQualityAnalyzer(plugins).analyze(root, files).to_json()
    doc["findings_truncated"] = len(doc["findings"]) > MAX_ITEMS
    doc["findings"] = doc["findings"][:MAX_ITEMS]
    return doc


def _tool_quality(root: Path, state: Path, args: Mapping[str, Any]) -> dict[str, Any]:
    return _quality(root, state, ruff=False)


def _tool_quality_ruff(
    root: Path, state: Path, args: Mapping[str, Any]
) -> dict[str, Any]:
    return _quality(root, state, ruff=True)


def _is_test_file(rel: str) -> bool:
    parts = PurePosixPath(rel).parts
    name = parts[-1]
    return (
        any(p in ("tests", "test") for p in parts[:-1])
        or name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
    )


def _tool_docstrings(
    root: Path, state: Path, args: Mapping[str, Any]
) -> dict[str, Any]:
    """Definizioni pubbliche Python senza docstring, per file (solo AST, nessuna esecuzione)."""
    files = _files(root)
    read = _reader(root)
    missing: list[dict[str, Any]] = []
    public = 0
    unreadable: list[str] = []
    excluded = 0
    for rel in (f for f in files if f.endswith(".py")):
        if _is_test_file(rel):
            excluded += 1
            continue
        try:
            tree = ast.parse(read(rel))
        except (SyntaxError, ValueError, OSError):
            unreadable.append(rel)
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.name.startswith("_"):
                    continue
                public += 1
                if ast.get_docstring(node) is None:
                    missing.append(
                        {"file": rel, "line": node.lineno, "name": node.name}
                    )
    missing.sort(key=lambda m: (m["file"], m["line"]))
    return {
        "public_definitions": public,
        "missing": missing[:MAX_ITEMS],
        "missing_total": len(missing),
        "unreadable": unreadable[:MAX_ITEMS],
        "test_files_excluded": excluded,
    }


_RISKY = {
    "eval": "dynamic_eval",
    "exec": "dynamic_exec",
    "os.system": "shell_command",
    "os.popen": "shell_command",
    "pickle.loads": "unsafe_deserialization",
    "pickle.load": "unsafe_deserialization",
    "marshal.loads": "unsafe_deserialization",
    "yaml.load": "unsafe_yaml_load",
}


def _dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_dotted(node.value)}.{node.attr}"
    return ""


def _tool_risky_calls(
    root: Path, state: Path, args: Mapping[str, Any]
) -> dict[str, Any]:
    """Chiamate Python note per rischio (eval/exec, shell, deserializzazione insicura).

    Solo AST: non vede codice generato a runtime, segreti nella storia git, dipendenze
    vulnerabili, linguaggi diversi da Python né alias di import come
    ``from os import system`` (lo dice ``not_covered``); i file non analizzabili
    finiscono in ``unreadable``.
    """
    files = _files(root)
    read = _reader(root)
    found: list[dict[str, Any]] = []
    scanned = 0
    unreadable: list[str] = []
    for rel in (f for f in files if f.endswith(".py")):
        try:
            tree = ast.parse(read(rel))
        except (SyntaxError, ValueError, OSError):
            unreadable.append(rel)
            continue
        scanned += 1
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = _dotted(node.func)
            rule = _RISKY.get(name)
            if name == "yaml.load" and any(k.arg == "Loader" for k in node.keywords):
                rule = None
            if name.startswith("subprocess.") and any(
                k.arg == "shell"
                # shell=1, shell="sì", shell=variabile: tutto ciò che non è un falso
                # scritto in chiaro vale come shell attiva
                and not (isinstance(k.value, ast.Constant) and not k.value.value)
                for k in node.keywords
            ):
                rule = "shell_true"
            if rule:
                found.append(
                    {"file": rel, "line": node.lineno, "rule": rule, "call": name}
                )
    found.sort(key=lambda f: (f["file"], f["line"], f["rule"]))
    return {
        "python_files_scanned": scanned,
        "findings": found[:MAX_ITEMS],
        "total": len(found),
        "unreadable": unreadable[:MAX_ITEMS],
        "not_covered": [
            "git_history_secrets",
            "dependency_vulnerabilities",
            "non_python",
            "import_aliases",
        ],
    }


def _tool_memory(root: Path, state: Path, args: Mapping[str, Any]) -> dict[str, Any]:
    """Note di progetto e preferenze approvate (F022), in sola lettura.

    Lo store che non esiste ancora è un vuoto valido (``store: absent``) e non viene
    creato; quello che c'è ma non si legge è un errore. Le note di sessione non escono.
    """
    from monthasdevmind.agents.memory import (
        MAX_LIMIT,
        MEMORY_FILE,
        MemoryQuery,
        MemoryScope,
        SQLiteAgentMemory,
    )
    from monthasdevmind.agents.memory import MemoryError as StoreError
    from monthasdevmind.cli_recommendations import project_id

    path = state / MEMORY_FILE
    if path.is_symlink():
        return {"error": "memory_unavailable"}
    if not path.is_file():
        return {"store": "absent", "notes": [], "truncated": False}
    limit = int(args.get("limit", 50))
    if not 1 <= limit < MAX_LIMIT:
        raise ValueError("limit")
    try:
        records = SQLiteAgentMemory(
            path, project_id=project_id(root), session_id="agents"
        ).query(
            MemoryQuery(
                text=str(args.get("text", "")),
                tags=tuple(str(t) for t in args.get("tags", ())),
                scopes=(MemoryScope.PROJECT, MemoryScope.PREFERENCE),
                limit=limit + 1,
            )
        )
    except StoreError as error:
        return {"error": "memory_unavailable", "detail": error.code}
    return {
        "store": "ok",
        "notes": [r.to_json() for r in records[:limit]],
        "truncated": len(records) > limit,
    }


_TOOLS = {
    "memory": _tool_memory,
    "risky_calls": _tool_risky_calls,
    "files": _tool_files,
    "search": _tool_search,
    "symbols": _tool_symbols,
    "graph": _tool_graph,
    "impact": _tool_impact,
    "quality": _tool_quality,
    "quality_ruff": _tool_quality_ruff,
    "docstrings": _tool_docstrings,
}


def _stale() -> tuple[type[BaseException], ...]:
    from monthasdevmind.cli_local import _STALE
    from monthasdevmind.knowledge.local_index import (
        IncompleteIndexError,
        StaleGraphError,
    )

    return (*_STALE, StaleGraphError, IncompleteIndexError)


def execute_tool(
    root: Path, state: Path, name: str, args: Mapping[str, Any]
) -> dict[str, Any]:
    """Esecuzione sincrona (nel worker). Errori del motore → ``{"error": codice}``."""
    from monthasdevmind.knowledge.policy import AccessDeniedError

    tool = _TOOLS.get(name)
    if tool is None:
        return {"error": "unknown_tool"}
    try:
        return tool(root, state, args)
    except FileNotFoundError:
        return {"error": "index_missing"}
    except _stale():
        return {"error": "index_stale"}
    except AccessDeniedError:
        return {"error": "access_denied"}
    except (ValueError, TypeError) as error:
        return {"error": "invalid_argument", "detail": type(error).__name__}


def subprocess_runner(root: Path, state: Path, command: Sequence[str] | None = None):
    """Runner per :class:`ToolGateway`: un processo per chiamata, terminato alla scadenza.

    ``command`` sostituisce il worker (solo per le prove del timeout)."""
    # -P: con -m Python metterebbe la cartella corrente in testa a sys.path, e un
    # monthasdevmind/agents/worker.py dentro la repo analizzata (non fidata) verrebbe
    # eseguito al posto del nostro quando si lancia `agents run` da lì (provato 22/12).
    argv = list(command or (sys.executable, "-P", "-m", "monthasdevmind.agents.worker"))

    async def run(name: str, args: Mapping[str, Any], timeout: float | None):
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            # gruppo di processi proprio: alla scadenza si chiude anche chi il worker
            # ha lanciato (Ruff), non solo il worker
            start_new_session=True,
        )
        try:
            request = json.dumps([str(root), str(state), name, dict(args)]).encode()
            out, _ = await asyncio.wait_for(proc.communicate(request), timeout)
        except TimeoutError:
            return {"error": "tool_timeout"}
        finally:
            if proc.returncode is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                await proc.wait()
        if proc.returncode != 0 or len(out) > MAX_OUTPUT:
            return {"error": "tool_failed"}
        try:
            return json.loads(out)
        except ValueError:
            return {"error": "tool_failed"}

    return run
