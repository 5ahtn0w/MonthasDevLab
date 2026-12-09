"""Modelli di dominio ed errori per il rilevamento dei cambiamenti (F005)."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePath
from typing import Any

SCHEMA_VERSION = 1

_SHA256_HEX = re.compile(r"[0-9a-f]{64}")
_WINDOWS_DRIVE = re.compile(r"[A-Za-z]:")


class VerificationMode(StrEnum):
    """Modalita' di verifica del contenuto (in V1 e' supportata solo VERIFY_ALL)."""

    VERIFY_ALL = "verify_all"
    OPTIMIZED = "optimized"


def _coerce_verification_mode(value: object) -> VerificationMode:
    if isinstance(value, VerificationMode):
        mode = value
    elif isinstance(value, str):
        try:
            mode = VerificationMode(value)
        except ValueError:
            raise ValueError("verification_mode non valida") from None
    else:
        raise TypeError("verification_mode deve essere un VerificationMode")
    if mode is not VerificationMode.VERIFY_ALL:
        raise ValueError("in V1 e' supportata solo la modalita' VERIFY_ALL")
    return mode


class ChangeDetectionError(Exception):
    """Errore base del rilevamento dei cambiamenti."""


class IncompleteSnapshotError(ChangeDetectionError):
    """Lo snapshot è incompleto o instabile; il baseline non va aggiornato."""


class PolicyFingerprintMismatchError(ChangeDetectionError):
    """Il fingerprint della policy non coincide con quello del baseline."""


class BaselineConflictError(ChangeDetectionError):
    """Il baseline è stato modificato da un aggiornamento concorrente."""


class RepositoryIdentityMismatchError(ChangeDetectionError):
    """L'identità del repository non coincide con quella del baseline."""


class StateStoreError(ChangeDetectionError):
    """Errore dell'archivio di stato."""


class CorruptedStateStoreError(StateStoreError):
    """L'archivio di stato è corrotto."""


class UnsupportedSchemaError(StateStoreError):
    """La versione dello schema dell'archivio non è supportata."""


class StateStoreBusyError(StateStoreError):
    """Il database è bloccato da un altro scrittore oltre il timeout."""


def normalize_relative_path(value: str | PurePath) -> str:
    """Restituisce il percorso relativo in forma POSIX, o solleva ValueError."""
    if isinstance(value, PurePath):
        text = value.as_posix()
    elif isinstance(value, str):
        text = value
    else:
        raise TypeError("relative_path deve essere str o PurePath")
    if not text:
        raise ValueError("relative_path non può essere vuoto")
    if "\\" in text or "\x00" in text:
        raise ValueError("relative_path contiene caratteri non validi")
    if text.startswith("/") or _WINDOWS_DRIVE.match(text):
        raise ValueError("relative_path deve essere relativo")
    if any(part in ("", ".", "..") for part in text.split("/")):
        raise ValueError("relative_path contiene segmenti non validi")
    return text


def _require_int(name: str, value: object, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} deve essere int")
    if value < minimum:
        raise ValueError(f"{name} deve essere >= {minimum}")
    return value


def _require_text(name: str, value: object) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} deve essere str")
    if not value.strip():
        raise ValueError(f"{name} non può essere vuoto")
    return value


