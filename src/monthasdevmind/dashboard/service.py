"""F041 — servizio della dashboard: un'istantanea in sola lettura, sezione per sezione.

Ogni sezione dichiara il proprio stato (regola 2 del contratto):

- ``ok``          dati presenti e completi;
- ``partial``     dati presenti ma una parte manca (``diagnostics`` dice quale);
- ``empty``       la sorgente esiste e ha risposto: nessun elemento;
- ``unavailable`` la sorgente non esiste (mai indicizzato, storico mai scritto, …);
- ``error``       la sorgente esiste ma la lettura è fallita.

``empty`` e ``unavailable`` non si confondono mai: il primo è un risultato, il secondo
un'assenza. Una sezione che fallisce non ferma le altre.

Il servizio non scrive: non crea lo storico se manca, non rilancia l'indice, non tocca la
repository. I testi che arrivano dalla repository restano testo; il JSON è serializzato dal
server, che non produce mai HTML a partire da essi.
"""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import threading
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

__all__ = [
    "DEFAULT_LIMIT",
    "MAX_LIMIT",
    "PROPOSAL_SCHEMA",
    "RECOMMENDATION_SCHEMA",
    "SCHEMA",
    "DashboardRequestError",
    "DashboardService",
    "DashboardSnapshot",
    "DashboardSources",
    "Section",
    "SourceUnavailable",
    "local_sources",
]

SCHEMA = "dashboard-snapshot/0"
PROPOSAL_SCHEMA = "dashboard-proposal/0"
RECOMMENDATION_SCHEMA = "dashboard-recommendation/0"
_PROPOSAL_ID = re.compile(r"cp-[0-9a-f]{16}")
_STREAM_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
DEFAULT_LIMIT = 50
MAX_LIMIT = 100
_STATES = ("ok", "partial", "empty", "unavailable", "error")
_HINTS = {
    "index_missing": "monthasdevmind index",
    "index_stale": "monthasdevmind index",
    "index_incomplete": "monthasdevmind index",
    "graph_stale": "monthasdevmind index",
    "recommendation_history_missing": "monthasdevmind recommendations record",
}
_ERROR_LEVELS = frozenset({"ERROR", "CRITICAL", "WARNING"})
#: Errori attesi leggendo una sorgente locale: diventano ``error`` della sola sezione.
_READ_ERRORS = (OSError, ValueError, sqlite3.Error, LookupError, RuntimeError)


class SourceUnavailable(Exception):
    """La sorgente di una sezione non esiste: ``code`` finisce in ``diagnostics``."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class DashboardRequestError(ValueError):
    """Parametro di richiesta non valido (cursore, limite, filtro)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class Section:
    state: str
    data: Any
    diagnostics: tuple[str, ...] = ()
    page: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.state not in _STATES:
            raise ValueError("invalid_section_state")

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "state": self.state,
            "diagnostics": list(self.diagnostics),
        }
        if self.page is not None:
            out["page"] = dict(self.page)
        out["data"] = self.data
        return out


@dataclass(frozen=True, slots=True)
class DashboardSnapshot:
    """Istantanea immutabile. ``to_json`` è la forma del contratto."""

    generated_at: datetime
    repository: Mapping[str, Any]
    degraded: tuple[Mapping[str, str], ...]
    sections: Mapping[str, Section]
    refresh_seconds: int
    schema: str = SCHEMA

    def to_json(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "generated_at": _iso(self.generated_at),
            "refresh_seconds": self.refresh_seconds,
            "repository": dict(self.repository),
            "degraded": [dict(d) for d in self.degraded],
            "sections": {name: s.to_json() for name, s in self.sections.items()},
        }


