"""Produttore delle prove di assenza ed esclusione per il confronto (F005, 3E).

``collect_change_evidence`` individua i percorsi presenti nello snapshot
precedente e assenti da quello corrente e li verifica uno a uno sul filesystem
con soli controlli ``lstat`` e valutazioni di ``FileAccessPolicy`` (nessun file
viene aperto o letto e nessun file viene modificato). Il risultato alimenta
``compare_snapshots``:

* ``verified_absent``: il percorso non esiste (``FileNotFoundError`` con tutti
  gli antenati verificati, oppure un antenato non e' piu' una directory) e la
  policy conferma ``not_found``;
* ``exclusions``: il percorso esiste ma la policy lo nega con un codice F004
  che non e' un fallimento (mai ``permission_denied``, ``io_error``,
  ``not_found``, ``not_a_directory``, ``invalid_path``, ``invalid_metadata``).

Ogni incertezza (permessi, errori di I/O, radice non verificabile, file che
esiste ed e' idoneo ma manca dallo snapshot corrente, link non risolvibili)
solleva ``IncompleteSnapshotError`` senza restituire prove parziali; i messaggi
non contengono percorsi. Limiti residui (V1): le verifiche sono per singolo
percorso e non atomiche (finestre TOCTOU tra ``lstat``, valutazione della
policy e confronto); un file diventato binario nel contenuto non e'
riconoscibile senza leggerlo e fallisce chiuso; reparse point Windows diversi
da symlink e junction non sono distinguibili.
"""

import os
import stat
import unicodedata
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType

from monthasdevmind.knowledge.changes import (
    IncompleteSnapshotError,
    PolicyFingerprintMismatchError,
    VerificationMode,
    normalize_relative_path,
)
from monthasdevmind.knowledge.models import FileMetadata
from monthasdevmind.knowledge.policy import (
    ConfigurationError,
    FileAccessPolicy,
    ReasonCode,
)
from monthasdevmind.knowledge.policy_fingerprint import policy_fingerprint
from monthasdevmind.knowledge.snapshot import RepositorySnapshot

# Codici F004 che indicano un fallimento di verifica, mai un'esclusione (Q3, Q9).
_FAILURE_REASONS = frozenset(
    {
        ReasonCode.PERMISSION_DENIED.value,
        ReasonCode.IO_ERROR.value,
        ReasonCode.NOT_FOUND.value,
        ReasonCode.NOT_A_DIRECTORY.value,
        ReasonCode.INVALID_PATH.value,
        ReasonCode.INVALID_METADATA.value,
    }
)


class _Unverifiable(Exception):
    """Stato di un candidato non verificabile; ``category`` non contiene percorsi."""

    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


@dataclass(frozen=True, slots=True)
class ChangeEvidence:
    """Prove verificate per ``compare_snapshots`` (insiemi disgiunti e ordinati)."""

    verified_absent: frozenset[str]
    exclusions: Mapping[str, str]

    def __post_init__(self) -> None:
        object.__setattr__(self, "verified_absent", frozenset(self.verified_absent))
        ordered = dict(sorted(dict(self.exclusions).items()))
        object.__setattr__(self, "exclusions", MappingProxyType(ordered))
        if self.verified_absent.intersection(self.exclusions):
            raise ValueError("prove di assenza ed esclusione sovrapposte")


def _normalize_reason(reason: str) -> str:
    if reason == ReasonCode.ALLOWED.value or reason in _FAILURE_REASONS:
        raise _Unverifiable("failure_reason")
    try:
        return ReasonCode(reason).value
    except ValueError:
        return ReasonCode.USER_RULE.value


def _require_candidate_path(path: str) -> None:
    if normalize_relative_path(path) != path:
        raise ValueError("percorso dello snapshot non canonico")
    if unicodedata.normalize("NFC", path) != path:
        # Nome valido sul filesystem (es. NFD su macOS) ma non verificabile
        # senza normalizzare: fail-closed, senza includere il percorso.
        raise IncompleteSnapshotError(
            "percorso non NFC nello snapshot precedente: prove non verificabili"
        )


def _lstat(path: Path) -> tuple[os.stat_result | None, str | None]:
    """``lstat`` che restituisce solo il nome dell'errore, mai l'eccezione.

    Le eccezioni originali contengono ``filename`` (percorso assoluto): non
    vengono ne' concatenate (``__cause__``) ne' lasciate come ``__context__``.
    """
    try:
        return os.lstat(path), None
    except FileNotFoundError:
        return None, "FileNotFoundError"
    except NotADirectoryError:
        return None, "NotADirectoryError"
    except OSError as exc:
        return None, type(exc).__name__


def _walk(root: Path, parts: tuple[str, ...]) -> str:
    """Esamina i componenti con ``lstat`` senza seguire i link.

    Restituisce ``missing``, ``ancestor_not_directory``, ``link`` o ``present``.
    """
    current = root
    last = len(parts) - 1
    for index, part in enumerate(parts):
        current = current / part
        info, error = _lstat(current)
        if error == "FileNotFoundError":
            return "missing"
        if error == "NotADirectoryError":
            return "ancestor_not_directory"
        if info is None:
            raise _Unverifiable(f"lstat:{error}")
        mode = info.st_mode
        if stat.S_ISLNK(mode) or os.path.isjunction(current):
            return "link"
        if index < last and not stat.S_ISDIR(mode):
            return "ancestor_not_directory"
    return "present"


