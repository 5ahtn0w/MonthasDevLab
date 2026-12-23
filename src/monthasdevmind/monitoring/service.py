"""Monitor continuo: mette insieme watcher (F024), scheduler (F025) e storico (F027).

Un solo ciclo, senza hook e senza demone nascosto: gira finché il comando ``monitor run``
resta aperto. A ogni giro guarda git, e quando una raffica di modifiche è finita fa
partire l'indice incrementale; in più, una rilettura completa a intervalli lunghi e, se
configurate, la qualità e le raccomandazioni a un'ora fissa. Ogni job gira dentro un
identificativo di correlazione che finisce sia nel record dell'analisi (F027) sia negli
eventi che il job scrive nello storico delle raccomandazioni (F030).

Scrive ``monitor-state.json`` nella directory di stato: è ciò che la dashboard legge per
dire quanto è fresco l'indice. Il file dice quando il monitor ha guardato l'ultima volta
(``checked_at``): un monitor fermo si riconosce dall'età di quella data, non da un flag.

``stale`` è vero quando esistono modifiche viste e non ancora indicizzate con esito
``ok``, comprese quelle di una raffica non ancora finita; torna falso solo dopo un giro d'indice riuscito *partito dopo* l'ultima modifica.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from monthasdevmind.monitoring.git_watcher import GitChangeWatcher
from monthasdevmind.monitoring.history import (
    AnalysisHistory,
    AnalysisHistoryError,
    AnalysisRunRecord,
)
from monthasdevmind.monitoring.scheduler import (
    AnalysisScheduler,
    JobFunction,
    JobOutcome,
    JobRun,
    ScheduledJob,
)
from monthasdevmind.observability import CorrelationContext
from monthasdevmind.private_fs import open_private

__all__ = ["STATE_FILE", "MonitorService", "MonitorSettings", "read_state"]

STATE_FILE = "monitor-state.json"
STATE_SCHEMA = "monitor-state/1"


@dataclass(frozen=True, slots=True)
class MonitorSettings:
    watch_interval: float = 30.0
    reindex_minutes: int = 1440
    quality_daily_at: str = ""
    recommendations_daily_at: str = ""
    timezone: str = "UTC"
    retention_days: int = 90
    index_timeout: float = 3600.0


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_state(state_dir: Path) -> dict[str, Any] | None:
    """Stato scritto dal monitor, oppure ``None`` se non c'è o non è leggibile."""
    path = state_dir / STATE_FILE
    if path.is_symlink() or not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict) or raw.get("schema") != STATE_SCHEMA:
        return None
    return raw


