"""F017 — analisi della qualità del codice: metriche AST interne, regole sul grafo, adapter Ruff.

Plugin:
- ``ast`` (interno, sempre): funzioni lunghe, troppi parametri, complessità ciclomatica,
  annidamento profondo, ``except:`` nudo — solo Python, senza eseguire il codice;
- ``graph`` (interno, se c'è un grafo aggiornato di ``index``): cicli fra moduli e funzioni
  private senza alcun chiamante noto (candidati codice morto, mai certezza);
- ``ruff`` (esterno, se installato): ``ruff check --output-format json --no-fix --no-cache``
  con argomenti in lista, cwd = radice, file ammessi dopo ``--``, timeout, output limitato,
  ambiente minimo; eseguibile solo da allowlist e **mai** da dentro la repo analizzata.

Ogni plugin fallisce da solo (``failed``) senza falsificare gli altri; un plugin assente è
``unavailable`` e il report non si dichiara completo. Nessuna auto-correzione.

Tabella delle severità (documentata e testata):

| Origine | Severità |
|---|---|
| Ruff ``E9``, ``F`` (errori di sintassi, nomi indefiniti, import inutilizzati) | error |
| Ruff ``E``, ``W``, ``B``, ``S``, ``PL`` | warning |
| Ruff altre famiglie (stile, ``I``, ``UP``, ``SIM``, ``RUF``…) | info |
| Interne MDM001–MDM004, MDM007 | warning |
| MDM005 ciclo fra moduli | warning |
| MDM006 funzione privata senza chiamanti | info |

Finding equivalenti fra strumenti (stessa posizione, stessa regola canonica, es. ``E722`` e
``MDM007``) si contano una volta sola, tenendo quello di Ruff.
"""

from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

__all__ = [
    "AnalyzerPlugin",
    "AstMetricsPlugin",
    "CodeQualityAnalyzer",
    "GraphRulesPlugin",
    "PluginResult",
    "QualityFinding",
    "QualityReport",
    "RuffPlugin",
    "severity_for_ruff",
]

LIMITS = {"function_lines": 80, "parameters": 7, "complexity": 12, "nesting": 4}
_SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
_CANONICAL = {
    "E722": "bare-except",
    "MDM007": "bare-except",
    "C901": "complexity",
    "MDM003": "complexity",
    "PLR0913": "parameters",
    "MDM002": "parameters",
}


@dataclass(frozen=True, slots=True, order=True)
class QualityFinding:
    file: str
    line: int
    column: int
    rule_id: str
    severity: str
    message: str
    evidence: str
    tool: str
    fixable: bool = False

    def to_json(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "message": self.message,
            "file": self.file,
            "line": self.line,
            "column": self.column,
            "evidence": self.evidence,
            "tool": self.tool,
            "fixable": self.fixable,
        }


@dataclass(slots=True)
class PluginResult:
    name: str
    status: str  # ok | unavailable | failed
    reason: str = ""
    findings: list[QualityFinding] = field(default_factory=list)
    truncated: bool = False


class AnalyzerPlugin(Protocol):
    name: str

    def run(self, root: Path, files: Sequence[str]) -> PluginResult: ...


# ── plugin AST ───────────────────────────────────────────────────────────────────────

_BRANCHES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.ExceptHandler,
    ast.With,
    ast.AsyncWith,
    ast.IfExp,
    ast.comprehension,
    ast.Assert,
    ast.match_case,
)
_NESTING = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Try,
    ast.With,
    ast.AsyncWith,
    ast.Match,
)


def _complexity(node: ast.AST) -> int:
    score = 1
    for child in ast.walk(node):
        if child is not node and isinstance(
            child, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda
        ):
            continue
        if isinstance(child, _BRANCHES):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += len(child.values) - 1
    return score


def _nesting(node: ast.AST, depth: int = 0) -> int:
    best = depth
    for child in ast.iter_child_nodes(node):
        if isinstance(
            child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda
        ):
            continue
        best = max(
            best, _nesting(child, depth + 1 if isinstance(child, _NESTING) else depth)
        )
    return best