@dataclass(frozen=True, slots=True)
class DashboardSources:
    """Le letture di cui il servizio ha bisogno, iniettabili nei test.

    Ogni funzione solleva ``SourceUnavailable`` se la sua sorgente non esiste.
    ``status`` → dict con ``indexed`` e, se indicizzato, ``files``, ``chunks``, ``vectors``,
    ``complete``; ``views`` → viste dello storico (``RecommendationView``); ``trend`` → dict
    di ``RecommendationRepository.trend``; ``quality`` → dict di ``QualityReport.to_json``;
    ``errors`` → righe già nella forma del contratto, in qualunque ordine;
    ``approvals`` → richieste di approvazione in attesa (``ApprovalRequest.to_json``), oppure
    ``None`` se lo sviluppo autonomo non è collegato; ``proposal`` → il documento di una
    proposta (``ChangeProposal.to_json``) dato il suo identificativo, ``None`` se non c'è.
    """

    status: Callable[[], Mapping[str, Any]]
    views: Callable[[], Sequence[Any]]
    trend: Callable[[], Mapping[str, Any]]
    quality: Callable[[], Mapping[str, Any]]
    errors: Callable[[], Sequence[Mapping[str, Any]]]
    head: Callable[[], str | None] = lambda: None
    approvals: Callable[[], Sequence[Mapping[str, Any]]] | None = None
    proposal: Callable[[str], Mapping[str, Any] | None] | None = None
    quality_key: Callable[[], Any] = lambda: None
    #: stato scritto dal monitor (``monitor-state.json``) oppure ``None`` se non ha mai girato
    monitor: Callable[[], Mapping[str, Any] | None] = lambda: None
    #: analisi concluse più recenti (``AnalysisRunRecord.to_json``), ``None`` = non collegato
    analyses: Callable[[], Sequence[Mapping[str, Any]]] | None = None


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _window(cursor: str | None, limit: int | str | None) -> tuple[int, int]:
    """(offset, limite) da cursore opaco e limite; rifiuta ciò che non è valido."""
    try:
        size = DEFAULT_LIMIT if limit in (None, "") else int(limit)
    except (TypeError, ValueError):
        raise DashboardRequestError("invalid_limit") from None
    if not 1 <= size <= MAX_LIMIT:
        raise DashboardRequestError("invalid_limit")
    if cursor in (None, ""):
        return 0, size
    if not (isinstance(cursor, str) and cursor.isascii() and cursor.isdigit()):
        raise DashboardRequestError("invalid_cursor")
    return int(cursor), size


def _paged(items: Sequence[Any], offset: int, size: int) -> tuple[list[Any], dict]:
    if offset > len(items):
        raise DashboardRequestError("invalid_cursor")
    shown = list(items[offset : offset + size])
    following = offset + len(shown)
    return shown, {
        "limit": size,
        "next_cursor": str(following) if following < len(items) else None,
        "total": len(items),
    }


