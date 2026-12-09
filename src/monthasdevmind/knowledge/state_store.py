"""Archivio di stato SQLite (F005, fasi 4B-4C).

``RepositoryStateStore`` apre in modo pigro (alla prima operazione) un database
SQLite locale, fuori dal repository analizzato, e ne verifica o inizializza lo
schema versione 1. La fase 4C aggiunge la persistenza atomica di uno snapshot
(``commit_baseline``, con compare-and-swap sull'id del baseline atteso) e la
lettura del baseline attivo (``load_baseline``). Non esistono ancora retention,
``replace_baseline`` o migrazioni.

Garanzie di sicurezza:

* il percorso del database e' assoluto, non e' un URI SQLite ne' ``:memory:``,
  non sta dentro il repository, non e' un symlink ne' un oggetto speciale; la
  directory padre non viene mai creata;
* i valori sono sempre parametri SQL; i soli ``PRAGMA`` interpolati usano
  costanti o interi validati (``PRAGMA`` non accetta parametri);
* i messaggi riportano solo codici e categorie, mai percorsi assoluti; le
  eccezioni ``sqlite3``/``OSError`` originali non vengono concatenate (le
  eccezioni di dominio sono sollevate fuori dai blocchi ``except``);
* ogni incertezza fallisce chiusa; un database di un altro repository, non
  SQLite, corrotto o con schema non supportato non viene mai modificato.

Limiti residui: finestre TOCTOU tra la validazione del percorso e l'apertura;
su Windows i permessi POSIX non sono applicabili (ACL ereditate); l'istanza
mantiene una connessione ``sqlite3`` legata al thread che la crea.
"""

import hashlib
import os
import sqlite3
import stat
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Self

from monthasdevmind.knowledge.changes import (
    BaselineConflictError,
    CorruptedStateStoreError,
    FileFingerprint,
    PolicyFingerprintMismatchError,
    RepositoryIdentityMismatchError,
    StateStoreBusyError,
    StateStoreError,
    UnsupportedSchemaError,
)
from monthasdevmind.knowledge.policy import ConfigurationError
from monthasdevmind.knowledge.snapshot import RepositorySnapshot

APPLICATION_ID = 0x4D444D53  # "MDMS": riconosce i database di MonthasDevMind
SCHEMA_USER_VERSION = 1
DEFAULT_BUSY_TIMEOUT_SECONDS = 5.0
RETAINED_HISTORICAL_SNAPSHOTS = 5
IDENTITY_PREFIX = "v1:"
REQUIRED_TABLES = frozenset({"meta", "snapshots", "snapshot_files", "baseline"})


@dataclass(frozen=True, slots=True)
class SnapshotRecord:
    """Metadati di uno snapshot conservato (senza file, percorsi o contenuti)."""

    sequence: int
    snapshot_id: str
    policy_fingerprint: str
    collected_at: datetime
    file_count: int
    is_baseline: bool


_MAX_BUSY_TIMEOUT_SECONDS = 3600.0

_SCHEMA_V1 = (
    """
    CREATE TABLE meta (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    ) WITHOUT ROWID
    """,
    """
    CREATE TABLE snapshots (
        sequence           INTEGER PRIMARY KEY AUTOINCREMENT,
        snapshot_id        TEXT NOT NULL UNIQUE,
        policy_fingerprint TEXT NOT NULL,
        verification       TEXT NOT NULL,
        collected_at       TEXT NOT NULL,
        schema_version     INTEGER NOT NULL,
        file_count         INTEGER NOT NULL CHECK (file_count >= 0)
    )
    """,
    """
    CREATE TABLE snapshot_files (
        snapshot_id   TEXT    NOT NULL
            REFERENCES snapshots(snapshot_id) ON DELETE CASCADE,
        relative_path TEXT    NOT NULL,
        content_hash  TEXT    NOT NULL,
        size_bytes    INTEGER NOT NULL CHECK (size_bytes >= 0),
        mtime_ns      INTEGER NOT NULL CHECK (mtime_ns >= 0),
        PRIMARY KEY (snapshot_id, relative_path)
    ) WITHOUT ROWID
    """,
    """
    CREATE TABLE baseline (
        id          INTEGER PRIMARY KEY CHECK (id = 1),
        snapshot_id TEXT NOT NULL REFERENCES snapshots(snapshot_id),
        updated_at  TEXT NOT NULL
    )
    """,
)