class AstMetricsPlugin:
    """Metriche sul solo AST dei file Python; JS/TS dichiarati non coperti."""

    name = "ast"

    def __init__(
        self, read: Callable[[str], str], limits: dict[str, int] | None = None
    ) -> None:
        self.read = read
        self.limits = {**LIMITS, **(limits or {})}

    def run(self, root: Path, files: Sequence[str]) -> PluginResult:
        result = PluginResult(self.name, "ok")
        skipped = 0
        for file in files:
            if not file.endswith((".py", ".pyi")):
                skipped += 1
                continue
            try:
                tree = ast.parse(self.read(file), filename="<analizzato>")
            except (SyntaxError, ValueError, RecursionError):
                result.findings.append(
                    QualityFinding(
                        file,
                        1,
                        0,
                        "MDM000",
                        "error",
                        "file non analizzabile",
                        "syntax_error",
                        self.name,
                    )
                )
                continue
            except (OSError, UnicodeDecodeError) as error:
                result.findings.append(
                    QualityFinding(
                        file,
                        1,
                        0,
                        "MDM000",
                        "error",
                        "file non leggibile",
                        type(error).__name__,
                        self.name,
                    )
                )
                continue
            self._file(file, tree, result.findings)
        if skipped:
            result.reason = f"non_python_files_not_measured={skipped}"
        return result

    def _file(self, file: str, tree: ast.AST, out: list[QualityFinding]) -> None:
        lim = self.limits
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                out.append(
                    QualityFinding(
                        file,
                        node.lineno,
                        node.col_offset,
                        "MDM007",
                        "warning",
                        "except senza tipo cattura anche KeyboardInterrupt",
                        "bare_except",
                        self.name,
                    )
                )
            if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            where = (file, node.lineno, node.col_offset)
            length = (node.end_lineno or node.lineno) - node.lineno + 1
            if length > lim["function_lines"]:
                out.append(
                    QualityFinding(
                        *where,
                        "MDM001",
                        "warning",
                        f"funzione {node.name} troppo lunga",
                        f"lines={length}>{lim['function_lines']}",
                        self.name,
                    )
                )
            args = node.args
            count = len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs)
            count -= 1 if args.args and args.args[0].arg in ("self", "cls") else 0
            if count > lim["parameters"]:
                out.append(
                    QualityFinding(
                        *where,
                        "MDM002",
                        "warning",
                        f"funzione {node.name} con troppi parametri",
                        f"parameters={count}>{lim['parameters']}",
                        self.name,
                    )
                )
            score = _complexity(node)
            if score > lim["complexity"]:
                out.append(
                    QualityFinding(
                        *where,
                        "MDM003",
                        "warning",
                        f"funzione {node.name} troppo complessa",
                        f"complexity={score}>{lim['complexity']}",
                        self.name,
                    )
                )
            depth = _nesting(node)
            if depth > lim["nesting"]:
                out.append(
                    QualityFinding(
                        *where,
                        "MDM004",
                        "warning",
                        f"funzione {node.name} troppo annidata",
                        f"nesting={depth}>{lim['nesting']}",
                        self.name,
                    )
                )


# ── plugin sul grafo ─────────────────────────────────────────────────────────────────