class MonitorService:
    def __init__(
        self,
        state_dir: Path,
        *,
        watcher: GitChangeWatcher,
        history: AnalysisHistory,
        jobs: Mapping[str, JobFunction],
        settings: MonitorSettings | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if "index" not in jobs:
            raise ValueError("index_job_required")
        self._state_dir = state_dir
        self._watcher = watcher
        self._history = history
        self._settings = settings or MonitorSettings()
        self._clock = clock
        self._guard = threading.Lock()
        self._change_seq = 0
        self._unsettled = 0
        self._indexed_seq = -1
        self._triggers: dict[str, str] = {}
        self._started_seq: dict[str, int] = {}
        self._last_index: dict[str, Any] | None = None
        self._last_batch: dict[str, Any] | None = None
        self._history_error = ""
        planned = [
            ScheduledJob(
                "index",
                "index",
                interval_seconds=self._settings.reindex_minutes * 60,
                timeout_seconds=self._settings.index_timeout,
                overlap="queue_one",
            )
        ]
        registry: dict[str, JobFunction] = {"index": self._wrap("index", jobs["index"])}
        for kind, daily_at in (
            ("quality", self._settings.quality_daily_at),
            ("recommendations", self._settings.recommendations_daily_at),
        ):
            if daily_at and kind in jobs:
                planned.append(
                    ScheduledJob(
                        kind,
                        kind,
                        daily_at=daily_at,
                        timezone=self._settings.timezone,
                        overlap="skip",
                    )
                )
                registry[kind] = self._wrap(kind, jobs[kind])
        self._scheduler = AnalysisScheduler(
            planned,
            registry,
            on_run=self._record,
            clock=clock,
            lock_dir=state_dir / "monitor-locks",
        )

    # ── job ──

    def _wrap(self, job_id: str, function: JobFunction) -> JobFunction:
        def run(cancel: threading.Event) -> JobOutcome:
            with self._guard:
                self._started_seq[job_id] = self._change_seq
            with CorrelationContext.start() as correlation:
                outcome = function(cancel)
            return JobOutcome(
                outcome.status,
                outcome.counts,
                outcome.result_ref,
                outcome.snapshot,
                outcome.reason,
                correlation,
            )

        return run

    def _record(self, run: JobRun) -> None:
        with self._guard:
            trigger = self._triggers.pop(run.job_id, "schedule")
            if run.kind == "index" and run.status != "skipped":
                if run.status == "ok":
                    self._indexed_seq = self._started_seq.get(run.job_id, -1)
                self._last_index = {
                    "finished_at": _iso(run.finished_at),
                    "status": run.status,
                    "trigger": trigger,
                }
        record = AnalysisRunRecord(
            run_id=f"{run.job_id}-{uuid.uuid4().hex[:12]}",
            kind=run.kind,
            trigger=trigger,
            status=run.status,
            started_at=run.started_at,
            finished_at=max(run.finished_at, run.started_at),
            duration_ms=run.duration_ms,
            snapshot=run.snapshot,
            counts=dict(run.counts),
            artifact_refs=(run.result_ref,) if run.result_ref else (),
            reason=run.reason,
            correlation_id=run.correlation_id,
        )
        try:
            self._history.append(record)
            self._history_error = ""
        except AnalysisHistoryError as error:
            # lo storico che non scrive non ferma il monitor, ma si vede nello stato
            self._history_error = error.code

    # ── stato ──

    def state(self) -> dict[str, Any]:
        with self._guard:
            pending = self._change_seq != self._indexed_seq or self._unsettled > 0
            return {
                "schema": STATE_SCHEMA,
                "pid": os.getpid(),
                "checked_at": _iso(self._clock()),
                "interval_seconds": self._settings.watch_interval,
                "watcher": self._watcher.state,
                "diagnostic": self._watcher.diagnostic,
                "stale": pending,
                "running": self._scheduler.running(),
                "last_index": self._last_index,
                "last_batch": self._last_batch,
                "history_error": self._history_error,
            }

    def _write_state(self) -> None:
        path = self._state_dir / STATE_FILE
        temporary = path.with_suffix(".tmp")
        handle = open_private(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(self.state(), stream, ensure_ascii=False, sort_keys=True)
        os.replace(temporary, path)

    # ── ciclo ──

    def start(self) -> None:
        """Base del watcher, pulizia dello storico oltre la ritenzione, primo indice."""
        self._watcher.start()
        try:
            self._history.purge(
                before=self._clock() - timedelta(days=self._settings.retention_days),
                keep_last=100,
            )
        except AnalysisHistoryError as error:
            self._history_error = error.code
        self._scheduler.start()
        # lo stato sporco trovato alla partenza non genera eventi: si indicizza subito
        with self._guard:
            self._triggers["index"] = "startup"
        self._scheduler.trigger("index")

    def step(self) -> None:
        """Un giro: guarda git, fa partire ciò che è a scadenza, scrive lo stato."""
        seen = self._watcher.poll()
        batch = self._watcher.drain()
        with self._guard:
            # modifiche viste ma ancora dentro la raffica: l'indice è già indietro
            self._unsettled = 0 if batch is not None else seen
        if batch is not None:
            with self._guard:
                self._change_seq += 1
                self._triggers["index"] = "change"
                self._last_batch = {
                    "batch_id": batch.batch_id,
                    "at": _iso(batch.at),
                    "events": len(batch.events),
                    "fallback": batch.fallback,
                }
            self._scheduler.trigger("index")
        self._scheduler.tick()
        self._write_state()

    def stop(self) -> None:
        self._scheduler.stop()
        self._watcher.stop()
        self._write_state()

    def run(self, stop: threading.Event) -> None:
        self.start()
        try:
            while not stop.is_set():
                self.step()
                stop.wait(self._settings.watch_interval)
        finally:
            self.stop()

    def wait_idle(self, timeout: float = 60.0) -> bool:
        """Aspetta che nessun job sia in corso (per ``monitor once`` e per i test)."""
        deadline = threading.Event()
        waited = 0.0
        while self._scheduler.running():
            if waited >= timeout:
                return False
            deadline.wait(0.05)
            waited += 0.05
        return True
