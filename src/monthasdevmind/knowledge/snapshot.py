"""Snapshot immutabile del repository e sua raccolta (F005, Fase 3C).

``collect_snapshot`` usa ``RepositoryScanner`` e ``FileAccessPolicy`` per
individuare i file idonei e ``fingerprint_file`` per calcolarne l'impronta
SHA-256: nessun file negato dalla policy viene mai hashato e il reader legacy
non e' mai usato. Uno snapshot incompleto non esiste come oggetto: la raccolta
solleva ``IncompleteSnapshotError`` (con exception chaining e messaggi privi di
percorsi) e non tocca alcun baseline.

Limiti residui (V1): lo snapshot e' coerente per singolo file, non atomico
sull'intero repository (nessuna seconda scansione). Restano possibili finestre
TOCTOU tra scansione, apertura e hash, i file creati o sostituiti dopo il
proprio passaggio non sono rilevati, e hard link e reparse point Windows non
sono distinguibili. ``snapshot_id`` include ``mtime_ns`` (un ``touch`` lo
cambia); il rilevamento dei cambiamenti di contenuto resta basato su SHA-256.
"""

import hashlib
import json
import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

from monthasdevmind.knowledge.changes import (
    SCHEMA_VERSION,
    FileFingerprint,
    IncompleteSnapshotError,
    VerificationMode,
)
from monthasdevmind.knowledge.hashing import fingerprint_file
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    ConfigurationError,
    FileAccessPolicy,
    ReasonCode,
)
from monthasdevmind.knowledge.policy_fingerprint import policy_fingerprint
from monthasdevmind.knowledge.scanner import RepositoryScanner

MAX_HASH_ATTEMPTS = 3
SNAPSHOT_ID_PREFIX = "s1:"

_SNAPSHOT_ID = re.compile(r"s1:[0-9a-f]{64}")
_POLICY_FINGERPRINT = re.compile(r"p1:[0-9a-f]{64}")

