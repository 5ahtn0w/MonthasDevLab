"""Confronto deterministico tra snapshot del repository (F005, Fase 3D).

``compare_snapshots`` e' una funzione pura: non accede a filesystem, rete,
database, policy o orologio. Le prove di esclusione e di assenza sono dati gia'
raccolti dal chiamante (il produttore delle prove e' previsto dalla fase 3E) e
la funzione non puo' autenticarle. Un percorso presente solo nello snapshot
precedente e' ``deleted`` solo con una prova esplicita in ``verified_absent`` o
``newly_excluded`` solo con una prova in ``exclusions``; senza prova (o con
prove contraddittorie) solleva ``IncompleteSnapshotError`` (fail closed).
Nessuna cancellazione viene mai dedotta dall'assenza di un percorso nello
snapshot corrente. Nessun messaggio d'errore contiene percorsi.
"""

import unicodedata
from collections.abc import Mapping
from collections.abc import Set as AbstractSet

from monthasdevmind.knowledge.changes import (
    ChangeSet,
    ExcludedFile,
    IncompleteSnapshotError,
    PolicyFingerprintMismatchError,
    VerificationMode,
    normalize_relative_path,
)
from monthasdevmind.knowledge.policy import ReasonCode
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


def _require_canonical_path(path: object) -> str:
    if not isinstance(path, str):
        raise TypeError("i percorsi delle prove devono essere str")
    if (
        normalize_relative_path(path) != path
        or unicodedata.normalize("NFC", path) != path
    ):
        raise ValueError("percorso di una prova non normalizzato")
    return path


def _validate_absent(value: object) -> frozenset[str]:
    if value is None:
        return frozenset()
    if not isinstance(value, AbstractSet):
        raise TypeError("verified_absent deve essere un insieme di str")
    return frozenset(_require_canonical_path(path) for path in value)


def _normalize_reason(reason: object) -> str:
    if not isinstance(reason, str):
        raise TypeError("i motivi di esclusione devono essere str")
    if not reason.strip():
        raise ValueError("motivo di esclusione vuoto")
    if reason == ReasonCode.ALLOWED.value or reason in _FAILURE_REASONS:
        raise IncompleteSnapshotError(
            "prova di esclusione non valida: motivo di fallimento o di accesso consentito"
        )
    try:
        return ReasonCode(reason).value
    except ValueError:
        return ReasonCode.USER_RULE.value


def _validate_exclusions(value: object) -> dict[str, str]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise TypeError("exclusions deve essere un Mapping[str, str]")
    paths = [_require_canonical_path(path) for path in value]
    return {path: _normalize_reason(value[path]) for path in paths}


def compare_snapshots(
    previous: RepositorySnapshot | None,
    current: RepositorySnapshot,
    *,
    exclusions: Mapping[str, str] | None = None,
    verified_absent: AbstractSet[str] | None = None,
) -> ChangeSet:
    """Confronta due snapshot e restituisce il ``ChangeSet`` ordinato.

    Raises:
        TypeError: argomenti di tipo non valido.
        ValueError: percorsi delle prove non normalizzati, prove per percorsi
            sconosciuti allo snapshot precedente, prove con ``previous=None``,
            snapshot con schema o modalita' non supportati.
        PolicyFingerprintMismatchError: le policy dei due snapshot differiscono.
        IncompleteSnapshotError: prova mancante o contraddittoria (fail closed).
    """
    if not isinstance(current, RepositorySnapshot):
        raise TypeError("current deve essere un RepositorySnapshot")
    if previous is not None and not isinstance(previous, RepositorySnapshot):
        raise TypeError("previous deve essere None o un RepositorySnapshot")
    absent = _validate_absent(verified_absent)
    excluded = _validate_exclusions(exclusions)

    if current.verification is not VerificationMode.VERIFY_ALL:
        raise ValueError("in V1 e' supportata solo la modalita' VERIFY_ALL")

    if previous is None:
        if absent or excluded:
            raise ValueError("il bootstrap non accetta prove")
        return ChangeSet(
            added=(),
            modified=(),
            deleted=(),
            unchanged=(),
            snapshot_id=current.snapshot_id,
            previous_snapshot_id=None,
            verification_mode=current.verification,
        )

    if previous.verification is not VerificationMode.VERIFY_ALL:
        raise ValueError("in V1 e' supportata solo la modalita' VERIFY_ALL")
    if previous.schema_version != current.schema_version:
        raise ValueError("schema_version degli snapshot incompatibile")
    if previous.policy_fingerprint != current.policy_fingerprint:
        raise PolicyFingerprintMismatchError(
            "il fingerprint della policy differisce tra gli snapshot"
        )

    previous_files = {item.relative_path: item for item in previous.files}
    current_files = {item.relative_path: item for item in current.files}
    if len(previous_files) != len(previous.files) or len(current_files) != len(
        current.files
    ):
        raise ValueError("snapshot con percorsi duplicati")

    conflicting = absent.intersection(excluded)
    if conflicting:
        raise IncompleteSnapshotError(
            f"prove contraddittorie per {len(conflicting)} percorsi"
        )
    evidence_paths = absent.union(excluded)
    contradicted = evidence_paths.intersection(current_files)
    if contradicted:
        raise IncompleteSnapshotError(
            f"prove per {len(contradicted)} percorsi presenti nello snapshot corrente"
        )
    unknown = evidence_paths.difference(previous_files)
    if unknown:
        raise ValueError(
            f"prove per {len(unknown)} percorsi sconosciuti allo snapshot precedente"
        )

    candidates = set(previous_files).difference(current_files)
    missing = candidates.difference(evidence_paths)
    if missing:
        raise IncompleteSnapshotError(
            f"assenza non verificata per {len(missing)} percorsi"
        )

    added = []
    modified = []
    unchanged = []
    for path, item in current_files.items():
        before = previous_files.get(path)
        if before is None:
            added.append(path)
        elif before.content_hash != item.content_hash:
            modified.append(path)
        else:
            unchanged.append(path)

    return ChangeSet(
        added=added,
        modified=modified,
        deleted=sorted(absent),
        unchanged=unchanged,
        snapshot_id=current.snapshot_id,
        previous_snapshot_id=previous.snapshot_id,
        newly_excluded=tuple(
            ExcludedFile(relative_path=path, reason=reason)
            for path, reason in excluded.items()
        ),
        verification_mode=current.verification,
    )
