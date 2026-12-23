"""F025 — analisi pianificate: scheduler in-process con orologio iniettabile.

Contratto:
- **job solo da un elenco ammesso**: un job ha un ``kind`` che deve stare fra quelli
  registrati da chi costruisce lo scheduler. La configurazione sceglie *quali* job e
  *quando*, mai un comando;
- **pianificazione**: ``interval_seconds`` oppure ``daily_at`` («HH:MM») in una
  ``timezone`` esplicita. Gli istanti si memorizzano in UTC. Ora legale, casi documentati:
  un orario che in quel giorno non esiste (02:30 la notte del passaggio all'ora legale)
  scatta un'ora dopo sull'orologio locale (alle 03:30), non viene saltato; un
  orario che esiste due volte (02:30 al ritorno all'ora solare) scatta una volta sola,
  alla prima occorrenza;
- **nessun recupero** dopo un fermo (predefinito): alla partenza il prossimo giro è il
  primo istante futuro, i giri saltati non si rifanno. Con ``catch_up=True`` se ne rifà
  uno solo;
- **sovrapposizione** (``overlap``): ``skip`` registra il giro come ``skipped``;
  ``queue_one`` ne mette in coda al massimo uno, eseguito appena il precedente finisce;
  ``cancel_previous`` chiede al precedente di fermarsi e parte quando si è fermato;
- **blocco per job**: oltre allo stato in memoria, un blocco su file SQLite impedisce a due
  processi di eseguire lo stesso job; si libera da solo se il processo muore;
- **isolamento**: l'eccezione di un job diventa un giro ``failed`` e lo scheduler continua;
  oltre ``timeout_seconds`` il job riceve la richiesta di fermarsi e il giro è
  ``timed_out``;
- **ogni giro ha un record**: ``on_run`` riceve un ``JobRun`` per ogni giro concluso,
  saltati compresi (è il punto in cui si scrive F027);
- ``start`` e ``stop`` sono idempotenti; ``stop`` chiede ai job di fermarsi e li aspetta.

Lo scheduler non ha un thread suo: ``tick()`` va chiamato a intervalli (``run()`` lo fa).
I job girano in thread propri e ricevono un ``threading.Event`` di cancellazione.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from monthasdevmind.private_fs import private_dir

__all__ = [
    "AnalysisScheduler",
    "JobOutcome",
    "JobRun",
    "ProcessLock",
    "ScheduledJob",
    "SchedulerConfigError",
    "next_daily",
]

OVERLAP_POLICIES = ("skip", "queue_one", "cancel_previous")
JobFunction = Callable[[threading.Event], "JobOutcome"]


class SchedulerConfigError(Exception):
    """Pianificazione rifiutata alla costruzione, con un ``code`` stabile."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class JobOutcome:
    """Ciò che un job restituisce: stato finale, conteggi e riferimento al risultato."""

    status: str = "ok"
    counts: Mapping[str, int] = field(default_factory=dict)
    result_ref: str = ""
    snapshot: str = ""
    reason: str = ""
    correlation_id: str = ""


@dataclass(frozen=True, slots=True)
class ScheduledJob:
    job_id: str
    kind: str
    interval_seconds: float | None = None
    daily_at: str | None = None
    timezone: str = "UTC"
    timeout_seconds: float = 900.0
    overlap: str = "skip"


@dataclass(frozen=True, slots=True)
class JobRun:
    job_id: str
    kind: str
    planned_at: datetime
    started_at: datetime
    finished_at: datetime
    duration_ms: int
    status: str
    counts: Mapping[str, int] = field(default_factory=dict)
    result_ref: str = ""
    snapshot: str = ""
    reason: str = ""
    correlation_id: str = ""

    def to_json(self) -> dict[str, Any]:
        def iso(moment: datetime) -> str:
            return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

        return {
            "job_id": self.job_id,
            "kind": self.kind,
            "planned_at": iso(self.planned_at),
            "started_at": iso(self.started_at),
            "finished_at": iso(self.finished_at),
            "duration_ms": self.duration_ms,
            "status": self.status,
            "counts": dict(self.counts),
            "result_ref": self.result_ref,
            "snapshot": self.snapshot,
            "reason": self.reason,
            "correlation_id": self.correlation_id,
        }


def _parse_daily(value: str) -> tuple[int, int]:
    hour, separator, minute = value.partition(":")
    if separator != ":" or not (hour.isdigit() and minute.isdigit()):
        raise SchedulerConfigError("invalid_daily_at")
    if not (len(hour) == 2 and len(minute) == 2):
        raise SchedulerConfigError("invalid_daily_at")
    if not (0 <= int(hour) <= 23 and 0 <= int(minute) <= 59):
        raise SchedulerConfigError("invalid_daily_at")
    return int(hour), int(minute)