class GraphRulesPlugin:
    """Regole sul grafo di F015: ``load`` dà il grafo o solleva (assente/vecchio → unavailable)."""

    name = "graph"

    def __init__(
        self, load: Callable[[], Any], read: Callable[[str], str] | None = None
    ) -> None:
        self.load = load
        self.read = read
        self._refs: dict[str, set[str]] = {}

    def _referenced(self, file: str) -> set[str]:
        """Nomi usati per riferimento nel file (tabelle di dispatch, callback): il grafo vede solo
        chiamate e import, e senza questo ogni ``{"x": _run_x}`` sembrerebbe codice morto."""
        if file not in self._refs:
            names: set[str] = set()
            if self.read is not None:
                try:
                    tree = ast.parse(self.read(file), filename="<analizzato>")
                except (
                    SyntaxError,
                    ValueError,
                    RecursionError,
                    OSError,
                    UnicodeDecodeError,
                ):
                    tree = None
                for node in ast.walk(tree) if tree is not None else ():
                    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                        names.add(node.id)
                    elif isinstance(node, ast.Attribute):
                        names.add(node.attr)
            self._refs[file] = names
        return self._refs[file]

    def run(self, root: Path, files: Sequence[str]) -> PluginResult:
        try:
            graph = self.load()
        except FileNotFoundError:
            return PluginResult(self.name, "unavailable", "index_missing")
        except Exception as error:  # noqa: BLE001 - grafo vecchio o illeggibile: plugin isolato
            return PluginResult(self.name, "unavailable", type(error).__name__)
        result = PluginResult(self.name, "ok")
        wanted = set(files)
        for cycle in graph.module_cycles():
            first = graph.node(cycle[0])
            if first is None or first.file not in wanted:
                continue
            result.findings.append(
                QualityFinding(
                    first.file,
                    1,
                    0,
                    "MDM005",
                    "warning",
                    "ciclo fra moduli",
                    "cycle=" + " -> ".join(n.removeprefix("module:") for n in cycle),
                    self.name,
                )
            )
        used = {e.target for e in graph.edges() if e.kind in ("calls", "imports")}
        # riferimenti in qualunque file Python ammesso (anche i test via modulo.attributo)
        referenced = set().union(
            *(self._referenced(f) for f in files if f.endswith(".py"))
        )
        for node in graph.nodes():
            if node.kind.value != "symbol" or node.symbol_kind not in (
                "function",
                "async_function",
            ):
                continue
            short = node.label.rsplit(".", 1)[-1]
            if (
                not short.startswith("_")
                or short.startswith("__")
                or "<locals>" in node.label
            ):
                continue
            if (
                node.file not in wanted
                or not node.file.endswith(".py")
                or "tests" in PurePosixPath(node.file).parts
            ):
                continue
            if node.id not in used and short not in referenced:
                result.findings.append(
                    QualityFinding(
                        node.file,
                        node.start_line or 1,
                        0,
                        "MDM006",
                        "info",
                        f"funzione privata {short} senza chiamanti noti",
                        "callers=0 (usi dinamici non visti)",
                        self.name,
                    )
                )
        return result


# ── plugin Ruff ──────────────────────────────────────────────────────────────────────


def severity_for_ruff(code: str | None) -> str:
    if not code or code.startswith(("E9", "F")):
        return "error"
    if code.startswith(("E", "W", "B", "S", "PL")):
        return "warning"
    return "info"