def _describe_schema(conn: sqlite3.Connection) -> list[tuple]:
    """Descrizione normalizzata dello schema: oggetti, SQL, colonne, FK e indici."""
    objects = conn.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
    ).fetchall()
    description: list[tuple] = [
        (kind, name, table, " ".join(sql.split()).lower() if sql else None)
        for kind, name, table, sql in objects
    ]
    # I nomi vengono quotati: i PRAGMA non accettano parametri.
    for kind, name, _table, _sql in objects:
        if kind != "table":
            continue
        quoted = '"' + name.replace('"', '""') + '"'
        description.append(
            ("columns", name, conn.execute(f"PRAGMA table_xinfo({quoted})").fetchall())
        )
        description.append(
            (
                "foreign_keys",
                name,
                sorted(conn.execute(f"PRAGMA foreign_key_list({quoted})").fetchall()),
            )
        )
        description.append(
            (
                "indexes",
                name,
                sorted(conn.execute(f"PRAGMA index_list({quoted})").fetchall()),
            )
        )
    return description


def _expected_schema() -> list[tuple]:
    reference = sqlite3.connect(":memory:")
    try:
        for statement in _SCHEMA_V1:
            reference.execute(statement)
        return _describe_schema(reference)
    finally:
        reference.close()


def _lstat(path: Path) -> tuple[os.stat_result | None, str | None]:
    """``lstat`` che restituisce solo il nome dell'errore, mai l'eccezione."""
    try:
        return os.lstat(path), None
    except OSError as exc:
        return None, type(exc).__name__


def _resolve_strict(path: Path) -> tuple[Path | None, str | None]:
    try:
        return path.resolve(strict=True), None
    except (OSError, RuntimeError) as exc:
        return None, type(exc).__name__


def _is_within(candidate: Path, root: Path) -> bool:
    return Path(os.path.normcase(str(candidate))).is_relative_to(
        Path(os.path.normcase(str(root)))
    )


def _resolve_root(repository_root: Path) -> Path:
    if not isinstance(repository_root, Path):
        raise TypeError("repository_root deve essere un pathlib.Path")
    if not repository_root.is_absolute():
        raise ConfigurationError("la radice del repository deve essere assoluta")
    resolved, error = _resolve_strict(repository_root)
    if resolved is None:
        raise ConfigurationError(f"radice del repository non valida ({error})")
    if not resolved.is_dir():
        raise ConfigurationError("la radice del repository non e' una directory")
    return resolved


def compute_repository_identity(repository_root: Path) -> str:
    """Identita' deterministica: ``v1:`` + SHA-256 della radice canonica (S10).

    La radice canonica e' ``resolve(strict=True)`` seguito da
    ``os.path.normcase``: su Windows e' insensibile alle maiuscole, su POSIX no
    e non viene applicata alcuna normalizzazione Unicode.
    """
    root = _resolve_root(repository_root)
    canonical = os.path.normcase(str(root))
    try:
        payload = canonical.encode("utf-8")
    except UnicodeEncodeError:
        payload = None
    if payload is None:
        raise ConfigurationError("la radice del repository non e' codificabile")
    return IDENTITY_PREFIX + hashlib.sha256(payload).hexdigest()


def _check_database_file_type(path: Path) -> None:
    info, error = _lstat(path)
    if info is None:
        if error == "FileNotFoundError":
            return
        raise ConfigurationError(f"database non verificabile ({error})")
    if stat.S_ISLNK(info.st_mode) or os.path.isjunction(path):
        raise ConfigurationError("il database non puo' essere un symlink")
    if not stat.S_ISREG(info.st_mode):
        raise ConfigurationError("il database deve essere un file regolare")
    if info.st_nlink > 1:
        raise ConfigurationError("il database non puo' avere hard link multipli")


def _check_journal_file(database: Path) -> None:
    """Il journal di SQLite, se presente, deve essere un file regolare non condiviso."""
    journal = database.with_name(database.name + "-journal")
    info, error = _lstat(journal)
    if info is None:
        if error == "FileNotFoundError":
            return
        raise ConfigurationError(f"journal non verificabile ({error})")
    if (
        stat.S_ISLNK(info.st_mode)
        or os.path.isjunction(journal)
        or not stat.S_ISREG(info.st_mode)
        or info.st_nlink > 1
    ):
        raise ConfigurationError("il journal del database non e' un file regolare")


