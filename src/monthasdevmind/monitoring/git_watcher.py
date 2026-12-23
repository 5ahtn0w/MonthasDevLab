"""F024 — watcher delle modifiche git, a intervalli e senza hook (direzione 6A).

Il watcher è passivo: non crea thread e non parte all'import. Chi lo usa chiama ``poll()``
a intervalli e ``drain()`` per ritirare un lotto; ``run()`` è il ciclo pronto, fermabile.

Contratto:
- **osservazione**: ``git rev-parse HEAD`` e ``git status --porcelain=v1 -z`` con lista di
  argomenti, ``GIT_OPTIONAL_LOCKS=0`` (nessuna scrittura nell'indice di git), nessun prompt
  e un tempo massimo. Nessun comando che modifica la repository;
- **eventi**: ``added``, ``modified``, ``deleted``, ``renamed``, ``untracked``, con percorso
  relativo in forma POSIX. Sono la differenza fra due osservazioni: lo stato sporco
  trovato alla partenza è la base e non produce eventi. Un file già modificato che cambia
  ancora è riconosciuto da dimensione e data di modifica;
- **coalescenza**: più eventi sullo stesso percorso diventano uno, coerente con lo stato
  finale (``added`` poi ``deleted`` = nessun evento; ``deleted`` poi ``added`` =
  ``modified``; ``added`` poi ``modified`` = ``added``);
- **debounce**: ``drain()`` restituisce il lotto solo quando dall'ultimo cambiamento sono
  passati ``debounce_seconds``: una raffica produce un lotto solo, ordinato per percorso,
  con un ``batch_id`` che dipende soltanto dal contenuto;
- **esclusi**: i percorsi negati da F004 e i metadati interni non diventano eventi;
- **commit**: se ``HEAD`` si sposta, i file cambiati fra i due commit entrano nel lotto;
- **ripiego dichiarato**: ``fallback`` del lotto vale ``untracked`` (ci sono file non
  tracciati: git non ne conosce il contenuto), ``ambiguous`` (conflitti o stato non
  interpretabile) oppure ``overflow`` (troppi eventi in coda: il lotto chiede una
  rilettura completa invece di perdere eventi). In tutti e tre i casi chi consuma deve
  affidarsi al rilevamento per contenuto di F005/F012;
- **degrado**: git assente o in ritardo non ferma il watcher: ``state`` diventa
  ``degraded`` con ``diagnostic``, e la base resta quella dell'ultima osservazione riuscita.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

__all__ = [
    "ChangeBatch",
    "GitChangeEvent",
    "GitChangeWatcher",
    "GitStatusProvider",
    "GitUnavailableError",
    "GitWatcherConfigError",
    "SubprocessGit",
    "parse_name_status",
    "parse_porcelain",
]

KINDS = ("added", "modified", "deleted", "renamed", "untracked")
_INTERNAL_PARTS = frozenset({".git", ".monthasdevmind"})


class GitWatcherConfigError(Exception):
    """La radice non è una repository git o i parametri non sono validi."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class GitUnavailableError(Exception):
    """Git non ha risposto: assente, in errore o oltre il tempo massimo."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True, order=True)
class GitChangeEvent:
    path: str
    kind: str
    old_path: str = ""

    def to_json(self) -> dict[str, str]:
        document = {"path": self.path, "kind": self.kind}
        if self.old_path:
            document["old_path"] = self.old_path
        return document


@dataclass(frozen=True, slots=True)
class ChangeBatch:
    batch_id: str
    at: datetime
    head: str
    events: tuple[GitChangeEvent, ...]
    fallback: str = ""

    def to_json(self) -> dict[str, object]:
        return {
            "batch_id": self.batch_id,
            "at": self.at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "head": self.head,
            "fallback": self.fallback,
            "events": [event.to_json() for event in self.events],
        }


class GitStatusProvider(Protocol):
    """Letture di git di cui il watcher ha bisogno; sostituibile nei test."""

    def head(self) -> str: ...

    def status(self) -> str: ...

    def changed_between(self, old: str, new: str) -> str: ...


class SubprocessGit:
    """Provider vero: solo comandi di lettura, mai una shell."""

    def __init__(self, root: Path, *, timeout: float = 10.0) -> None:
        self._root = root
        self._timeout = timeout

    def _run(self, *arguments: str) -> str:
        environment = {
            **os.environ,
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_TERMINAL_PROMPT": "0",
            "LC_ALL": "C",
        }
        try:
            done = subprocess.run(
                ["git", "-c", "core.quotepath=off", *arguments],
                cwd=self._root,
                env=environment,
                capture_output=True,
                timeout=self._timeout,
                stdin=subprocess.DEVNULL,
                check=False,
            )
        except FileNotFoundError as error:
            raise GitUnavailableError("git_missing") from error
        except subprocess.TimeoutExpired as error:
            raise GitUnavailableError("git_timeout") from error
        except OSError as error:
            raise GitUnavailableError("git_failed") from error
        if done.returncode != 0:
            raise GitUnavailableError("git_failed")
        return done.stdout.decode("utf-8", errors="surrogateescape")

    def is_repository(self) -> bool:
        try:
            return self._run("rev-parse", "--is-inside-work-tree").strip() == "true"
        except GitUnavailableError as error:
            if error.code == "git_failed":
                return False
            raise

    def head(self) -> str:
        try:
            return self._run("rev-parse", "--verify", "HEAD").strip()
        except GitUnavailableError as error:
            if error.code == "git_failed":
                return ""  # repository senza commit
            raise

    def status(self) -> str:
        return self._run("status", "--porcelain=v1", "-z", "--untracked-files=all")

    def changed_between(self, old: str, new: str) -> str:
        return self._run("diff", "--name-status", "-z", "-M", old, new)


def parse_porcelain(text: str) -> tuple[dict[str, GitChangeEvent], bool]:
    """Stato ``--porcelain=v1 -z`` → evento per percorso, più ``True`` se lo stato è
    ambiguo (conflitti o righe non interpretabili)."""
    events: dict[str, GitChangeEvent] = {}
    ambiguous = False
    fields = text.split("\0")
    index = 0
    while index < len(fields):
        entry = fields[index]
        index += 1
        if not entry:
            continue
        if len(entry) < 4 or entry[2] != " ":
            ambiguous = True
            continue
        code, path = entry[:2], entry[3:]
        if code == "??":
            events[path] = GitChangeEvent(path, "untracked")
        elif code == "!!":
            continue
        elif "U" in code or code in ("AA", "DD"):
            ambiguous = True
            events[path] = GitChangeEvent(path, "modified")
        elif "R" in code or "C" in code:
            old = fields[index] if index < len(fields) else ""
            index += 1
            kind = "renamed" if "R" in code else "added"
            events[path] = GitChangeEvent(path, kind, old if kind == "renamed" else "")
        elif "D" in code:
            events[path] = GitChangeEvent(path, "deleted")
        elif "A" in code:
            events[path] = GitChangeEvent(path, "added")
        elif "M" in code or "T" in code:
            events[path] = GitChangeEvent(path, "modified")
        else:
            ambiguous = True
    return events, ambiguous


def parse_name_status(text: str) -> dict[str, GitChangeEvent]:
    """Uscita di ``git diff --name-status -z`` → evento per percorso."""
    events: dict[str, GitChangeEvent] = {}
    fields = [f for f in text.split("\0")]
    index = 0
    while index < len(fields):
        code = fields[index]
        index += 1
        if not code:
            continue
        letter = code[0]
        if letter in ("R", "C") and index + 1 < len(fields):
            old, new = fields[index], fields[index + 1]
            index += 2
            if letter == "R":
                events[new] = GitChangeEvent(new, "renamed", old)
            else:
                events[new] = GitChangeEvent(new, "added")
            continue
        if index >= len(fields):
            break
        path = fields[index]
        index += 1
        kind = {"A": "added", "D": "deleted"}.get(letter, "modified")
        events[path] = GitChangeEvent(path, kind)
    return events


def _merge(old: GitChangeEvent | None, new: GitChangeEvent) -> GitChangeEvent | None:
    """Evento coerente con lo stato finale; ``None`` = il percorso è tornato com'era."""
    if old is None:
        return new
    born = old.kind in ("added", "untracked")
    if new.kind == "deleted":
        return None if born else new
    if old.kind == "deleted":
        return GitChangeEvent(new.path, "modified")
    if born and new.kind == "modified":
        return old
    if old.kind == "renamed" and new.kind == "modified":
        return old
    return new