class RuffPlugin:
    """Adapter Ruff: nessuna shell, nessuna correzione, nessuna cache scritta nella repo."""

    name = "ruff"
    ALLOWED = ("ruff",)

    def __init__(
        self,
        *,
        which: Callable[[str], str | None] | None = None,
        runner: Callable[..., Any] = subprocess.run,
        timeout: float = 120.0,
        max_output: int = 10 * 1024 * 1024,
        max_findings: int = 5000,
    ) -> None:
        self.which, self.runner = which, runner
        self.timeout, self.max_output, self.max_findings = (
            timeout,
            max_output,
            max_findings,
        )

    def run(self, root: Path, files: Sequence[str]) -> PluginResult:
        python = [f for f in files if f.endswith((".py", ".pyi"))]
        if not python:
            return PluginResult(self.name, "ok", "no_python_files")
        executable = (self.which or shutil.which)(self.ALLOWED[0])
        if executable is None:
            return PluginResult(self.name, "unavailable", "ruff_not_installed")
        resolved = Path(executable).resolve()
        if resolved.is_relative_to(root.resolve()):
            return PluginResult(
                self.name, "unavailable", "executable_inside_repository"
            )
        argv = [
            str(resolved),
            "check",
            "--output-format",
            "json",
            "--no-fix",
            "--no-cache",
            "--quiet",
            "--",
            *python,
        ]
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": os.environ.get("HOME", "/"),
            "LANG": "C.UTF-8",
        }
        try:
            done = self.runner(
                argv,
                cwd=str(root),
                capture_output=True,
                timeout=self.timeout,
                env=env,
                check=False,
                shell=False,
            )
        except subprocess.TimeoutExpired:
            return PluginResult(self.name, "failed", "timeout")
        except OSError as error:
            return PluginResult(self.name, "failed", type(error).__name__)
        if done.returncode not in (0, 1):
            return PluginResult(self.name, "failed", f"exit_{done.returncode}")
        raw = done.stdout or b""
        if len(raw) > self.max_output:
            return PluginResult(self.name, "failed", "output_too_large")
        try:
            items = json.loads(raw.decode("utf-8") or "[]")
            if not isinstance(items, list):
                raise TypeError
            result = PluginResult(self.name, "ok")
            base = root.resolve()
            for item in items:
                filename = Path(item["filename"])
                path = filename if filename.is_absolute() else base / filename
                try:
                    rel = path.resolve().relative_to(base).as_posix()
                except ValueError:
                    continue  # fuori radice: scartato
                code = item.get("code")
                location = item["location"]
                result.findings.append(
                    QualityFinding(
                        rel,
                        int(location["row"]),
                        int(location["column"]),
                        f"ruff:{code or 'syntax-error'}",
                        severity_for_ruff(code),
                        str(item.get("message", ""))[:300],
                        f"rule={code or 'syntax'}",
                        self.name,
                        bool(item.get("fix")),
                    )
                )
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            return PluginResult(self.name, "failed", "invalid_output")
        if len(result.findings) > self.max_findings:
            result.findings = sorted(result.findings)[: self.max_findings]
            result.truncated = True
        return result


# ── analizzatore ─────────────────────────────────────────────────────────────────────


@dataclass(slots=True)
class QualityReport:
    findings: list[QualityFinding]
    plugins: list[PluginResult]
    deduplicated: int = 0

    @property
    def complete(self) -> bool:
        return all(p.status == "ok" and not p.truncated for p in self.plugins)

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "complete": self.complete,
            "counts": {
                "total": len(self.findings),
                "by_severity": dict(
                    sorted(Counter(f.severity for f in self.findings).items())
                ),
                "by_tool": dict(sorted(Counter(f.tool for f in self.findings).items())),
                "deduplicated": self.deduplicated,
            },
            "tools": [
                {
                    "name": p.name,
                    "status": p.status,
                    "reason": p.reason,
                    "truncated": p.truncated,
                    "findings": len(p.findings),
                }
                for p in self.plugins
            ],
            "unavailable": sorted(p.name for p in self.plugins if p.status != "ok"),
            "findings": [f.to_json() for f in self.findings],
        }


def _canonical(rule_id: str) -> str:
    code = rule_id.removeprefix("ruff:")
    return _CANONICAL.get(code, rule_id)


class CodeQualityAnalyzer:
    def __init__(self, plugins: Iterable[AnalyzerPlugin]) -> None:
        self.plugins = list(plugins)

    def analyze(self, root: Path, files: Sequence[str]) -> QualityReport:
        files = sorted(set(files))
        results: list[PluginResult] = []
        for plugin in self.plugins:
            try:
                results.append(plugin.run(root, files))
            except Exception as error:  # noqa: BLE001 - un plugin rotto non falsifica gli altri
                results.append(
                    PluginResult(plugin.name, "failed", type(error).__name__)
                )
        seen: dict[tuple, QualityFinding] = {}
        duplicates = 0
        priority = {"ruff": 0, "ast": 1, "graph": 2}
        for finding in sorted(
            (f for r in results for f in r.findings),
            key=lambda f: (priority.get(f.tool, 9), f),
        ):
            key = (finding.file, finding.line, _canonical(finding.rule_id))
            if key in seen:
                duplicates += 1
                continue
            seen[key] = finding
        ordered = sorted(
            seen.values(),
            key=lambda f: (
                _SEVERITY_ORDER.get(f.severity, 9),
                f.file,
                f.line,
                f.column,
                f.rule_id,
            ),
        )
        return QualityReport(ordered, results, duplicates)