def _validate_database_path(db_path: Path, root: Path) -> Path:
    """Valida ``db_path`` e restituisce il percorso risolto (padre risolto + nome)."""
    if not isinstance(db_path, Path):
        raise TypeError("db_path deve essere un pathlib.Path")
    text = str(db_path)
    if text == ":memory:" or text.lower().startswith("file:"):
        raise ConfigurationError("percorso del database non valido (URI o :memory:)")
    if not db_path.is_absolute():
        raise ConfigurationError("il percorso del database deve essere assoluto")
    name = db_path.name
    if name in ("", ".", "..") or (os.name == "nt" and ":" in name):
        raise ConfigurationError("nome del file di database non valido")
    parent, error = _resolve_strict(db_path.parent)
    if parent is None:
        raise ConfigurationError(f"directory padre del database non valida ({error})")
    if not parent.is_dir():
        raise ConfigurationError("la directory padre del database non e' valida")
    resolved = parent / name
    if _is_within(resolved, root):
        raise ConfigurationError("il database non puo' stare dentro il repository")
    _check_database_file_type(resolved)
    return resolved


def _translate_sqlite_error(exc: sqlite3.Error) -> StateStoreError:
    """Mappa un errore ``sqlite3`` in un errore di dominio con sola categoria."""
    name = type(exc).__name__
    message = str(exc).lower()
    if isinstance(exc, sqlite3.OperationalError):
        if "locked" in message or "busy" in message:
            return StateStoreBusyError(f"database occupato oltre il timeout ({name})")
        return StateStoreError(f"database non accessibile ({name})")
    if isinstance(exc, sqlite3.ProgrammingError | sqlite3.InterfaceError):
        return StateStoreError(f"uso non valido della connessione ({name})")
    if isinstance(exc, sqlite3.DatabaseError):
        return CorruptedStateStoreError(f"database non leggibile o corrotto ({name})")
    return StateStoreError(f"errore del database ({name})")


def _pragma_value(conn: sqlite3.Connection, name: str) -> object:
    # Solo nomi costanti del modulo: PRAGMA non supporta parametri.
    row = conn.execute(f"PRAGMA {name}").fetchone()
    return None if row is None else row[0]


