"""Streaming binario protetto in sola lettura (F005, contratto C4).

Il modulo riusa i controlli di sicurezza F004 (``FileAccessPolicy``, verifica
del file effettivamente aperto in ``reader``) senza introdurre un meccanismo
alternativo. Non c'e' fallback al reader legacy: la policy e' obbligatoria.

Limiti noti (TOCTOU): tra la verifica e la lettura il contenuto puo' cambiare;
``ProtectedBinaryFile.is_unchanged`` rileva solo variazioni dei metadati
dell'handle e non garantisce l'integrita' del contenuto. Hard link e reparse
point Windows restano soggetti ai limiti documentati in F004. Se la
piattaforma non permette di verificare il percorso dell'handle l'accesso e'
negato (fail closed).
"""

import os
import stat
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from monthasdevmind.knowledge import reader as _reader
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    FileAccessPolicy,
    PolicyDecision,
    ReasonCode,
)

DEFAULT_CHUNK_SIZE = 65_536

_CONSTRUCTION_KEY = object()


@dataclass(frozen=True, slots=True)
class OpenedFileInfo:
    """Metadati dell'handle rilevati con ``fstat`` dopo le verifiche."""

    size_bytes: int
    mtime_ns: int
    device: int | None
    inode: int | None


def _info_from_stat(result: os.stat_result) -> OpenedFileInfo:
    return OpenedFileInfo(
        size_bytes=result.st_size,
        mtime_ns=result.st_mtime_ns,
        device=result.st_dev or None,
        inode=result.st_ino or None,
    )


def _deny(reason: ReasonCode, detail: str = "") -> AccessDeniedError:
    return AccessDeniedError(PolicyDecision(False, reason, detail))


class ProtectedBinaryFile:
    """File aperto in sola lettura e gia' verificato dalla policy.

    Non e' costruibile dai chiamanti: si ottiene da ``open_protected_binary``.
    Non espone descrittore o file grezzo, non permette scritture ne' seek.
    """

    __slots__ = (
        "_closed",
        "_consumed",
        "_fd",
        "_handle",
        "_info",
        "_limit",
        "_pending",
        "_policy",
        "_probe_bytes",
    )

    def __init__(
        self,
        key: object,
        handle: BinaryIO,
        fd: int,
        policy: FileAccessPolicy,
        info: OpenedFileInfo,
        head: bytes,
    ) -> None:
        if key is not _CONSTRUCTION_KEY:
            raise TypeError(
                "ProtectedBinaryFile si ottiene solo da open_protected_binary"
            )
        self._handle = handle
        self._fd = fd
        self._policy = policy
        self._info = info
        self._limit = policy.config.max_file_size_bytes
        self._probe_bytes = policy.config.binary_probe_bytes
        self._pending = head
        self._consumed = len(head)
        self._closed = False

    @property
    def info(self) -> OpenedFileInfo:
        """Metadati rilevati all'apertura, dopo le verifiche."""
        return self._info

    def read(self, size: int = DEFAULT_CHUNK_SIZE) -> bytes:
        """Legge al massimo ``size`` byte; ``b""`` a fine file.

        Raises:
            TypeError: ``size`` non e' un intero.
            ValueError: ``size`` negativo o handle chiuso.
            AccessDeniedError: superato il limite o rilevato contenuto binario.
        """
        if isinstance(size, bool) or not isinstance(size, int):
            raise TypeError("size deve essere int")
        if size < 0:
            raise ValueError("size deve essere >= 0")
        if self._closed:
            raise ValueError("operazione su handle chiuso")
        if size == 0:
            return b""

        served = self._pending[:size]
        self._pending = self._pending[size:]
        missing = size - len(served)
        if missing == 0:
            return served

        # Si legge al piu' un byte oltre il limite per rilevare la crescita.
        allowance = self._limit + 1 - self._consumed
        chunk = self._handle.read(min(missing, allowance)) if allowance > 0 else b""
        self._consumed += len(chunk)
        if self._consumed > self._limit:
            raise _deny(ReasonCode.TOO_LARGE, f"> {self._limit} byte")
        if b"\x00" in chunk:
            raise _deny(ReasonCode.BINARY_CONTENT, "byte NUL")
        return served + chunk

    def iter_chunks(self, chunk_size: int = DEFAULT_CHUNK_SIZE) -> Iterator[bytes]:
        """Itera sui chunk fino a fine file.

        Raises:
            TypeError: ``chunk_size`` non e' un intero.
            ValueError: ``chunk_size`` non positivo o handle chiuso.
        """
        if isinstance(chunk_size, bool) or not isinstance(chunk_size, int):
            raise TypeError("chunk_size deve essere int")
        if chunk_size <= 0:
            raise ValueError("chunk_size deve essere > 0")
        if self._closed:
            raise ValueError("operazione su handle chiuso")
        return self._chunks(chunk_size)

    def _chunks(self, chunk_size: int) -> Iterator[bytes]:
        while chunk := self.read(chunk_size):
            yield chunk

    def is_unchanged(self) -> bool:
        """Confronta i metadati attuali dell'handle con quelli all'apertura.

        Restituisce False se la verifica non e' possibile (fail closed).

        Raises:
            ValueError: handle chiuso.
        """
        if self._closed:
            raise ValueError("operazione su handle chiuso")
        try:
            return _info_from_stat(os.fstat(self._fd)) == self._info
        except OSError:
            return False

    def _close(self) -> None:
        if not self._closed:
            self._closed = True
            self._pending = b""
            self._handle.close()


