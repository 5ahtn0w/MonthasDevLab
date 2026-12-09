"""Hash SHA-256 in streaming dei file del repository (F005).

Ogni accesso ai file passa da ``open_protected_binary``: nessun fallback al
reader legacy e nessun controllo di sicurezza duplicato. Il contenuto non e'
mai caricato per intero in memoria, persistito o registrato.

Stabilita': ``is_unchanged()`` e la corrispondenza tra byte letti e dimensione
rilevata all'apertura individuano modifiche concorrenti evidenti. L'uguaglianza
dei metadati NON prova l'uguaglianza del contenuto (limite TOCTOU residuo: una
modifica che ripristina dimensione e mtime puo' non essere rilevata). Un file
instabile non e' mai dichiarato verificato: si solleva
``IncompleteSnapshotError``. I retry limitati (C3) non sono implementati qui:
numero e attesa sono ancora da approvare (A2) e spettano al chiamante.
"""

import hashlib
import os
from pathlib import Path

from monthasdevmind.knowledge.changes import FileFingerprint, IncompleteSnapshotError
from monthasdevmind.knowledge.policy import FileAccessPolicy
from monthasdevmind.knowledge.protected_io import (
    DEFAULT_CHUNK_SIZE,
    open_protected_binary,
)


def _relative_to_root(path: Path, root: Path) -> Path:
    try:
        return Path(os.path.abspath(path)).relative_to(root)
    except ValueError:
        raise ValueError("il percorso non e' sotto la radice della policy") from None


def fingerprint_file(
    path: Path,
    policy: FileAccessPolicy,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> FileFingerprint:
    """Calcola l'impronta SHA-256 del file, solo se autorizzato dalla policy.

    ``FileFingerprint.relative_path`` e' il percorso lessicale di ``path``
    rispetto alla radice della policy (senza risolvere i symlink).
    ``size_bytes`` e' il numero di byte effettivamente hashati e ``mtime_ns``
    proviene dall'handle verificato.

    Raises:
        TypeError: ``path``, ``policy`` o ``chunk_size`` di tipo non valido.
        ValueError: ``chunk_size`` non positivo o ``path`` fuori dalla radice.
        AccessDeniedError: accesso negato dalla policy (come in F004).
        OSError: errori del filesystem, propagati invariati.
        IncompleteSnapshotError: il file e' cambiato durante la lettura o non
            e' stato possibile verificarne la stabilita'.
    """
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int):
        raise TypeError("chunk_size deve essere int")
    if chunk_size <= 0:
        raise ValueError("chunk_size deve essere > 0")

    digest = hashlib.sha256()
    total = 0
    with open_protected_binary(path, policy) as handle:
        info = handle.info
        for chunk in handle.iter_chunks(chunk_size):
            digest.update(chunk)
            total += len(chunk)
        if total != info.size_bytes or not handle.is_unchanged():
            raise IncompleteSnapshotError("file instabile durante l'hash")

    relative = _relative_to_root(path, policy.config.root)
    return FileFingerprint(
        relative_path=relative,
        content_hash=digest.hexdigest(),
        size_bytes=total,
        mtime_ns=info.mtime_ns,
    )