class DashboardService:
    def __init__(
        self,
        root: Path,
        sources: DashboardSources,
        *,
        clock: Callable[[], datetime] = _utc_now,
        monotonic: Callable[[], float] | None = None,
        refresh_seconds: int = 5,
        quality_ttl_seconds: float = 60.0,
    ) -> None:
        import time

        self.root = Path(root)
        self._sources = sources
        self._clock = clock
        self._monotonic = monotonic or time.monotonic
        self.refresh_seconds = refresh_seconds
        self._quality_ttl = quality_ttl_seconds
        self._quality_cache: tuple[Any, float, Section] | None = None
        self._lock = threading.Lock()

    # ── sezioni ──

    def _guard(self, build: Callable[[], Section], *, paged: bool = False) -> Section:
        """Confine di una sezione: assenza → ``unavailable``, guasto → ``error``."""
        page = (
            {"limit": DEFAULT_LIMIT, "next_cursor": None, "total": 0} if paged else None
        )
        empty: Any = [] if paged else {}
        try:
            return build()
        except DashboardRequestError:
            raise  # richiesta sbagliata di chi chiama, non un guasto della sorgente
        except SourceUnavailable as missing:
            return Section("unavailable", empty, (missing.code,), page)
        except _READ_ERRORS as error:
            return Section(
                "error", empty, (f"read_failed:{type(error).__name__}",), page
            )

    def status(self) -> Section:
        def build() -> Section:
            raw = dict(self._sources.status())
            if not raw.get("indexed"):
                return Section("empty", {"indexed": False}, ("index_missing",))
            chunks, vectors = int(raw.get("chunks", 0)), int(raw.get("vectors", 0))
            data = {
                "indexed": True,
                "files": int(raw.get("files", 0)),
                "chunks": chunks,
                "vectors": vectors,
                "mode": "semantic" if chunks and vectors == chunks else "lexical",
            }
            notes = self._freshness(data)
            if not raw.get("complete", True):
                return Section("partial", data, ("index_incomplete", *notes))
            return Section("ok", data, tuple(notes))

        return self._guard(build)

    def _freshness(self, data: dict[str, Any]) -> list[str]:
        """Freschezza dell'indice secondo il monitor. Senza un controllo recente resta
        ``freshness_unchecked``: un monitor fermo non garantisce nulla."""
        try:
            state = self._sources.monitor()
        except _READ_ERRORS:
            state = None
        if not state:
            return ["freshness_unchecked"]
        try:
            checked = datetime.fromisoformat(str(state["checked_at"]))
            interval = float(state.get("interval_seconds", 30))
        except (KeyError, ValueError, TypeError):
            return ["freshness_unchecked"]
        last = state.get("last_index") or {}
        data["freshness"] = {
            "checked_at": _iso(checked),
            "stale": bool(state.get("stale")),
            "watcher": str(state.get("watcher", "")),
            "last_index_at": str(last.get("finished_at", "")),
            "last_index_status": str(last.get("status", "")),
        }
        age = (self._clock() - checked).total_seconds()
        if age > max(3 * interval, 90) or state.get("watcher") != "watching":
            return ["freshness_unchecked"]
        return ["index_stale"] if state.get("stale") else []

    def recent_analyses(self) -> Section:
        """Ultime analisi concluse dallo storico (F027). In corso non ne compaiono."""

        def build() -> Section:
            if self._sources.analyses is None:
                raise SourceUnavailable("analysis_history_missing")
            rows = [
                {
                    "run_id": str(raw["run_id"]),
                    "kind": str(raw["kind"]),
                    "trigger": str(raw["trigger"]),
                    "status": str(raw["status"]),
                    "finished_at": _iso(datetime.fromisoformat(raw["finished_at"])),
                    "duration_ms": int(raw["duration_ms"]),
                    "counts": {str(k): int(v) for k, v in raw["counts"].items()},
                    "reason": str(raw.get("reason", "")),
                    "correlation_id": str(raw.get("correlation_id") or ""),
                }
                for raw in self._sources.analyses()
            ]
            return Section("ok" if rows else "empty", rows)

        section = self._guard(build)
        if section.state in ("unavailable", "error"):
            return Section(section.state, [], section.diagnostics)
        return section

    def _ranked_views(
        self, status: str | None, category: str | None
    ) -> list[tuple[dict[str, Any], Any]]:
        """Righe della classifica, ciascuna con la vista dello storico da cui nasce."""
        from monthasdevmind.recommendations.scoring import RecommendationScorer

        views = [
            v
            for v in self._sources.views()
            if (status is None or str(v.status) == status)
            and (category is None or str(v.recommendation.category) == category)
        ]
        by_object = {id(v.recommendation): v for v in views}
        pairs = []
        for scored in RecommendationScorer().rank(v.recommendation for v in views):
            view = by_object[id(scored.recommendation)]
            rec = view.recommendation
            row = {
                "stream_id": view.stream_id,
                "status": str(view.status),
                "category": str(rec.category),
                "severity": str(rec.severity),
                "rule_id": rec.rule_id,
                "title": rec.title,
                "target": rec.target,
                "hypothesis": rec.hypothesis,
                "updated_at": _iso(view.updated_at),
                "regression": view.regression,
                "score": scored.score,
                "priority": scored.priority,
                "rank": scored.rank,
                "rank_reason": scored.rank_reason,
                "breakdown": scored.breakdown.to_json(),
            }
            pairs.append((row, view))
        pairs.sort(key=lambda pair: (pair[0]["rank"], pair[0]["stream_id"]))
        return pairs

    def _ranked(self, status: str | None, category: str | None) -> list[dict[str, Any]]:
        return [row for row, _ in self._ranked_views(status, category)]

    def recommendation(self, id: str = "") -> dict[str, Any] | None:
        """Una raccomandazione per intero: la riga della classifica (posizione sull'insieme
        senza filtri, come nell'istantanea) più il documento del motore con descrizione,
        soluzione proposta, passi di verifica e prove. ``None`` = non c'è, o lo storico non
        è mai stato scritto. Un guasto di lettura non diventa ``None``: risale a chi chiama."""
        if not _STREAM_ID.fullmatch(id):
            raise DashboardRequestError("invalid_id")
        try:
            pairs = self._ranked_views(None, None)
        except SourceUnavailable:
            return None
        for row, view in pairs:
            if row["stream_id"] == id:
                return {
                    "schema": RECOMMENDATION_SCHEMA,
                    **row,
                    "recommendation": view.recommendation.to_json(),
                }
        return None

    def recommendations(
        self,
        *,
        cursor: str | None = None,
        limit: int | str | None = None,
        status: str | None = None,
        category: str | None = None,
    ) -> Section:
        """Raccomandazioni dello storico in ordine di ``rank``. La classifica è calcolata
        sull'insieme filtrato; ``page.total`` conta quell'insieme, non la pagina."""
        from monthasdevmind.recommendations.generator import (
            Category,
            RecommendationStatus,
        )

        offset, size = _window(cursor, limit)
        if status is not None and status not in set(RecommendationStatus):
            raise DashboardRequestError("invalid_filter")
        if category is not None and category not in set(Category):
            raise DashboardRequestError("invalid_filter")

        def build() -> Section:
            shown, page = _paged(self._ranked(status, category), offset, size)
            return Section("ok" if page["total"] else "empty", shown, (), page)

        return self._guard(build, paged=True)

    def trend(self) -> Section:
        def build() -> Section:
            raw = self._sources.trend()
            data = {
                "total": raw["total"],
                "by_status": dict(raw["by_status"]),
                "by_category_status": list(raw["by_category_status"]),
                "created_per_day": dict(raw["created_per_day"]),
                "regressions": raw["regressions"],
            }
            return Section("ok" if data["total"] else "empty", data)

        return self._guard(build)

    def quality(self) -> Section:
        """Rapporto di qualità, riusato finché l'indice non cambia e per al più
        ``quality_ttl_seconds``: analizzare tutta la repository a ogni richiesta no."""
        with self._lock:
            key, now = self._sources.quality_key(), self._monotonic()
            cached = self._quality_cache
            if cached and cached[0] == key and now - cached[1] < self._quality_ttl:
                return cached[2]
            section = self._guard(self._quality)
            if section.state not in ("unavailable", "error"):
                self._quality_cache = (key, now, section)
            return section

    def _quality(self) -> Section:
        raw = self._sources.quality()
        tools = [
            {
                "name": t["name"],
                "status": t["status"],
                "reason": t.get("reason", ""),
                "truncated": bool(t.get("truncated")),
                "findings": t.get("findings", 0),
            }
            for t in raw["tools"]
        ]
        counts = raw["counts"]
        data = {
            "complete": bool(raw["complete"]),
            "counts": {
                "total": counts.get("total", 0),
                "by_severity": dict(counts["by_severity"]),
                "by_tool": dict(counts["by_tool"]),
            },
            "tools": tools,
        }
        notes = [
            f"tool_{t['status']}:{t['name']}" for t in tools if t["status"] != "ok"
        ]
        if any(t["truncated"] for t in tools):
            notes.append("findings_truncated")
        # nomi del contratto per i degradi che l'utente può risolvere rilanciando l'indice
        reasons = {t["reason"] for t in tools if t["status"] != "ok"}
        if "StaleGraphError" in reasons:
            notes.append("graph_stale")
        if "FileNotFoundError" in reasons:
            notes.append("index_missing")
        if not data["complete"]:
            return Section("partial", data, tuple(notes))
        return Section("ok", data, tuple(notes))

    def errors(
        self, *, cursor: str | None = None, limit: int | str | None = None
    ) -> Section:
        """Errori e rifiuti registrati su file, dal più recente."""
        offset, size = _window(cursor, limit)

        def build() -> Section:
            rows = sorted(
                (
                    {
                        "at": str(r.get("at") or ""),
                        "level": str(r.get("level") or ""),
                        "operation": str(r.get("operation") or ""),
                        "code": str(r.get("code") or ""),
                        "message": str(r.get("message") or ""),
                        "correlation_id": str(r.get("correlation_id") or ""),
                    }
                    for r in self._sources.errors()
                ),
                key=lambda r: (r["at"], r["operation"], r["code"]),
                reverse=True,
            )
            shown, page = _paged(rows, offset, size)
            return Section("ok" if rows else "empty", shown, (), page)

        return self._guard(build, paged=True)

    def pending_approvals(self) -> Section:
        """Richieste in attesa di una decisione umana. Solo da leggere: la decisione si
        prende dal comando ``autonomy decide``, mai da qui."""

        def build() -> Section:
            if self._sources.approvals is None:
                raise SourceUnavailable("autonomy_missing")
            rows = []
            for raw in self._sources.approvals():
                summary = raw.get("summary") or {}
                tests = list(summary.get("tests") or [])
                rows.append(
                    {
                        "request_id": str(raw["id"]),
                        "proposal_id": str(raw["proposal_id"]),
                        "action": str(raw["action"]),
                        "target": str(raw["target"]),
                        "requested_at": _iso(
                            datetime.fromisoformat(raw["requested_at"])
                        ),
                        "expires_at": _iso(datetime.fromisoformat(raw["expires_at"])),
                        "changed_files": [
                            str(f) for f in summary.get("diff_summary") or []
                        ],
                        "tests_passed": bool(tests)
                        and all(t.get("status") == "passed" for t in tests),
                        "blockers": [str(b) for b in summary.get("blockers") or []],
                        "unknown": [str(u) for u in summary.get("unknown") or []],
                        "risks": [str(r) for r in summary.get("risks") or []],
                        "decide_command": (
                            f"monthasdevmind autonomy decide --id {raw['proposal_id']}"
                        ),
                    }
                )
            rows.sort(key=lambda r: (r["requested_at"], r["request_id"]))
            return Section("ok" if rows else "empty", rows)

        section = self._guard(build)
        if section.state in ("unavailable", "error"):
            return Section(section.state, [], section.diagnostics)
        return section

    def proposal(self, id: str = "") -> dict[str, Any] | None:
        """Una proposta in attesa di decisione con il suo diff intero, senza tetto di righe
        (il tetto è quello del motore, ``MAX_DIFF_BYTES``). Solo le proposte che hanno una
        richiesta in attesa: decise o scadute non si leggono da qui. ``None`` = non c'è."""
        if not _PROPOSAL_ID.fullmatch(id):
            raise DashboardRequestError("invalid_id")
        pending = self.pending_approvals()
        if self._sources.proposal is None or not any(
            row["proposal_id"] == id for row in pending.data
        ):
            return None
        raw = self._sources.proposal(id)
        if raw is None:
            return None
        diff = raw.get("diff")
        return {
            "schema": PROPOSAL_SCHEMA,
            "proposal_id": id,
            "intent": str(raw.get("intent") or ""),
            "rationale": str(raw.get("rationale") or ""),
            "base_sha": str(raw.get("base_sha") or ""),
            "risk_level": str(raw.get("risk_level") or ""),
            "origin": str(raw.get("origin") or ""),
            "diff": diff if isinstance(diff, str) else None,
        }

    # ── istantanea ──

    def snapshot(self) -> DashboardSnapshot:
        """Istantanea intera, con la prima pagina delle sezioni paginate."""
        sections = {
            "status": self.status(),
            "recommendations": self.recommendations(),
            "trend": self.trend(),
            "quality": self.quality(),
            "recent_analyses": self.recent_analyses(),
            "pending_approvals": self.pending_approvals(),
            "errors": self.errors(),
        }
        degraded: list[dict[str, str]] = []
        seen: set[str] = set()
        for name, section in sections.items():
            for code in section.diagnostics:
                if code in _HINTS and code not in seen:
                    seen.add(code)
                    degraded.append(
                        {"code": code, "detail": name, "hint_command": _HINTS[code]}
                    )
        try:
            head = self._sources.head()
        except _READ_ERRORS:
            head = None
        return DashboardSnapshot(
            generated_at=self._clock(),
            repository={
                "name": self.root.name or "(radice)",
                "root": str(self.root),
                "head": head,
            },
            degraded=tuple(degraded),
            sections=sections,
            refresh_seconds=self.refresh_seconds,
        )


