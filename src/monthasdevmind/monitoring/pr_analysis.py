"""F026 — analisi di una pull request, cioè del diff fra due commit.

Contratto:
- **istantanea immutabile**: l'analisi parte da ``PullRequestSnapshot``, identificata da
  ``base_sha`` e ``head_sha``. ``LocalGitScm`` la costruisce dalla repository locale con
  soli comandi di lettura; un provider remoto è facoltativo e va passato esplicitamente;
- **limiti**: il parser del diff si ferma a ``max_files`` file e ``max_bytes`` byte e lo
  dichiara (``diff_truncated_files``, ``diff_truncated_bytes``); i file binari sono marcati
  e non hanno righe;
- **righe**: ogni finding di qualità porta ``in_diff``: vero se cade su una riga aggiunta
  o modificata dalla PR, falso se è nel file ma fuori dal diff. Un finding senza riga dice
  perché (``line_reason``);
- **qualità e impatto** (F017, F016) leggono la copia di lavoro: valgono solo se la copia
  di lavoro *è* il commit ``head`` e i file toccati sono puliti. Altrimenti il report resta
  valido per il diff e dichiara ``quality_skipped:worktree_not_at_head`` e
  ``impact_skipped:worktree_not_at_head``: mai un'analisi del codice sbagliato presentata
  come quella della PR;
- **test e documentazione mancanti**: un sorgente toccato senza che la PR tocchi un test, e
  senza test collegati noti al grafo, finisce in ``missing_tests``; se la PR tocca codice
  e nessun documento, ``missing_docs`` lo dice. Sono segnalazioni, non errori;
- **nessun effetto remoto**: nessun commento, nessuna approvazione, nessun merge.
  ``ScmProvider`` ha solo ``snapshot``: non esiste un metodo che scrive;
- **provider non disponibile**: si usa l'istantanea già fornita, oppure il report ha stato
  ``unavailable`` con la ragione. **Diff malformato**: stato ``failed``, nessun risultato
  parziale;
- **cache**: per coppia ``base``/``head`` e versione del formato; un report incompleto non
  viene messo in cache.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from monthasdevmind.observability import redact

__all__ = [
    "DiffFile",
    "DiffParseError",
    "LocalGitScm",
    "PullRequestAnalyzer",
    "PullRequestReport",
    "PullRequestSnapshot",
    "ScmProvider",
    "ScmUnavailableError",
    "parse_unified_diff",
]

REPORT_VERSION = 1
_SHA = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")
_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_TEST = re.compile(
    r"(^|/)(tests?|__tests__)/|(^|/)test_[^/]+\.py$|_test\.py$|\.(test|spec)\.[jt]sx?$"
)
_DOC = re.compile(r"(^|/)docs?/|\.(md|rst|txt)$", re.IGNORECASE)
_CODE = re.compile(r"\.(py|js|jsx|ts|tsx)$")


class DiffParseError(Exception):
    """Il testo non è un diff unificato interpretabile."""


class ScmUnavailableError(Exception):
    """Il provider non può dare l'istantanea (assente, limite di richieste, errore)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class DiffFile:
    path: str
    status: str  # added | modified | deleted | renamed
    old_path: str = ""
    binary: bool = False
    added_lines: tuple[int, ...] = ()
    additions: int = 0
    deletions: int = 0

    def to_json(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "status": self.status,
            "old_path": self.old_path,
            "binary": self.binary,
            "additions": self.additions,
            "deletions": self.deletions,
        }


@dataclass(frozen=True, slots=True)
class PullRequestSnapshot:
    base_sha: str
    head_sha: str
    files: tuple[DiffFile, ...]
    title: str = ""
    description: str = ""
    truncated: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not _SHA.match(self.base_sha) or not _SHA.match(self.head_sha):
            raise ValueError("snapshot_requires_full_sha")


class ScmProvider(Protocol):
    """Sorgente di istantanee. Sola lettura per costruzione: non ha metodi che scrivono."""

    def snapshot(self, base: str, head: str) -> PullRequestSnapshot: ...