def _utc_now() -> datetime:
    return datetime.now(UTC)


class GitChangeWatcher:
    """Confronta osservazioni successive di git e produce lotti deduplicati."""

    def __init__(
        self,
        root: Path,
        *,
        provider: GitStatusProvider | None = None,
        clock: Callable[[], datetime] = _utc_now,
        is_excluded: Callable[[str], bool] | None = None,
        fingerprint: Callable[[str], str] | None = None,
        debounce_seconds: float = 2.0,
        max_pending: int = 5000,
    ) -> None:
        if debounce_seconds < 0 or max_pending < 1:
            raise GitWatcherConfigError("invalid_watcher_settings")
        self.root = root
        if provider is None:
            real = SubprocessGit(root)
            try:
                inside = real.is_repository()
            except GitUnavailableError as error:
                raise GitWatcherConfigError(error.code) from error
            if not inside:
                raise GitWatcherConfigError("not_a_git_repository")
            provider = real
        self._provider = provider
        self._clock = clock
        self._is_excluded = is_excluded or (lambda _path: False)
        self._fingerprint = fingerprint or self._stat_fingerprint
        self._debounce = debounce_seconds
        self._max_pending = max_pending
        self._lock = threading.Lock()
        self._started = False
        self._head = ""
        self._seen: dict[str, tuple[GitChangeEvent, str]] = {}
        self._pending: dict[str, GitChangeEvent] = {}
        self._last_change: datetime | None = None
        self._fallback = ""
        self.state = "stopped"
        self.diagnostic = ""

    # ── osservazione ──

    def _stat_fingerprint(self, path: str) -> str:
        try:
            info = (self.root / path).lstat()
        except OSError:
            return "absent"
        return f"{info.st_size}:{info.st_mtime_ns}"

    def _keep(self, path: str) -> bool:
        parts = Path(path).parts
        if not parts or _INTERNAL_PARTS.intersection(parts):
            return False
        return not self._is_excluded(path)

    def _observe(self) -> tuple[str, dict[str, tuple[GitChangeEvent, str]], bool]:
        head = self._provider.head()
        events, ambiguous = parse_porcelain(self._provider.status())
        seen = {
            path: (event, self._fingerprint(path))
            for path, event in events.items()
            if self._keep(path)
        }
        return head, seen, ambiguous

    def start(self) -> None:
        """Prende la base. Chiamarlo due volte non cambia nulla."""
        with self._lock:
            if self._started:
                return
            try:
                self._head, self._seen, _ = self._observe()
                self.state, self.diagnostic = "watching", ""
            except GitUnavailableError as error:
                self._head, self._seen = "", {}
                self.state, self.diagnostic = "degraded", error.code
            self._pending.clear()
            self._last_change = None
            self._fallback = ""
            self._started = True

    def stop(self) -> None:
        """Ferma e dimentica la coda. Chiamarlo due volte non cambia nulla."""
        with self._lock:
            self._started = False
            self._pending.clear()
            self._last_change = None
            self._fallback = ""
            self.state = "stopped"

    def _add(self, event: GitChangeEvent) -> None:
        merged = _merge(self._pending.get(event.path), event)
        if merged is None:
            self._pending.pop(event.path, None)
        else:
            self._pending[event.path] = merged

    def poll(self) -> int:
        """Una osservazione: aggiorna la coda e restituisce quanti eventi sono in attesa."""
        with self._lock:
            if not self._started:
                raise GitWatcherConfigError("watcher_not_started")
            try:
                head, seen, ambiguous = self._observe()
            except GitUnavailableError as error:
                self.state, self.diagnostic = "degraded", error.code
                return len(self._pending)
            changed = False
            if head != self._head:
                changed = True
                if self._head and head:
                    try:
                        between = parse_name_status(
                            self._provider.changed_between(self._head, head)
                        )
                    except GitUnavailableError:
                        between, ambiguous = {}, True
                    for path, event in sorted(between.items()):
                        if self._keep(path):
                            self._add(event)
                else:
                    ambiguous = True
            for path in sorted(set(self._seen) | set(seen)):
                before, after = self._seen.get(path), seen.get(path)
                if before == after:
                    continue
                changed = True
                if after is None:
                    # il percorso non è più sporco: committato (già visto sopra) o ripristinato
                    if head == self._head:
                        was = before[0].kind if before else ""
                        kind = (
                            "deleted" if was in ("added", "untracked") else "modified"
                        )
                        self._add(GitChangeEvent(path, kind))
                    continue
                self._add(after[0])
            if any(event.kind == "untracked" for event in self._pending.values()):
                self._fallback = self._fallback or "untracked"
            if ambiguous:
                self._fallback = "ambiguous"
            if len(self._pending) > self._max_pending:
                self._pending.clear()
                self._fallback = "overflow"
                changed = True
            if changed:
                self._last_change = self._clock()
            self._head, self._seen = head, seen
            self.state, self.diagnostic = "watching", ""
            return len(self._pending)

    def drain(self) -> ChangeBatch | None:
        """Il lotto pronto, oppure ``None`` se non c'è nulla o la raffica non è finita."""
        with self._lock:
            if self._last_change is None:
                return None
            if not self._pending and self._fallback != "overflow":
                self._last_change, self._fallback = None, ""
                return None
            now = self._clock()
            if (now - self._last_change).total_seconds() < self._debounce:
                return None
            events = tuple(sorted(self._pending.values()))
            digest = hashlib.sha256()
            digest.update(self._head.encode())
            digest.update(self._fallback.encode())
            for event in events:
                digest.update(
                    f"\0{event.path}\0{event.kind}\0{event.old_path}".encode(
                        "utf-8", errors="surrogateescape"
                    )
                )
            batch = ChangeBatch(
                batch_id="batch-" + digest.hexdigest()[:16],
                at=now,
                head=self._head,
                events=events,
                fallback=self._fallback,
            )
            self._pending.clear()
            self._last_change, self._fallback = None, ""
            return batch

    def run(
        self,
        on_batch: Callable[[ChangeBatch], None],
        *,
        stop: threading.Event,
        interval_seconds: float = 5.0,
    ) -> None:
        """Ciclo pronto: osserva, consegna i lotti, si ferma quando ``stop`` è impostato."""
        self.start()
        try:
            while not stop.is_set():
                self.poll()
                batch = self.drain()
                if batch is not None:
                    on_batch(batch)
                stop.wait(interval_seconds)
        finally:
            self.stop()