class RepositoryStateStore:
    """Archivio di stato SQLite di un repository (fondamenta, fase 4B).

    L'apertura e l'inizializzazione sono pigre: il costruttore valida i
    percorsi e calcola l'identita' ma non apre il database e non crea file.
    """

    def __init__(
        self,
        db_path: Path,
        repository_root: Path,
        *,
        busy_timeout: float = DEFAULT_BUSY_TIMEOUT_SECONDS,
    ) -> None:
        if isinstance(busy_timeout, bool) or not isinstance(busy_timeout, int | float):
            raise TypeError("busy_timeout deve essere un numero")
        if not 0 < busy_timeout <= _MAX_BUSY_TIMEOUT_SECONDS:
            raise ConfigurationError("busy_timeout fuori dall'intervallo ammesso")
        self._root_request = repository_root
        self._db_request = db_path
        self._root = _resolve_root(repository_root)
        self._identity = compute_repository_identity(repository_root)
        self._db_path = _validate_database_path(db_path, self._root)
        self._busy_ms = int(busy_timeout * 1000)
        self._conn: sqlite3.Connection | None = None
        self._closed = False

    @property
    def repository_identity(self) -> str:
        return self._identity

    @property
    def closed(self) -> bool:
        return self._closed

    def __enter__(self) -> Self:
        if self._closed:
            raise StateStoreError("lo store e' chiuso")
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Chiude la connessione (idempotente); dopo la chiusura lo store e' inutilizzabile.

        Se la chiusura fallisce (es. thread diverso da quello proprietario) il
        riferimento alla connessione viene conservato: una nuova chiamata a
        ``close()`` dal thread corretto la chiude davvero.
        """
        self._closed = True
        conn = self._conn
        if conn is None:
            return
        failure: StateStoreError | None = None
        try:
            conn.close()
        except sqlite3.Error as exc:
            failure = _translate_sqlite_error(exc)
        if failure is not None:
            raise failure
        self._conn = None

    def check_integrity(self) -> None:
        """Esegue ``PRAGMA quick_check`` su richiesta esplicita (S11)."""
        conn = self._connection()
        failure: StateStoreError | None = None
        try:
            self._quick_check(conn)
        except sqlite3.Error as exc:
            failure = _translate_sqlite_error(exc)
        if failure is not None:
            raise failure

    def _transaction[T](
        self, work: Callable[[sqlite3.Connection], T], *, write: bool
    ) -> T:
        """Esegue ``work`` in una transazione esplicita (BEGIN IMMEDIATE se scrive).

        Lo schema e l'identita' vengono riverificati dentro la transazione; ogni
        errore (anche inatteso) produce ROLLBACK prima di propagarsi, e gli
        errori ``sqlite3`` sono tradotti fuori dai blocchi ``except``.
        """
        conn = self._connection()
        outcome: T | None = None
        failure: StateStoreError | None = None
        try:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                self._validate_schema(conn)
                outcome = work(conn)
                conn.execute("COMMIT")
            except BaseException:
                self._rollback(conn)
                raise
        except sqlite3.Error as exc:
            failure = _translate_sqlite_error(exc)
        except (OverflowError, UnicodeEncodeError) as exc:
            failure = StateStoreError(
                f"valore non memorizzabile ({type(exc).__name__})"
            )
        if failure is not None:
            raise failure
        return outcome  # type: ignore[return-value]

    @staticmethod
    def _rollback(conn: sqlite3.Connection) -> None:
        if not conn.in_transaction:
            return
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            # La connessione annulla comunque la transazione alla chiusura; l'errore
            # originale e' quello che si propaga.
            pass

    def load_baseline(
        self, *, policy_fingerprint: str | None = None
    ) -> RepositorySnapshot | None:
        """Ricostruisce il baseline attivo (``None`` se assente) validandone la coerenza."""
        if policy_fingerprint is not None and not isinstance(policy_fingerprint, str):
            raise TypeError("policy_fingerprint deve essere str o None")
        snapshot = self._transaction(self._read_baseline, write=False)
        if (
            snapshot is not None
            and policy_fingerprint is not None
            and snapshot.policy_fingerprint != policy_fingerprint
        ):
            raise PolicyFingerprintMismatchError(
                "il policy fingerprint del baseline non coincide con quello richiesto"
            )
        return snapshot

    def commit_baseline(
        self, snapshot: RepositorySnapshot, *, expected_baseline_id: str | None
    ) -> None:
        """Persiste ``snapshot`` e lo rende baseline in un'unica transazione (CAS ordinario).

        ``expected_baseline_id=None`` richiede l'assenza di baseline; altrimenti
        l'id atteso deve coincidere con il baseline attivo (``BaselineConflictError``).
        Un policy fingerprint diverso da quello del baseline attivo solleva
        ``PolicyFingerprintMismatchError``. In caso di errore nulla viene modificato.
        """
        self._write_baseline(snapshot, expected_baseline_id, allow_policy_change=False)

    def replace_baseline(
        self, snapshot: RepositorySnapshot, *, expected_baseline_id: str | None
    ) -> None:
        """Come ``commit_baseline`` ma ammette un policy fingerprint diverso (S4).

        E' l'unico modo per avanzare dopo un ``PolicyFingerprintMismatchError`` ed e'
        sempre una chiamata esplicita: non viene mai invocata da ``commit_baseline``.
        L'identita' del repository non viene mai aggirata e il compare-and-swap
        resta obbligatorio.
        """
        self._write_baseline(snapshot, expected_baseline_id, allow_policy_change=True)

    def list_snapshots(self) -> tuple[SnapshotRecord, ...]:
        """Elenca gli snapshot conservati per ``sequence`` crescente (sola lettura)."""
        return self._transaction(self._read_records, write=False)

    @staticmethod
    def _read_records(conn: sqlite3.Connection) -> tuple[SnapshotRecord, ...]:
        rows = conn.execute(
            "SELECT s.sequence, s.snapshot_id, s.policy_fingerprint, s.collected_at, "
            "s.file_count, b.snapshot_id IS NOT NULL FROM snapshots AS s "
            "LEFT JOIN baseline AS b ON b.snapshot_id = s.snapshot_id "
            "ORDER BY s.sequence"
        ).fetchall()
        records: list[SnapshotRecord] = []
        failed = False
        try:
            for sequence, snapshot_id, policy_fp, collected, count, active in rows:
                if not isinstance(collected, str):
                    raise TypeError("collected_at non valido")
                when = datetime.fromisoformat(collected)
                if when.tzinfo is None:
                    raise ValueError("collected_at senza fuso orario")
                for number in (sequence, count):
                    if isinstance(number, bool) or not isinstance(number, int):
                        raise TypeError("valore numerico non valido")
                for text in (snapshot_id, policy_fp):
                    if not isinstance(text, str):
                        raise TypeError("valore testuale non valido")
                records.append(
                    SnapshotRecord(
                        sequence=sequence,
                        snapshot_id=snapshot_id,
                        policy_fingerprint=policy_fp,
                        collected_at=when,
                        file_count=count,
                        is_baseline=bool(active),
                    )
                )
        except (TypeError, ValueError):
            failed = True
        if failed:
            raise CorruptedStateStoreError("elenco degli snapshot non valido")
        return tuple(records)

    def _write_baseline(
        self,
        snapshot: RepositorySnapshot,
        expected_baseline_id: str | None,
        *,
        allow_policy_change: bool,
    ) -> None:
        if not isinstance(snapshot, RepositorySnapshot):
            raise TypeError("snapshot deve essere un RepositorySnapshot")
        if expected_baseline_id is not None and not isinstance(
            expected_baseline_id, str
        ):
            raise TypeError("expected_baseline_id deve essere str o None")
        # Il costruttore ricalcola snapshot_id e riverifica ordine e tipi.
        validated = RepositorySnapshot(
            snapshot_id=snapshot.snapshot_id,
            policy_fingerprint=snapshot.policy_fingerprint,
            verification=snapshot.verification,
            collected_at=snapshot.collected_at,
            files=snapshot.files,
            schema_version=snapshot.schema_version,
        )

        def work(conn: sqlite3.Connection) -> None:
            row = conn.execute(
                "SELECT snapshot_id FROM baseline WHERE id = 1"
            ).fetchone()
            active_id = None if row is None else row[0]
            if active_id != expected_baseline_id:
                raise BaselineConflictError(
                    "il baseline attivo non coincide con quello atteso"
                )
            if active_id is not None and not allow_policy_change:
                active = conn.execute(
                    "SELECT policy_fingerprint FROM snapshots WHERE snapshot_id = ?",
                    (active_id,),
                ).fetchone()
                if active is None:
                    raise CorruptedStateStoreError("snapshot del baseline mancante")
                if active[0] != validated.policy_fingerprint:
                    raise PolicyFingerprintMismatchError(
                        "il policy fingerprint dello snapshot differisce da quello del baseline"
                    )
            if self._snapshot_exists(conn, validated.snapshot_id):
                self._verify_stored_snapshot(conn, validated)
            else:
                self._insert_snapshot(conn, validated)
                self._insert_files(conn, validated)
            self._set_baseline(conn, validated)
            self._apply_retention(conn, validated.snapshot_id)

        self._transaction(work, write=True)

    @staticmethod
    def _apply_retention(conn: sqlite3.Connection, active_id: str) -> None:
        """Conserva il baseline attivo e gli ultimi N storici per ``sequence`` (S2)."""
        obsolete = [
            row[0]
            for row in conn.execute(
                "SELECT snapshot_id FROM snapshots WHERE snapshot_id <> ? "
                "ORDER BY sequence DESC LIMIT -1 OFFSET ?",
                (active_id, RETAINED_HISTORICAL_SNAPSHOTS),
            )
        ]
        conn.executemany(
            "DELETE FROM snapshot_files WHERE snapshot_id = ?",
            [(item,) for item in obsolete],
        )
        conn.executemany(
            "DELETE FROM snapshots WHERE snapshot_id = ?",
            [(item,) for item in obsolete],
        )

    @staticmethod
    def _snapshot_exists(conn: sqlite3.Connection, snapshot_id: str) -> bool:
        row = conn.execute(
            "SELECT 1 FROM snapshots WHERE snapshot_id = ?", (snapshot_id,)
        ).fetchone()
        return row is not None

    @staticmethod
    def _insert_snapshot(
        conn: sqlite3.Connection, snapshot: RepositorySnapshot
    ) -> None:
        conn.execute(
            "INSERT INTO snapshots (snapshot_id, policy_fingerprint, verification, "
            "collected_at, schema_version, file_count) VALUES (?, ?, ?, ?, ?, ?)",
            (
                snapshot.snapshot_id,
                snapshot.policy_fingerprint,
                snapshot.verification.value,
                snapshot.collected_at.isoformat(),
                snapshot.schema_version,
                len(snapshot.files),
            ),
        )

    @staticmethod
    def _insert_files(conn: sqlite3.Connection, snapshot: RepositorySnapshot) -> None:
        conn.executemany(
            "INSERT INTO snapshot_files (snapshot_id, relative_path, content_hash, "
            "size_bytes, mtime_ns) VALUES (?, ?, ?, ?, ?)",
            [
                (
                    snapshot.snapshot_id,
                    item.relative_path,
                    item.content_hash,
                    item.size_bytes,
                    item.mtime_ns,
                )
                for item in snapshot.files
            ],
        )

    @staticmethod
    def _set_baseline(conn: sqlite3.Connection, snapshot: RepositorySnapshot) -> None:
        conn.execute(
            "INSERT INTO baseline (id, snapshot_id, updated_at) VALUES (1, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET snapshot_id = excluded.snapshot_id, "
            "updated_at = excluded.updated_at",
            (snapshot.snapshot_id, datetime.now(UTC).isoformat()),
        )

    def _verify_stored_snapshot(
        self, conn: sqlite3.Connection, snapshot: RepositorySnapshot
    ) -> None:
        """Uno snapshot gia' presente non viene riscritto: deve coincidere col nuovo."""
        stored = self._load_snapshot(conn, snapshot.snapshot_id)
        if (
            stored.policy_fingerprint != snapshot.policy_fingerprint
            or stored.verification != snapshot.verification
            or stored.schema_version != snapshot.schema_version
            or stored.files != snapshot.files
        ):
            raise CorruptedStateStoreError(
                "snapshot gia' presente con contenuto diverso"
            )

    def _read_baseline(self, conn: sqlite3.Connection) -> RepositorySnapshot | None:
        row = conn.execute("SELECT snapshot_id FROM baseline WHERE id = 1").fetchone()
        if row is None:
            return None
        if not isinstance(row[0], str):
            raise CorruptedStateStoreError("riferimento al baseline non valido")
        return self._load_snapshot(conn, row[0])

    @staticmethod
    def _load_snapshot(
        conn: sqlite3.Connection, snapshot_id: str
    ) -> RepositorySnapshot:
        meta = conn.execute(
            "SELECT snapshot_id, policy_fingerprint, verification, collected_at, "
            "schema_version, file_count FROM snapshots WHERE snapshot_id = ?",
            (snapshot_id,),
        ).fetchone()
        if meta is None:
            raise CorruptedStateStoreError("snapshot mancante")
        rows = conn.execute(
            "SELECT relative_path, content_hash, size_bytes, mtime_ns "
            "FROM snapshot_files WHERE snapshot_id = ? ORDER BY relative_path",
            (snapshot_id,),
        ).fetchall()
        rebuilt: RepositorySnapshot | None = None
        try:
            stored_id, policy_fp, verification, collected, version, count = meta
            if isinstance(count, bool) or not isinstance(count, int):
                raise TypeError("file_count non valido")
            if not isinstance(collected, str):
                raise TypeError("collected_at non valido")
            files = tuple(FileFingerprint(*row) for row in rows)
            if count != len(files):
                raise ValueError("file_count incoerente")
            rebuilt = RepositorySnapshot(
                snapshot_id=stored_id,
                policy_fingerprint=policy_fp,
                verification=verification,
                collected_at=datetime.fromisoformat(collected),
                files=files,
                schema_version=version,
            )
        except (TypeError, ValueError):
            rebuilt = None
        if rebuilt is None:
            raise CorruptedStateStoreError(
                "snapshot persistito non valido o incoerente"
            )
        return rebuilt

    def _connection(self) -> sqlite3.Connection:
        """Restituisce la connessione, aprendola e inizializzandola alla prima chiamata."""
        if self._closed:
            raise StateStoreError("lo store e' chiuso")
        if self._conn is not None:
            return self._conn
        failure: StateStoreError | None = None
        conn: sqlite3.Connection | None = None
        try:
            conn = self._open()
        except sqlite3.Error as exc:
            failure = _translate_sqlite_error(exc)
        except OSError as exc:
            failure = StateStoreError(
                f"database non accessibile ({type(exc).__name__})"
            )
        if failure is not None:
            raise failure
        if conn is None:
            raise StateStoreError("apertura del database non riuscita")
        self._conn = conn
        return conn

    def _open(self) -> sqlite3.Connection:
        self._revalidate()
        self._ensure_database_file()
        conn = sqlite3.connect(
            str(self._db_path),
            timeout=self._busy_ms / 1000,
            isolation_level=None,
            uri=False,
        )
        try:
            self._configure(conn)
            self._quick_check(conn)
            self._prepare_schema(conn)
        except BaseException:
            conn.close()
            raise
        return conn

    def _revalidate(self) -> None:
        """Ripete i controlli di percorso e identita' al momento dell'apertura."""
        if compute_repository_identity(self._root_request) != self._identity:
            raise RepositoryIdentityMismatchError(
                "l'identita' del repository e' cambiata"
            )
        if _validate_database_path(self._db_request, self._root) != self._db_path:
            raise ConfigurationError("il percorso del database e' cambiato")

    def _ensure_database_file(self) -> None:
        flags = (
            os.O_CREAT
            | os.O_EXCL
            | os.O_WRONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_BINARY", 0)
        )
        try:
            descriptor = os.open(self._db_path, flags, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(descriptor)
        _check_database_file_type(self._db_path)
        _check_journal_file(self._db_path)

    def _configure(self, conn: sqlite3.Connection) -> None:
        conn.execute(f"PRAGMA busy_timeout = {self._busy_ms}")
        conn.execute("PRAGMA trusted_schema = OFF")
        conn.execute("PRAGMA foreign_keys = ON")
        journal = conn.execute("PRAGMA journal_mode = DELETE").fetchone()
        conn.execute("PRAGMA synchronous = FULL")
        expected = {
            "busy_timeout": self._busy_ms,
            "trusted_schema": 0,
            "foreign_keys": 1,
            "synchronous": 2,
        }
        for name, value in expected.items():
            if _pragma_value(conn, name) != value:
                raise StateStoreError(f"impostazione {name} non applicata")
        if journal is None or str(journal[0]).lower() != "delete":
            raise StateStoreError("journal_mode DELETE non applicato")

    def _quick_check(self, conn: sqlite3.Connection) -> None:
        rows = conn.execute("PRAGMA quick_check").fetchall()
        if rows != [("ok",)]:
            raise CorruptedStateStoreError(
                f"quick_check non superato ({len(rows)} segnalazioni)"
            )

    def _is_empty(self, conn: sqlite3.Connection) -> bool:
        objects = conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
        return (
            _pragma_value(conn, "application_id") == 0
            and _pragma_value(conn, "user_version") == 0
            and objects is not None
            and objects[0] == 0
        )

    def _prepare_schema(self, conn: sqlite3.Connection) -> None:
        if self._is_empty(conn):
            conn.execute("BEGIN IMMEDIATE")
            try:
                # Un altro processo puo' aver inizializzato il database nel frattempo.
                if self._is_empty(conn):
                    self._create_schema(conn)
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        self._validate_schema(conn)

    def _create_schema(self, conn: sqlite3.Connection) -> None:
        conn.execute(f"PRAGMA application_id = {APPLICATION_ID}")
        for statement in _SCHEMA_V1:
            conn.execute(statement)
        conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?)",
            ("repository_identity", self._identity),
        )
        conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?)",
            ("created_at", datetime.now(UTC).isoformat()),
        )
        conn.execute(f"PRAGMA user_version = {SCHEMA_USER_VERSION}")

    def _validate_schema(self, conn: sqlite3.Connection) -> None:
        if _pragma_value(conn, "application_id") != APPLICATION_ID:
            raise UnsupportedSchemaError("application_id del database non riconosciuto")
        version = _pragma_value(conn, "user_version")
        if version != SCHEMA_USER_VERSION:
            raise UnsupportedSchemaError(
                f"versione dello schema non supportata ({version})"
            )
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        missing = REQUIRED_TABLES - tables
        if missing:
            raise CorruptedStateStoreError(f"tabelle mancanti ({len(missing)})")
        if _describe_schema(conn) != _expected_schema():
            raise CorruptedStateStoreError(
                "struttura dello schema non conforme alla v1"
            )
        row = conn.execute(
            "SELECT value FROM meta WHERE key = ?", ("repository_identity",)
        ).fetchone()
        if row is None or not isinstance(row[0], str):
            raise CorruptedStateStoreError("identita' del repository mancante")
        if row[0] != self._identity:
            raise RepositoryIdentityMismatchError(
                "l'identita' del repository non coincide con quella del database"
            )