@dataclass(frozen=True, slots=True)
class FileFingerprint:
    """Impronta di un file: SHA-256 autorevole, dimensione e mtime come suggerimenti."""

    relative_path: str
    content_hash: str
    size_bytes: int
    mtime_ns: int

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "relative_path", normalize_relative_path(self.relative_path)
        )
        if not isinstance(self.content_hash, str):
            raise TypeError("content_hash deve essere str")
        if not _SHA256_HEX.fullmatch(self.content_hash):
            raise ValueError("content_hash deve essere SHA-256 esadecimale minuscolo")
        _require_int("size_bytes", self.size_bytes)
        _require_int("mtime_ns", self.mtime_ns)

    def to_dict(self) -> dict[str, Any]:
        return {
            "relative_path": self.relative_path,
            "content_hash": self.content_hash,
            "size_bytes": self.size_bytes,
            "mtime_ns": self.mtime_ns,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FileFingerprint":
        return cls(
            relative_path=data["relative_path"],
            content_hash=data["content_hash"],
            size_bytes=data["size_bytes"],
            mtime_ns=data["mtime_ns"],
        )


@dataclass(frozen=True, slots=True)
class ExcludedFile:
    """File presente nel baseline ma non più idoneo (non è una cancellazione)."""

    relative_path: str
    reason: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "relative_path", normalize_relative_path(self.relative_path)
        )
        _require_text("reason", self.reason)

    def to_dict(self) -> dict[str, str]:
        return {"relative_path": self.relative_path, "reason": self.reason}


def _normalize_paths(name: str, values: Iterable[str | PurePath]) -> tuple[str, ...]:
    if isinstance(values, str | bytes):
        raise TypeError(f"{name} deve essere una collezione di percorsi")
    paths = [normalize_relative_path(value) for value in values]
    if len(set(paths)) != len(paths):
        raise ValueError(f"{name} contiene percorsi duplicati")
    return tuple(sorted(paths))


@dataclass(frozen=True, slots=True)
class ChangeSet:
    """Esito del confronto tra due snapshot, con percorsi POSIX ordinati.

    Al bootstrap (`previous_snapshot_id=None`) tutte le collezioni sono vuote.
    """

    added: tuple[str, ...]
    modified: tuple[str, ...]
    deleted: tuple[str, ...]
    unchanged: tuple[str, ...]
    snapshot_id: str
    previous_snapshot_id: str | None = None
    newly_excluded: tuple[ExcludedFile, ...] = ()
    verification_mode: VerificationMode = VerificationMode.VERIFY_ALL

    def __post_init__(self) -> None:
        mode = _coerce_verification_mode(self.verification_mode)
        categories = {
            "added": _normalize_paths("added", self.added),
            "modified": _normalize_paths("modified", self.modified),
            "deleted": _normalize_paths("deleted", self.deleted),
            "unchanged": _normalize_paths("unchanged", self.unchanged),
        }
        excluded = tuple(self.newly_excluded)
        if not all(isinstance(item, ExcludedFile) for item in excluded):
            raise TypeError("newly_excluded deve contenere ExcludedFile")
        excluded = tuple(sorted(excluded, key=lambda item: item.relative_path))
        excluded_paths = [item.relative_path for item in excluded]
        if len(set(excluded_paths)) != len(excluded_paths):
            raise ValueError("newly_excluded contiene percorsi duplicati")

        seen: set[str] = set()
        for name, paths in (*categories.items(), ("newly_excluded", excluded_paths)):
            overlap = seen.intersection(paths)
            if overlap:
                raise ValueError(f"categorie sovrapposte ({name}): {sorted(overlap)}")
            seen.update(paths)

        _require_text("snapshot_id", self.snapshot_id)
        if self.previous_snapshot_id is not None:
            _require_text("previous_snapshot_id", self.previous_snapshot_id)
        elif seen:
            raise ValueError("il bootstrap richiede collezioni vuote")

        for name, paths in categories.items():
            object.__setattr__(self, name, paths)
        object.__setattr__(self, "newly_excluded", excluded)
        object.__setattr__(self, "verification_mode", mode)

    @property
    def is_bootstrap(self) -> bool:
        return self.previous_snapshot_id is None

    @property
    def has_changes(self) -> bool:
        return bool(self.added or self.modified or self.deleted)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "snapshot_id": self.snapshot_id,
            "previous_snapshot_id": self.previous_snapshot_id,
            "added": list(self.added),
            "modified": list(self.modified),
            "deleted": list(self.deleted),
            "unchanged": list(self.unchanged),
            "newly_excluded": [item.to_dict() for item in self.newly_excluded],
            "verification_mode": self.verification_mode.value,
        }