def _unquote(name: str) -> str:
    if len(name) >= 2 and name[0] == '"' and name[-1] == '"':
        return name[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
    return name


def parse_unified_diff(
    text: str, *, max_files: int = 300, max_bytes: int = 2_000_000
) -> tuple[tuple[DiffFile, ...], tuple[str, ...]]:
    """Diff di ``git diff`` → file con le righe aggiunte, più le ragioni di troncamento."""
    truncated: list[str] = []
    encoded = text.encode("utf-8", errors="surrogateescape")
    if len(encoded) > max_bytes:
        truncated.append("diff_truncated_bytes")
        text = encoded[:max_bytes].decode("utf-8", errors="ignore")
        text = text[: text.rfind("\n") + 1]
    files: list[DiffFile] = []
    current: dict[str, Any] | None = None
    new_line = 0
    remaining_old = remaining_new = 0

    def close() -> None:
        if current is not None:
            files.append(
                DiffFile(
                    path=current["path"],
                    status=current["status"],
                    old_path=current["old_path"],
                    binary=current["binary"],
                    added_lines=tuple(current["added"]),
                    additions=len(current["added"]),
                    deletions=current["deletions"],
                )
            )

    for line in text.splitlines():
        if line.startswith("diff --git "):
            close()
            if len(files) >= max_files:
                truncated.append("diff_truncated_files")
                current = None
                break
            match = re.match(r'^diff --git ("?a/.+?"?) ("?b/.+"?)$', line)
            if match is None:
                raise DiffParseError("header")
            new = _unquote(match.group(2))
            current = {
                "path": new[2:],
                "status": "modified",
                "old_path": "",
                "binary": False,
                "added": [],
                "deletions": 0,
            }
            remaining_old = remaining_new = 0
            continue
        if current is None:
            if line.strip():
                raise DiffParseError("content_before_header")
            continue
        if remaining_old > 0 or remaining_new > 0:
            if line.startswith("+"):
                current["added"].append(new_line)
                new_line += 1
                remaining_new -= 1
            elif line.startswith("-"):
                current["deletions"] += 1
                remaining_old -= 1
            elif line.startswith(" ") or line == "":
                new_line += 1
                remaining_old -= 1
                remaining_new -= 1
            elif line.startswith("\\"):
                continue
            else:
                raise DiffParseError("hunk_body")
            continue
        if line.startswith("new file mode"):
            current["status"] = "added"
        elif line.startswith("deleted file mode"):
            current["status"] = "deleted"
        elif line.startswith("rename from "):
            current["status"] = "renamed"
            current["old_path"] = _unquote(line[len("rename from ") :])
        elif line.startswith("Binary files ") or line == "GIT binary patch":
            current["binary"] = True
        elif line.startswith("@@"):
            hunk = _HUNK.match(line)
            if hunk is None:
                raise DiffParseError("hunk_header")
            remaining_old = int(hunk.group(2) or "1")
            new_line = int(hunk.group(3))
            remaining_new = int(hunk.group(4) or "1")
        elif line.startswith("\\"):
            continue
    else:
        close()
        current = None
    if current is not None:
        close()
    if (
        remaining_old > 0 or remaining_new > 0
    ) and "diff_truncated_bytes" not in truncated:
        raise DiffParseError("hunk_incomplete")
    return tuple(files), tuple(truncated)


class LocalGitScm:
    """Istantanea dalla repository locale: ``rev-parse`` e ``diff``, nient'altro."""

    def __init__(
        self,
        root: Path,
        *,
        timeout: float = 30.0,
        max_files: int = 300,
        max_bytes: int = 2_000_000,
    ) -> None:
        self._root = root
        self._timeout = timeout
        self._max_files = max_files
        self._max_bytes = max_bytes

    def _git(self, *arguments: str) -> str:
        environment = {
            **os.environ,
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_TERMINAL_PROMPT": "0",
            "LC_ALL": "C",
        }
        try:
            done = subprocess.run(
                ["git", *arguments],
                cwd=self._root,
                env=environment,
                capture_output=True,
                timeout=self._timeout,
                stdin=subprocess.DEVNULL,
                check=False,
            )
        except FileNotFoundError as error:
            raise ScmUnavailableError("git_missing") from error
        except subprocess.TimeoutExpired as error:
            raise ScmUnavailableError("git_timeout") from error
        if done.returncode != 0:
            raise ScmUnavailableError("git_failed")
        return done.stdout.decode("utf-8", errors="surrogateescape")

    def resolve(self, ref: str) -> str:
        if not ref or ref.startswith("-"):
            raise ScmUnavailableError("invalid_ref")
        try:
            return self._git(
                "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"
            ).strip()
        except ScmUnavailableError as error:
            if error.code == "git_failed":
                raise ScmUnavailableError("ref_not_found") from error
            raise

    def snapshot(self, base: str, head: str) -> PullRequestSnapshot:
        base_sha, head_sha = self.resolve(base), self.resolve(head)
        text = self._git(
            "diff",
            "--no-color",
            "--no-ext-diff",
            "--no-textconv",
            "-M",
            base_sha,
            head_sha,
        )
        files, truncated = parse_unified_diff(
            text, max_files=self._max_files, max_bytes=self._max_bytes
        )
        return PullRequestSnapshot(base_sha, head_sha, files, truncated=truncated)

    def worktree_at(self, sha: str, paths: Sequence[str]) -> bool:
        """Vero se la copia di lavoro è il commit ``sha`` e ``paths`` sono puliti."""
        try:
            if self._git("rev-parse", "--verify", "HEAD").strip() != sha:
                return False
            if not paths:
                return True
            return not self._git("status", "--porcelain=v1", "-z", "--", *paths)
        except ScmUnavailableError:
            return False


@dataclass(frozen=True, slots=True)
class PullRequestReport:
    status: str  # ok | partial | failed | unavailable
    base_sha: str
    head_sha: str
    summary: Mapping[str, Any] = field(default_factory=dict)
    files: tuple[Mapping[str, Any], ...] = ()
    impacted_components: tuple[Mapping[str, Any], ...] = ()
    findings: tuple[Mapping[str, Any], ...] = ()
    missing_tests: tuple[str, ...] = ()
    missing_docs: bool = False
    evidence: Mapping[str, Any] = field(default_factory=dict)
    incomplete_reasons: tuple[str, ...] = ()
    cached: bool = False

    def to_json(self) -> dict[str, Any]:
        return {
            "report_version": REPORT_VERSION,
            "status": self.status,
            "base_sha": self.base_sha,
            "head_sha": self.head_sha,
            "summary": dict(self.summary),
            "files": [dict(f) for f in self.files],
            "impacted_components": [dict(c) for c in self.impacted_components],
            "findings": [dict(f) for f in self.findings],
            "missing_tests": list(self.missing_tests),
            "missing_docs": self.missing_docs,
            "evidence": dict(self.evidence),
            "incomplete_reasons": list(self.incomplete_reasons),
            "cached": self.cached,
        }


#: Qualità sui file dati: finding (dict di ``QualityFinding.to_json``) e ragioni d'incompletezza.
QualityFn = Callable[[Sequence[str]], tuple[Sequence[Mapping[str, Any]], Sequence[str]]]
#: Impatto di un file: componenti toccati, test collegati, ragioni d'incompletezza.
ImpactFn = Callable[
    [str], tuple[Sequence[Mapping[str, Any]], Sequence[str], Sequence[str]]
]


class PullRequestAnalyzer:
    """Mette insieme diff, qualità e impatto in un report locale."""

    def __init__(
        self,
        *,
        quality: QualityFn | None = None,
        impact: ImpactFn | None = None,
        worktree_at: Callable[[str, Sequence[str]], bool] | None = None,
        cache_dir: Path | None = None,
    ) -> None:
        self._quality = quality
        self._impact = impact
        self._worktree_at = worktree_at or (lambda _sha, _paths: True)
        self._cache_dir = cache_dir

    def _cache_path(self, base: str, head: str) -> Path | None:
        if self._cache_dir is None:
            return None
        return self._cache_dir / f"v{REPORT_VERSION}-{base[:16]}-{head[:16]}.json"

    def _cached(self, base: str, head: str) -> PullRequestReport | None:
        path = self._cache_path(base, head)
        if path is None or not path.is_file() or path.is_symlink():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if raw.get("base_sha") != base or raw.get("head_sha") != head:
            return None
        return PullRequestReport(
            status=raw["status"],
            base_sha=base,
            head_sha=head,
            summary=raw["summary"],
            files=tuple(raw["files"]),
            impacted_components=tuple(raw["impacted_components"]),
            findings=tuple(raw["findings"]),
            missing_tests=tuple(raw["missing_tests"]),
            missing_docs=raw["missing_docs"],
            evidence=raw["evidence"],
            incomplete_reasons=tuple(raw["incomplete_reasons"]),
            cached=True,
        )

    def analyze_refs(
        self,
        provider: ScmProvider,
        base: str,
        head: str,
        *,
        fallback: PullRequestSnapshot | None = None,
    ) -> PullRequestReport:
        """Chiede l'istantanea al provider; se non risponde usa ``fallback`` o lo dichiara."""
        try:
            snapshot = provider.snapshot(base, head)
        except ScmUnavailableError as error:
            if fallback is not None:
                report = self.analyze(fallback)
                return PullRequestReport(
                    **{
                        **{f: getattr(report, f) for f in report.__dataclass_fields__},
                        "status": "partial" if report.status == "ok" else report.status,
                        "incomplete_reasons": (
                            *report.incomplete_reasons,
                            f"provider_unavailable:{error.code}",
                        ),
                    }
                )
            return PullRequestReport(
                "unavailable", base, head, incomplete_reasons=(error.code,)
            )
        except DiffParseError as error:
            return PullRequestReport(
                "failed", base, head, incomplete_reasons=(f"diff_malformed:{error}",)
            )
        return self.analyze(snapshot)

    def analyze(self, snapshot: PullRequestSnapshot) -> PullRequestReport:
        cached = self._cached(snapshot.base_sha, snapshot.head_sha)
        if cached is not None:
            return cached
        reasons: list[str] = list(snapshot.truncated)
        files = snapshot.files
        live = [f for f in files if f.status != "deleted" and not f.binary]
        code = [
            f.path for f in live if _CODE.search(f.path) and not _TEST.search(f.path)
        ]
        touched_tests = [f.path for f in files if _TEST.search(f.path)]
        touched_docs = [f.path for f in files if _DOC.search(f.path)]
        added = {f.path: frozenset(f.added_lines) for f in live}
        at_head = self._worktree_at(snapshot.head_sha, [f.path for f in live])

        findings: list[dict[str, Any]] = []
        if self._quality is None:
            reasons.append("quality_skipped:not_configured")
        elif not at_head:
            reasons.append("quality_skipped:worktree_not_at_head")
        elif live:
            raw, notes = self._quality([f.path for f in live])
            reasons.extend(f"quality:{note}" for note in notes)
            for item in raw:
                path = str(item.get("file", ""))
                if path not in added:
                    continue
                line = item.get("line")
                finding = {
                    "file": path,
                    "line": line if isinstance(line, int) and line > 0 else None,
                    "rule_id": str(item.get("rule_id", "")),
                    "severity": str(item.get("severity", "")),
                    "message": redact(str(item.get("message", "")))[:300],
                    "tool": str(item.get("tool", "")),
                    "in_diff": isinstance(line, int) and line in added[path],
                }
                if finding["line"] is None:
                    finding["line_reason"] = "finding_without_line"
                findings.append(finding)
        findings.sort(
            key=lambda f: (not f["in_diff"], f["file"], f["line"] or 0, f["rule_id"])
        )

        components: dict[str, dict[str, Any]] = {}
        related: dict[str, list[str]] = {}
        if self._impact is None:
            reasons.append("impact_skipped:not_configured")
        elif not at_head:
            reasons.append("impact_skipped:worktree_not_at_head")
        else:
            for path in code:
                items, tests, notes = self._impact(path)
                reasons.extend(f"impact:{note}" for note in notes)
                related[path] = sorted(tests)
                for item in items:
                    key = str(item.get("file") or item.get("label") or "")
                    if key and key not in added:
                        entry = components.setdefault(
                            key,
                            {"component": key, "confidence": "potential", "via": []},
                        )
                        if item.get("confidence") == "confirmed":
                            entry["confidence"] = "confirmed"
                        if path not in entry["via"]:
                            entry["via"].append(path)

        missing_tests = tuple(
            path for path in code if not touched_tests and not related.get(path)
        )
        reasons = sorted(set(reasons))
        report = PullRequestReport(
            status="partial" if reasons else "ok",
            base_sha=snapshot.base_sha,
            head_sha=snapshot.head_sha,
            summary={
                "files": len(files),
                "additions": sum(f.additions for f in files),
                "deletions": sum(f.deletions for f in files),
                "binary_files": sum(1 for f in files if f.binary),
                "findings": len(findings),
                "findings_in_diff": sum(1 for f in findings if f["in_diff"]),
                "impacted_components": len(components),
            },
            files=tuple(f.to_json() for f in files),
            impacted_components=tuple(components[k] for k in sorted(components)),
            findings=tuple(findings),
            missing_tests=missing_tests,
            missing_docs=bool(code) and not touched_docs,
            evidence={
                "tests_in_diff": sorted(touched_tests),
                "docs_in_diff": sorted(touched_docs),
                "related_tests": {k: v for k, v in sorted(related.items()) if v},
            },
            incomplete_reasons=tuple(reasons),
        )
        path = self._cache_path(snapshot.base_sha, snapshot.head_sha)
        if path is not None and report.status == "ok":
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(report.to_json(), ensure_ascii=False, sort_keys=True),
                encoding="utf-8",
            )
            os.replace(temporary, path)
        return report