# ── sorgenti locali ──────────────────────────────────────────────────────────────────


def _git_head(root: Path) -> str | None:
    try:
        done = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() or None if done.returncode == 0 else None


def _jsonl(path: Path) -> list[dict[str, Any]]:
    """Righe JSON valide di un registro; quelle illeggibili si saltano (file in scrittura)."""
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def local_sources(
    root: Path,
    state_dir: Path,
    *,
    log_file: Path | None = None,
    project_id: str,
    ruff: bool = True,
) -> DashboardSources:
    """Sorgenti vere: indice, storico, qualità e registri nella directory di stato."""
    from monthasdevmind.knowledge import local_index

    database = local_index.knowledge_database(state_dir, root)
    paths_file = local_index._paths_file(database)
    history = state_dir / "recommendations.sqlite"
    audit = state_dir / "agents-audit.jsonl"
    autonomy = state_dir / "autonomy.sqlite"
    analyses_db = state_dir / "analyses.sqlite"

    def status() -> Mapping[str, Any]:
        if database.is_symlink() or paths_file.is_symlink():
            raise ValueError("index_invalid")
        if not database.is_file():
            return {"indexed": False}
        if not paths_file.is_file():
            raise SourceUnavailable("index_stale")
        registry = local_index._load_paths(database)
        paths = registry["paths"]
        return {
            "indexed": True,
            "files": len(paths),
            "chunks": sum(v[0] for v in paths.values()),
            "vectors": sum(v[1] for v in paths.values()),
            "complete": bool(registry.get("complete", True)),
        }

    def repository():
        from monthasdevmind.recommendations.history import (
            HistoryError,
            RecommendationRepository,
        )

        # lo storico non si crea da qui: se il file non c'è, la sezione è «non disponibile»
        if not history.is_file():
            raise SourceUnavailable("recommendation_history_missing")
        try:
            return RecommendationRepository(history, project_id=project_id)
        except HistoryError as error:
            raise RuntimeError(error.code) from error

    def quality() -> Mapping[str, Any]:
        from monthasdevmind import cli_intelligence

        if not database.is_file():
            raise SourceUnavailable("index_missing")
        report = cli_intelligence.quality_report(root, state_dir, ruff=ruff).to_json()
        report.pop("findings", None)
        return report

    def quality_key() -> Any:
        try:
            return paths_file.stat().st_mtime_ns
        except OSError:
            return None

    def errors() -> Sequence[Mapping[str, Any]]:
        sources = [p for p in (audit, log_file) if p is not None and p.is_file()]
        if not sources:
            raise SourceUnavailable("error_log_missing")
        rows: list[dict[str, Any]] = []
        if audit in sources:
            rows += [
                {
                    "at": r.get("timestamp"),
                    "level": "DENIED",
                    "operation": r.get("action"),
                    "code": r.get("reason"),
                    "message": r.get("subject"),
                    "correlation_id": r.get("correlation_id"),
                }
                for r in _jsonl(audit)
                if r.get("decision") in ("denied", "rejected")
            ]
        if log_file in sources:
            rows += [
                {
                    "at": r.get("timestamp"),
                    "level": r.get("level"),
                    "operation": r.get("component") or r.get("logger"),
                    "code": r.get("error") or r.get("status"),
                    "message": r.get("event"),
                    "correlation_id": r.get("correlation_id"),
                }
                for r in _jsonl(log_file)
                if r.get("level") in _ERROR_LEVELS
            ]
        return rows

    def approvals() -> Sequence[Mapping[str, Any]]:
        from monthasdevmind.autonomy.approval import ApprovalError, ApprovalService

        # il registro non si crea da qui: senza un giro di ``autonomy run`` non esiste
        if not autonomy.is_file():
            raise SourceUnavailable("autonomy_missing")
        try:
            service = ApprovalService(autonomy, project_id=project_id)
        except ApprovalError as error:
            raise RuntimeError(error.code) from error
        return [request.to_json() for request in service.pending()]

    def monitor() -> Mapping[str, Any] | None:
        from monthasdevmind.monitoring.service import read_state

        return read_state(state_dir)

    def analyses() -> Sequence[Mapping[str, Any]]:
        from monthasdevmind.monitoring.history import (
            AnalysisHistory,
            AnalysisHistoryError,
            HistoryQuery,
        )

        # lo storico non si crea da qui: senza un giro del monitor non esiste
        if not analyses_db.is_file():
            raise SourceUnavailable("analysis_history_missing")
        try:
            history = AnalysisHistory(
                analyses_db, project_id=project_id, state_dir=state_dir
            )
            records, _ = history.query(HistoryQuery(limit=20))
        except AnalysisHistoryError as error:
            raise RuntimeError(error.code) from error
        return [record.to_json() for record in records]

    def proposal(proposal_id: str) -> Mapping[str, Any] | None:
        # sola lettura vera: l'archivio si apre in ``mode=ro``, non si crea e non si migra
        if not autonomy.is_file():
            return None
        with closing(
            sqlite3.connect(f"{autonomy.resolve().as_uri()}?mode=ro", uri=True)
        ) as conn:
            try:
                row = conn.execute(
                    "SELECT payload FROM documents WHERE project = ? AND kind = 'proposal'"
                    " AND id = ? ORDER BY seq DESC LIMIT 1",
                    (project_id, proposal_id),
                ).fetchone()
            except sqlite3.OperationalError:  # archivio senza proposte: tabella assente
                return None
        document = json.loads(row[0]) if row else None
        return document if isinstance(document, dict) else None

    return DashboardSources(
        status=status,
        views=lambda: repository().views(),
        trend=lambda: repository().trend(),
        quality=quality,
        errors=errors,
        head=lambda: _git_head(root),
        approvals=approvals,
        proposal=proposal,
        quality_key=quality_key,
        monitor=monitor,
        analyses=analyses,
    )
