import os
import stat
from pathlib import Path

from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    FileAccessPolicy,
    PolicyDecision,
    ReasonCode,
)

_OPEN_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_BINARY", 0)
    | getattr(os, "O_CLOEXEC", 0)
    # Evita il blocco se un FIFO sostituisce il file dopo il controllo.
    | getattr(os, "O_NONBLOCK", 0)
)


def _opened_path(fd: int) -> Path | None:
    """Percorso reale dell'oggetto aperto, o None se non verificabile.

    Windows: ``GetFinalPathNameByHandleW`` (stdlib ``ctypes``). Linux:
    ``/proc/self/fd``. macOS: ``F_GETPATH``. Altrove, o in caso di errore,
    restituisce None e il chiamante nega l'accesso (fail closed).
    """
    try:
        if os.name == "nt":
            return _final_path_windows(fd)
        if os.path.isdir("/proc/self/fd"):
            return Path(os.readlink(f"/proc/self/fd/{fd}"))
        import fcntl

        get_path = getattr(fcntl, "F_GETPATH", None)
        if get_path is not None:
            raw = fcntl.fcntl(fd, get_path, b"\0" * 1024)
            return Path(os.fsdecode(raw.split(b"\0", 1)[0]))
    except (OSError, ValueError, ImportError, AttributeError):
        return None
    return None


def _final_path_windows(fd: int) -> Path | None:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    handle = msvcrt.get_osfhandle(fd)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_final_path = kernel32.GetFinalPathNameByHandleW
    get_final_path.argtypes = [
        wintypes.HANDLE,
        wintypes.LPWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    get_final_path.restype = wintypes.DWORD

    size = 512
    while True:
        buffer = ctypes.create_unicode_buffer(size)
        length = get_final_path(handle, buffer, size, 0)
        if length == 0:
            return None
        if length < size:
            break
        size = length + 1

    value = buffer.value
    if value.startswith("\\\\?\\UNC\\"):
        value = "\\\\" + value[8:]
    elif value.startswith("\\\\?\\"):
        value = value[4:]
    return Path(value)


class ContentReader:
    """Legge in sola lettura il contenuto testuale di un file.

    Il reader è stateless e riutilizzabile. Il contenuto viene solo letto e
    decodificato: non viene mai eseguito, importato o interpretato.
    """

    ENCODING = "utf-8"

    def __init__(self, policy: FileAccessPolicy | None = None) -> None:
        """Senza ``policy`` il comportamento F003 resta invariato (Q1).

        Con una ``policy`` il reader e' in modalita' protetta: i componenti
        autonomi devono usarla. Ogni accesso non verificabile e' negato con
        ``AccessDeniedError`` (fail closed).
        """
        self._policy = policy

    def read(self, file_path: Path) -> str:
        """Restituisce il contenuto del file decodificato come UTF-8.

        Newline, BOM e spazi sono preservati esattamente come decodificati.

        Raises:
            FileNotFoundError: il percorso non esiste.
            IsADirectoryError: il percorso è una directory.
            UnicodeDecodeError: il file non contiene UTF-8 valido.
            PermissionError: propagato senza fallback.
        """
        path = Path(file_path)

        if self._policy is not None:
            return self._read_protected(path, self._policy)

        if not path.exists():
            raise FileNotFoundError(f"File non trovato: {path}")

        if path.is_dir():
            raise IsADirectoryError(f"Il percorso è una directory: {path}")

        # newline="" disabilita la traduzione dei newline.
        with path.open("r", encoding=self.ENCODING, newline="") as handle:
            return handle.read()

    def _read_protected(self, path: Path, policy: FileAccessPolicy) -> str:
        decision = policy.evaluate_path(path)
        if not decision.allowed:
            raise AccessDeniedError(decision)

        config = policy.config
        if path.suffix.casefold() in config.binary_extensions:
            raise AccessDeniedError(PolicyDecision(False, ReasonCode.BINARY_EXTENSION))

        limit = config.max_file_size_bytes
        # Si verifica l'oggetto effettivamente aperto, non il percorso: il
        # percorso reale dell'handle viene rivalutato dalla policy, quindi uno
        # scambio avvenuto prima dell'apertura non puo' aggirare i controlli.
        fd = os.open(path, _OPEN_FLAGS)
        with os.fdopen(fd, "rb") as handle:
            actual = _opened_path(fd)
            if actual is None:
                raise AccessDeniedError(
                    PolicyDecision(
                        False,
                        ReasonCode.IO_ERROR,
                        "percorso del file aperto non verificabile",
                    )
                )
            verdict = policy.evaluate_opened(path, actual)
            if not verdict.allowed:
                raise AccessDeniedError(verdict)
            if actual.suffix.casefold() in config.binary_extensions:
                raise AccessDeniedError(
                    PolicyDecision(False, ReasonCode.BINARY_EXTENSION)
                )

            opened = os.fstat(fd)
            if not stat.S_ISREG(opened.st_mode):
                raise AccessDeniedError(
                    PolicyDecision(False, ReasonCode.NOT_REGULAR_FILE)
                )
            if opened.st_size > limit:
                raise AccessDeniedError(
                    PolicyDecision(
                        False,
                        ReasonCode.TOO_LARGE,
                        f"{opened.st_size} > {limit} byte",
                    )
                )

            head = handle.read(min(config.binary_probe_bytes, limit + 1))
            probe = policy.evaluate_probe(head)
            if not probe.allowed:
                raise AccessDeniedError(probe)

            # Limite sui byte effettivamente letti, indipendente da st_size.
            rest = handle.read(limit + 1 - len(head))

        data = head + rest
        if len(data) > limit:
            raise AccessDeniedError(
                PolicyDecision(False, ReasonCode.TOO_LARGE, f"> {limit} byte")
            )
        # Il probe copre solo la testa: i NUL nel resto sono comunque binari.
        if b"\x00" in rest:
            raise AccessDeniedError(
                PolicyDecision(False, ReasonCode.BINARY_CONTENT, "byte NUL")
            )

        return data.decode(self.ENCODING)