# Denial dello scanner che rendono lo snapshot incompleto (A1, Q3, Q9).
_FAILURE_CODES = frozenset(
    {
        ReasonCode.PERMISSION_DENIED,
        ReasonCode.IO_ERROR,
        ReasonCode.NOT_FOUND,
        ReasonCode.NOT_A_DIRECTORY,
        ReasonCode.INVALID_PATH,
        ReasonCode.INVALID_METADATA,
    }
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _canonical_json(payload: object) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _compute_snapshot_id(
    schema_version: int,
    policy_fp: str,
    verification: VerificationMode,
    files: tuple[FileFingerprint, ...],
) -> str:
    payload = {
        "schema_version": schema_version,
        "policy_fingerprint": policy_fp,
        "verification": verification.value,
        "files": [item.to_dict() for item in files],
    }
    digest = hashlib.sha256(_canonical_json(payload).encode("ascii")).hexdigest()
    return SNAPSHOT_ID_PREFIX + digest


def _coerce_verification(value: object) -> VerificationMode:
    if isinstance(value, VerificationMode):
        mode = value
    elif isinstance(value, str):
        try:
            mode = VerificationMode(value)
        except ValueError:
            raise ValueError("verification non valida") from None
    else:
        raise TypeError("verification deve essere un VerificationMode")
    if mode is not VerificationMode.VERIFY_ALL:
        raise ValueError("in V1 e' supportata solo la modalita' VERIFY_ALL")
    return mode


def _aware_utc(value: object) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError("collected_at deve essere un datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("collected_at deve avere un fuso orario")
    return value.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class RepositorySnapshot:
    """Stato verificato del repository a un istante, senza contenuti di file."""

    snapshot_id: str
    policy_fingerprint: str
    verification: VerificationMode
    collected_at: datetime
    files: tuple[FileFingerprint, ...]
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if isinstance(self.schema_version, bool) or not isinstance(
            self.schema_version, int
        ):
            raise TypeError("schema_version deve essere int")
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("schema_version non supportata")

        if not isinstance(self.policy_fingerprint, str):
            raise TypeError("policy_fingerprint deve essere str")
        if not _POLICY_FINGERPRINT.fullmatch(self.policy_fingerprint):
            raise ValueError("policy_fingerprint non valido")

        object.__setattr__(
            self, "verification", _coerce_verification(self.verification)
        )
        object.__setattr__(self, "collected_at", _aware_utc(self.collected_at))

        if isinstance(self.files, (str, bytes)) or not isinstance(self.files, Iterable):
            raise TypeError("files deve essere una collezione di FileFingerprint")
        files = tuple(self.files)
        if not all(isinstance(item, FileFingerprint) for item in files):
            raise TypeError("files deve contenere solo FileFingerprint")
        paths = [item.relative_path for item in files]
        if any(a >= b for a, b in pairwise(paths)):
            raise ValueError(
                "files deve essere ordinato per percorso e senza duplicati"
            )
        object.__setattr__(self, "files", files)

        if not isinstance(self.snapshot_id, str):
            raise TypeError("snapshot_id deve essere str")
        if not _SNAPSHOT_ID.fullmatch(self.snapshot_id):
            raise ValueError("snapshot_id non valido")
        expected = _compute_snapshot_id(
            self.schema_version, self.policy_fingerprint, self.verification, files
        )
        if self.snapshot_id != expected:
            raise ValueError("snapshot_id incoerente con il contenuto")

    @classmethod
    def build(
        cls,
        *,
        files: Iterable[FileFingerprint],
        policy_fingerprint: str,
        verification: VerificationMode = VerificationMode.VERIFY_ALL,
        collected_at: datetime,
    ) -> "RepositorySnapshot":
        """Ordina i file e calcola ``snapshot_id`` (indipendente da collected_at)."""
        mode = _coerce_verification(verification)
        if isinstance(files, (str, bytes)) or not isinstance(files, Iterable):
            raise TypeError("files deve essere una collezione di FileFingerprint")
        items = tuple(files)
        if not all(isinstance(item, FileFingerprint) for item in items):
            raise TypeError("files deve contenere solo FileFingerprint")
        ordered = tuple(sorted(items, key=lambda item: item.relative_path))
        if not isinstance(policy_fingerprint, str):
            raise TypeError("policy_fingerprint deve essere str")
        snapshot_id = _compute_snapshot_id(
            SCHEMA_VERSION, policy_fingerprint, mode, ordered
        )
        return cls(
            snapshot_id=snapshot_id,
            policy_fingerprint=policy_fingerprint,
            verification=mode,
            collected_at=collected_at,
            files=ordered,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "snapshot_id": self.snapshot_id,
            "policy_fingerprint": self.policy_fingerprint,
            "verification": self.verification.value,
            "collected_at": self.collected_at.isoformat(),
            "files": [item.to_dict() for item in self.files],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RepositorySnapshot":
        collected_at = data["collected_at"]
        if not isinstance(collected_at, str):
            raise TypeError("collected_at deve essere str")
        return cls(
            snapshot_id=data["snapshot_id"],
            policy_fingerprint=data["policy_fingerprint"],
            verification=data["verification"],
            collected_at=datetime.fromisoformat(collected_at),
            files=tuple(FileFingerprint.from_dict(item) for item in data["files"]),
            schema_version=data["schema_version"],
        )


def _failure_summary(counts: dict[str, int]) -> str:
    return ", ".join(f"{code}={counts[code]}" for code in sorted(counts))


def _fingerprint_with_retry(
    path: Path,
    policy: FileAccessPolicy,
    fingerprinter: Callable[[Path, FileAccessPolicy], FileFingerprint],
    max_attempts: int,
) -> FileFingerprint:
    """Ritenta solo l'instabilita' del file (A2): niente attesa, max_attempts totali."""
    last_error: IncompleteSnapshotError | None = None
    for _ in range(max_attempts):
        failure: str | None = None
        try:
            result = fingerprinter(path, policy)
        except IncompleteSnapshotError as exc:
            last_error = exc
            continue
        except AccessDeniedError as exc:
            failure = f"accesso negato durante la raccolta ({exc.__class__.__name__})"
        except OSError as exc:
            failure = f"errore di I/O durante la raccolta ({exc.__class__.__name__})"
        except ValueError:
            failure = "percorso non valido o fuori dalla radice durante la raccolta"
        if failure is not None:
            # Sollevata fuori dall'except: nessun __cause__/__context__ con path.
            raise IncompleteSnapshotError(failure)
        if not isinstance(result, FileFingerprint):
            raise TypeError("fingerprinter deve restituire un FileFingerprint")
        return result
    raise IncompleteSnapshotError(
        f"file instabile dopo {max_attempts} tentativi"
    ) from last_error


def collect_snapshot(
    policy: FileAccessPolicy,
    *,
    verification: VerificationMode = VerificationMode.VERIFY_ALL,
    clock: Callable[[], datetime] = _utc_now,
    max_attempts: int = MAX_HASH_ATTEMPTS,
    fingerprinter: Callable[[Path, FileAccessPolicy], FileFingerprint] = (
        fingerprint_file
    ),
) -> RepositorySnapshot:
    """Raccoglie lo snapshot del repository autorizzato da ``policy``.

    Raises:
        TypeError: argomenti di tipo non valido.
        NotImplementedError: ``verification`` e' ``OPTIMIZED`` (non in V1).
        ValueError: ``max_attempts`` fuori dall'intervallo 1..MAX_HASH_ATTEMPTS.
        ConfigurationError: ``policy.config.root`` non e' assoluta.
        IncompleteSnapshotError: la raccolta non e' completa o verificabile.
    """
    if not isinstance(policy, FileAccessPolicy):
        raise TypeError("policy deve essere un FileAccessPolicy")
    if not isinstance(verification, VerificationMode):
        raise TypeError("verification deve essere un VerificationMode")
    if verification is VerificationMode.OPTIMIZED:
        raise NotImplementedError("OPTIMIZED non e' supportata in F005 V1")
    if isinstance(max_attempts, bool) or not isinstance(max_attempts, int):
        raise TypeError("max_attempts deve essere int")
    if not 1 <= max_attempts <= MAX_HASH_ATTEMPTS:
        raise ValueError(f"max_attempts deve essere tra 1 e {MAX_HASH_ATTEMPTS}")
    root = policy.config.root
    if not root.is_absolute():
        raise ConfigurationError("la root del repository deve essere assoluta")

    collected_at = clock()
    fingerprint = policy_fingerprint(policy)

    scan_failure: str | None = None
    try:
        resolved_root = root.resolve()
        scanner = RepositoryScanner(str(root), policy)
        metadata = scanner.scan_with_metadata()
    except ValueError:
        scan_failure = "scansione del repository non riuscita"
    except OSError as exc:
        scan_failure = f"errore di I/O durante la scansione ({exc.__class__.__name__})"
    if scan_failure is not None:
        raise IncompleteSnapshotError(scan_failure)

    failures: dict[str, int] = {}
    for _path, decision in scanner.denials:
        if decision.reason_code in _FAILURE_CODES:
            code = str(decision.reason_code)
            failures[code] = failures.get(code, 0) + 1
    if failures:
        raise IncompleteSnapshotError(
            f"elementi non verificabili: {_failure_summary(failures)}"
        )

    fingerprints = [
        _fingerprint_with_retry(
            root / item.relative_path, policy, fingerprinter, max_attempts
        )
        for item in sorted(metadata, key=lambda m: m.relative_path.as_posix())
    ]

    paths = [item.relative_path for item in fingerprints]
    if len(set(paths)) != len(paths):
        raise IncompleteSnapshotError("percorsi duplicati nello snapshot")
    if not policy.config.case_sensitive:
        keys = {unicodedata.normalize("NFC", path).casefold() for path in paths}
        if len(keys) != len(paths):
            raise IncompleteSnapshotError(
                "collisione di percorsi (NFC + casefold) nello snapshot"
            )

    final_failure: str | None = None
    try:
        root_changed = root.resolve() != resolved_root
    except OSError as exc:
        final_failure = (
            f"errore di I/O durante la verifica finale ({exc.__class__.__name__})"
        )
    if final_failure is not None:
        raise IncompleteSnapshotError(final_failure)
    if root_changed or policy_fingerprint(policy) != fingerprint:
        raise IncompleteSnapshotError(
            "configurazione o radice cambiate durante la raccolta"
        )

    return RepositorySnapshot.build(
        files=fingerprints,
        policy_fingerprint=fingerprint,
        verification=verification,
        collected_at=collected_at,
    )