def next_daily(after: datetime, daily_at: str, timezone: str) -> datetime:
    """Primo istante UTC dopo ``after`` in cui l'orologio di ``timezone`` segna
    ``daily_at``. Casi dell'ora legale: vedi la docstring del modulo."""
    hour, minute = _parse_daily(daily_at)
    try:
        # «UTC» non passa dall'archivio dei fusi: su Windows senza ``tzdata`` non esiste
        zone = UTC if timezone == "UTC" else ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise SchedulerConfigError("invalid_timezone") from error
    local_day = after.astimezone(zone).date()
    for offset in range(3):
        day = local_day + timedelta(days=offset)
        # fold=0: di due occorrenze si prende la prima; un orario inesistente viene
        # portato avanti dal giro per UTC (stesso scarto prima della transizione)
        local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone)
        moment = local.astimezone(UTC)
        if moment > after:
            return moment
    raise SchedulerConfigError("invalid_daily_at")  # pragma: no cover - irraggiungibile


class ProcessLock:
    """Blocco fra processi su un file SQLite: lo tiene una transazione esclusiva, quindi
    sparisce da solo se il processo muore."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._connection: sqlite3.Connection | None = None

    def acquire(self) -> bool:
        if self._connection is not None:
            return False
        private_dir(self._path.parent)
        connection = sqlite3.connect(
            self._path, timeout=0, isolation_level=None, check_same_thread=False
        )
        try:
            connection.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError:
            connection.close()
            return False
        self._connection = connection
        return True

    def release(self) -> None:
        connection, self._connection = self._connection, None
        if connection is not None:
            try:
                connection.execute("ROLLBACK")
            finally:
                connection.close()


@dataclass(slots=True)
class _Active:
    planned_at: datetime
    started_at: datetime
    started_monotonic: float
    cancel: threading.Event
    thread: threading.Thread
    lock: ProcessLock | None
    timed_out: bool = False


@dataclass(slots=True)
class _State:
    job: ScheduledJob
    next_due: datetime
    active: _Active | None = None
    queued: datetime | None = None


def _utc_now() -> datetime:
    return datetime.now(UTC)


class AnalysisScheduler:
    """Esegue i job ammessi alle loro scadenze, senza sovrapposizioni contro politica."""

    def __init__(
        self,
        jobs: list[ScheduledJob],
        registry: Mapping[str, JobFunction],
        *,
        on_run: Callable[[JobRun], None] | None = None,
        clock: Callable[[], datetime] = _utc_now,
        monotonic: Callable[[], float] = time.monotonic,
        lock_dir: Path | None = None,
        catch_up: bool = False,
    ) -> None:
        seen: set[str] = set()
        for job in jobs:
            if not job.job_id or job.job_id in seen:
                raise SchedulerConfigError("invalid_job_id")
            seen.add(job.job_id)
            if job.kind not in registry:
                raise SchedulerConfigError("job_kind_not_allowed")
            if job.overlap not in OVERLAP_POLICIES:
                raise SchedulerConfigError("invalid_overlap_policy")
            if job.timeout_seconds <= 0:
                raise SchedulerConfigError("invalid_timeout")
            if (job.interval_seconds is None) == (job.daily_at is None):
                raise SchedulerConfigError("schedule_required")
            if job.interval_seconds is not None and job.interval_seconds <= 0:
                raise SchedulerConfigError("invalid_interval")
            if job.daily_at is not None:
                next_daily(clock(), job.daily_at, job.timezone)
        self._jobs = list(jobs)
        self._registry = dict(registry)
        self._on_run = on_run or (lambda _run: None)
        self._clock = clock
        self._monotonic = monotonic
        self._lock_dir = lock_dir
        self._catch_up = catch_up
        self._guard = threading.RLock()
        self._states: dict[str, _State] = {}
        self._started = False

    # ── scadenze ──

    def _after(self, job: ScheduledJob, moment: datetime) -> datetime:
        if job.interval_seconds is not None:
            return moment + timedelta(seconds=job.interval_seconds)
        assert job.daily_at is not None
        return next_daily(moment, job.daily_at, job.timezone)

    def start(self, *, last_planned: Mapping[str, datetime] | None = None) -> None:
        """Calcola le prime scadenze. ``last_planned`` serve solo con ``catch_up``."""
        with self._guard:
            if self._started:
                return
            now = self._clock()
            for job in self._jobs:
                due = self._after(job, now)
                if self._catch_up and last_planned and job.job_id in last_planned:
                    missed = self._after(job, last_planned[job.job_id])
                    if missed <= now:
                        due = now
                self._states[job.job_id] = _State(job, due)
            self._started = True

    def trigger(self, job_id: str) -> None:
        """Porta la scadenza del job a adesso: parte al prossimo ``tick``, sotto la stessa
        politica di sovrapposizione. Un job sconosciuto è un errore di configurazione."""
        with self._guard:
            if job_id not in self._states:
                raise SchedulerConfigError("unknown_job")
            self._states[job_id].next_due = self._clock()

    def next_due(self, job_id: str) -> datetime:
        with self._guard:
            return self._states[job_id].next_due

    # ── esecuzione ──

    def _emit(self, run: JobRun) -> None:
        try:
            self._on_run(run)
        except Exception:  # noqa: BLE001 - lo storico che fallisce non ferma lo scheduler
            return

    def _skipped(self, job: ScheduledJob, planned: datetime, reason: str) -> None:
        now = self._clock()
        self._emit(
            JobRun(job.job_id, job.kind, planned, now, now, 0, "skipped", reason=reason)
        )

    def _launch(self, state: _State, planned: datetime) -> None:
        job = state.job
        lock = None
        if self._lock_dir is not None:
            lock = ProcessLock(self._lock_dir / f"{job.job_id}.lock.sqlite")
            if not lock.acquire():
                self._skipped(job, planned, "locked_by_another_process")
                return
        cancel = threading.Event()
        started_at, started_monotonic = self._clock(), self._monotonic()
        function = self._registry[job.kind]

        def body() -> None:
            try:
                outcome = function(cancel)
                if not isinstance(outcome, JobOutcome):
                    outcome = JobOutcome("failed", reason="invalid_outcome")
            except Exception as error:  # noqa: BLE001 - isolamento del job
                outcome = JobOutcome("failed", reason=type(error).__name__)
            self._finish(state, active, outcome)

        thread = threading.Thread(
            target=body, name=f"monthasdevmind-job-{job.job_id}", daemon=True
        )
        active = _Active(planned, started_at, started_monotonic, cancel, thread, lock)
        state.active = active
        thread.start()

    def _finish(self, state: _State, active: _Active, outcome: JobOutcome) -> None:
        with self._guard:
            status, reason = outcome.status, outcome.reason
            if active.timed_out:
                status, reason = "timed_out", reason or "timeout"
            elif active.cancel.is_set() and status == "ok":
                status, reason = "cancelled", reason or "cancelled"
            elapsed = int((self._monotonic() - active.started_monotonic) * 1000)
            run = JobRun(
                state.job.job_id,
                state.job.kind,
                active.planned_at,
                active.started_at,
                self._clock(),
                max(elapsed, 0),
                status,
                counts=dict(outcome.counts),
                result_ref=outcome.result_ref,
                snapshot=outcome.snapshot,
                reason=reason,
                correlation_id=outcome.correlation_id,
            )
            if active.lock is not None:
                active.lock.release()
        # il record si consegna PRIMA di dichiarare il job concluso: chi aspetta la fine
        # di un giro deve trovare il suo record già scritto
        self._emit(run)
        with self._guard:
            if state.active is active:
                state.active = None
            queued, state.queued = state.queued, None
            if queued is not None and self._started:
                self._launch(state, queued)

    def tick(self) -> None:
        """Avvia i job arrivati a scadenza e fa scadere quelli oltre il tempo massimo."""
        with self._guard:
            if not self._started:
                raise SchedulerConfigError("scheduler_not_started")
            now, monotonic = self._clock(), self._monotonic()
            for state in self._states.values():
                job, active = state.job, state.active
                if (
                    active is not None
                    and not active.timed_out
                    and monotonic - active.started_monotonic > job.timeout_seconds
                ):
                    active.timed_out = True
                    active.cancel.set()
                if state.next_due > now:
                    continue
                planned = state.next_due
                state.next_due = self._after(job, now)
                if state.active is None:
                    self._launch(state, planned)
                elif job.overlap == "skip":
                    self._skipped(job, planned, "previous_still_running")
                elif job.overlap == "queue_one":
                    if state.queued is None:
                        state.queued = planned
                    else:
                        self._skipped(job, planned, "queue_full")
                else:  # cancel_previous
                    state.active.cancel.set()
                    if state.queued is not None:
                        self._skipped(job, state.queued, "superseded")
                    state.queued = planned

    def running(self) -> list[str]:
        with self._guard:
            return sorted(j for j, s in self._states.items() if s.active is not None)

    def stop(self, *, timeout: float = 10.0) -> None:
        """Chiede ai job di fermarsi e li aspetta. Chiamarlo due volte non cambia nulla."""
        with self._guard:
            if not self._started:
                return
            self._started = False
            threads = []
            for state in self._states.values():
                state.queued = None
                if state.active is not None:
                    state.active.cancel.set()
                    threads.append(state.active.thread)
        for thread in threads:
            thread.join(timeout)

    def run(self, *, stop: threading.Event, tick_seconds: float = 1.0) -> None:
        """Ciclo pronto: ``tick`` a intervalli finché ``stop`` non è impostato."""
        self.start()
        try:
            while not stop.is_set():
                self.tick()
                stop.wait(tick_seconds)
        finally:
            self.stop()