def _exclusion_for_existing(
    policy: FileAccessPolicy, absolute: Path, relative: str, state: str
) -> str:
    decision = policy.evaluate_path(absolute)
    if decision.allowed and state == "present":
        info, error = _lstat(absolute)
        if info is None:
            raise _Unverifiable(f"lstat:{error}")
        metadata = FileMetadata(
            absolute_path=absolute,
            relative_path=Path(relative),
            extension=absolute.suffix.lower(),
            size_bytes=info.st_size,
            last_modified=datetime.fromtimestamp(info.st_mtime, tz=UTC),
        )
        decision = policy.evaluate_metadata(metadata)
    if decision.allowed:
        # Esiste ed e' idoneo ma manca dallo snapshot corrente: incoerente.
        raise _Unverifiable("eligible_but_missing")
    return _normalize_reason(str(decision.reason_code))


def _verify_candidate(
    root: Path, policy: FileAccessPolicy, relative: str
) -> str | None:
    """Restituisce ``None`` per assenza verificata o il codice di esclusione."""
    absolute = root.joinpath(*relative.split("/"))
    state = _walk(root, tuple(relative.split("/")))
    if state == "ancestor_not_directory":
        return None
    if state == "missing":
        decision = policy.evaluate_path(absolute)
        if str(decision.reason_code) == ReasonCode.NOT_FOUND.value:
            return None
        raise _Unverifiable("missing_not_confirmed")
    return _exclusion_for_existing(policy, absolute, relative, state)


def _check_root(root: Path) -> Path:
    error: str | None = None
    resolved: Path | None = None
    try:
        if stat.S_ISDIR(os.stat(root).st_mode):
            resolved = root.resolve()
    except OSError as exc:
        error = type(exc).__name__
    # Sollevata fuori dal blocco except: nessun __cause__/__context__ con percorsi.
    if error is not None:
        raise IncompleteSnapshotError(
            f"radice del repository non verificabile ({error})"
        )
    if resolved is None:
        raise IncompleteSnapshotError("la radice del repository non e' una directory")
    return resolved


def collect_change_evidence(
    previous: RepositorySnapshot | None,
    current: RepositorySnapshot,
    policy: FileAccessPolicy,
) -> ChangeEvidence:
    """Produce le prove per ``compare_snapshots(previous, current, ...)``.

    Raises:
        TypeError: argomenti di tipo non valido.
        ValueError: percorso dello snapshot non canonico o modalita' non V1.
            Un percorso non NFC e' invece ``IncompleteSnapshotError``.
        ConfigurationError: la radice della policy non e' assoluta.
        PolicyFingerprintMismatchError: la policy non coincide con quella degli
            snapshot.
        IncompleteSnapshotError: almeno un candidato non e' verificabile.
    """
    if previous is not None and not isinstance(previous, RepositorySnapshot):
        raise TypeError("previous deve essere None o un RepositorySnapshot")
    if not isinstance(current, RepositorySnapshot):
        raise TypeError("current deve essere un RepositorySnapshot")
    if not isinstance(policy, FileAccessPolicy):
        raise TypeError("policy deve essere un FileAccessPolicy")
    root = policy.config.root
    if not root.is_absolute():
        raise ConfigurationError("la root del repository deve essere assoluta")
    if previous is None:
        return ChangeEvidence(frozenset(), {})

    for snapshot in (previous, current):
        if snapshot.verification is not VerificationMode.VERIFY_ALL:
            raise ValueError("in V1 e' supportata solo la modalita' VERIFY_ALL")
    fingerprint = policy_fingerprint(policy)
    if not previous.policy_fingerprint == current.policy_fingerprint == fingerprint:
        raise PolicyFingerprintMismatchError(
            "la policy non coincide con quella degli snapshot"
        )

    current_paths = {item.relative_path for item in current.files}
    candidates = sorted(
        item.relative_path
        for item in previous.files
        if item.relative_path not in current_paths
    )
    for path in candidates:
        _require_candidate_path(path)
    if not candidates:
        return ChangeEvidence(frozenset(), {})

    resolved_root = _check_root(root)
    absent: set[str] = set()
    excluded: dict[str, str] = {}
    failures: Counter[str] = Counter()
    first_cause: _Unverifiable | None = None
    for path in candidates:
        try:
            reason = _verify_candidate(root, policy, path)
        except _Unverifiable as exc:
            failures[exc.category.split(":", 1)[0]] += 1
            first_cause = first_cause or exc
            continue
        if reason is None:
            absent.add(path)
        else:
            excluded[path] = reason

    if _check_root(root) != resolved_root:
        raise IncompleteSnapshotError("radice cambiata durante la verifica")
    if failures:
        summary = ", ".join(f"{name}={failures[name]}" for name in sorted(failures))
        # La causa e' un _Unverifiable con sola categoria (nessun percorso).
        raise IncompleteSnapshotError(
            f"candidati non verificabili: {summary}"
        ) from first_cause
    return ChangeEvidence(frozenset(absent), excluded)