def open_protected_binary(
    path: Path, policy: FileAccessPolicy
) -> AbstractContextManager[ProtectedBinaryFile]:
    """Apre ``path`` in sola lettura applicando i controlli F004.

    Gli argomenti sono validati subito; l'apertura e le verifiche avvengono
    all'ingresso nel contesto e l'handle e' chiuso all'uscita, anche in caso
    di eccezione.

    Raises:
        TypeError: ``path`` non e' un ``Path`` o ``policy`` non e' una
            ``FileAccessPolicy`` (nessun fallback senza policy).
        AccessDeniedError: accesso negato dalla policy o non verificabile
            (all'ingresso nel contesto).
        OSError: errori del filesystem, propagati invariati.
    """
    if not isinstance(path, Path):
        raise TypeError("path deve essere un Path")
    if not isinstance(policy, FileAccessPolicy):
        raise TypeError("policy deve essere una FileAccessPolicy")
    return _open_context(path, policy)


@contextmanager
def _open_context(
    path: Path, policy: FileAccessPolicy
) -> Iterator[ProtectedBinaryFile]:
    decision = policy.evaluate_path(path)
    if not decision.allowed:
        raise AccessDeniedError(decision)

    config = policy.config
    if path.suffix.casefold() in config.binary_extensions:
        raise _deny(ReasonCode.BINARY_EXTENSION)

    limit = config.max_file_size_bytes
    fd = os.open(path, _reader._OPEN_FLAGS)
    try:
        handle = os.fdopen(fd, "rb")
    except BaseException:
        # Se fdopen fallisce il descrittore non e' ancora posseduto da un file.
        os.close(fd)
        raise
    try:
        # Si verifica l'oggetto aperto: il percorso reale dell'handle e'
        # rivalutato dalla policy (stesso meccanismo di ContentReader).
        actual = _reader._opened_path(fd)
        if actual is None:
            raise _deny(
                ReasonCode.IO_ERROR, "percorso del file aperto non verificabile"
            )
        verdict = policy.evaluate_opened(path, actual)
        if not verdict.allowed:
            raise AccessDeniedError(verdict)
        if actual.suffix.casefold() in config.binary_extensions:
            raise _deny(ReasonCode.BINARY_EXTENSION)

        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode):
            raise _deny(ReasonCode.NOT_REGULAR_FILE)
        if opened.st_size > limit:
            raise _deny(ReasonCode.TOO_LARGE, f"{opened.st_size} > {limit} byte")

        head = handle.read(min(config.binary_probe_bytes, limit + 1))
        if len(head) > limit:
            raise _deny(ReasonCode.TOO_LARGE, f"> {limit} byte")
        probe = policy.evaluate_probe(head)
        if not probe.allowed:
            raise AccessDeniedError(probe)

        protected = ProtectedBinaryFile(
            _CONSTRUCTION_KEY, handle, fd, policy, _info_from_stat(opened), head
        )
    except BaseException:
        handle.close()
        raise
    try:
        yield protected
    finally:
        protected._close()
