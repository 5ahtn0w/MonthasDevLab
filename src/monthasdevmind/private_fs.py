"""File e cartelle private dell'utente, con lo stesso significato su POSIX e su Windows.

Su POSIX «privato» è la modalità: 0700 per le cartelle, 0600 per i file. Su Windows la
modalità non dice nulla (``st_mode`` vale sempre 0666 o 0777): privato vuol dire proprietario
uguale all'utente del processo e DACL protetta, cioè non ereditata, che concede l'accesso solo
all'utente e a SYSTEM. È la forma che ``knowledge.store._windows_storage`` pretende dalla
cartella di stato.

Regole:

- una cartella *nuova* nasce privata; una cartella che esiste già non viene mai modificata;
- un file aperto con ``open_private`` viene ristretto quando è questo processo a crearlo;
- ``writable_by_others`` risponde alla domanda di ``config``: qualcun altro può riscrivere
  questo file? Su Windows legge proprietario e DACL: l'utente, SYSTEM e gli amministratori
  non sono «altri».
"""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Any

__all__ = [
    "is_private",
    "make_private",
    "open_private",
    "private_dir",
    "writable_by_others",
]

_SYSTEM = "S-1-5-18"
_ADMINISTRATORS = "S-1-5-32-544"
#: «diritti del proprietario» e «creatore proprietario»: valgono per chi possiede il file,
#: quindi non aggiungono nessuno; del proprietario si risponde a parte
_OWNER_RIGHTS = ("S-1-3-4", "S-1-3-0")
#: scrivere, accodare, cancellare, cambiare permessi o proprietario, e i diritti generici
_WRITE_MASK = 0x2 | 0x4 | 0x10000 | 0x40000 | 0x80000 | 0x10000000 | 0x40000000
_INHERIT_ONLY = 0x08
_ERROR_ALREADY_EXISTS = 183


class _Windows:
    """Le poche chiamate di sicurezza che servono, legate una volta sola."""

    def __init__(self) -> None:
        import ctypes as ct
        from ctypes import wintypes as wt

        self.ct = ct
        self.wt = wt
        kernel = ct.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        advapi = ct.WinDLL("advapi32", use_last_error=True)  # type: ignore[attr-defined]
        pointer = ct.c_void_p

        def bind(dll: Any, name: str, result: Any, *parameters: Any) -> Any:
            function = getattr(dll, name)
            function.restype = result
            function.argtypes = parameters
            return function

        class SecurityAttributes(ct.Structure):
            _fields_ = [
                ("length", wt.DWORD),
                ("descriptor", pointer),
                ("inherit_handle", wt.BOOL),
            ]

        self.SecurityAttributes = SecurityAttributes
        self.process = bind(kernel, "GetCurrentProcess", wt.HANDLE)
        self.close = bind(kernel, "CloseHandle", wt.BOOL, wt.HANDLE)
        self.free = bind(kernel, "LocalFree", pointer, pointer)
        self.mkdir = bind(
            kernel,
            "CreateDirectoryW",
            wt.BOOL,
            wt.LPCWSTR,
            ct.POINTER(SecurityAttributes),
        )
        self.open_token = bind(
            advapi,
            "OpenProcessToken",
            wt.BOOL,
            wt.HANDLE,
            wt.DWORD,
            ct.POINTER(wt.HANDLE),
        )
        self.token_info = bind(
            advapi,
            "GetTokenInformation",
            wt.BOOL,
            wt.HANDLE,
            ct.c_int,
            pointer,
            wt.DWORD,
            ct.POINTER(wt.DWORD),
        )
        self.sid_text = bind(
            advapi, "ConvertSidToStringSidW", wt.BOOL, pointer, ct.POINTER(wt.LPWSTR)
        )
        self.descriptor = bind(
            advapi,
            "ConvertStringSecurityDescriptorToSecurityDescriptorW",
            wt.BOOL,
            wt.LPCWSTR,
            wt.DWORD,
            ct.POINTER(pointer),
            ct.POINTER(wt.DWORD),
        )
        self.descriptor_owner = bind(
            advapi,
            "GetSecurityDescriptorOwner",
            wt.BOOL,
            pointer,
            ct.POINTER(pointer),
            ct.POINTER(wt.BOOL),
        )
        self.descriptor_dacl = bind(
            advapi,
            "GetSecurityDescriptorDacl",
            wt.BOOL,
            pointer,
            ct.POINTER(wt.BOOL),
            ct.POINTER(pointer),
            ct.POINTER(wt.BOOL),
        )
        self.descriptor_control = bind(
            advapi,
            "GetSecurityDescriptorControl",
            wt.BOOL,
            pointer,
            ct.POINTER(wt.WORD),
            ct.POINTER(wt.DWORD),
        )
        self.set_security = bind(
            advapi,
            "SetNamedSecurityInfoW",
            wt.DWORD,
            wt.LPCWSTR,
            ct.c_int,
            wt.DWORD,
            pointer,
            pointer,
            pointer,
            pointer,
        )
        self.get_security = bind(
            advapi,
            "GetNamedSecurityInfoW",
            wt.DWORD,
            wt.LPCWSTR,
            ct.c_int,
            wt.DWORD,
            ct.POINTER(pointer),
            ct.POINTER(pointer),
            ct.POINTER(pointer),
            ct.POINTER(pointer),
            ct.POINTER(pointer),
        )
        self.ace = bind(
            advapi, "GetAce", wt.BOOL, pointer, wt.DWORD, ct.POINTER(pointer)
        )
        self.user = self._user()

    def _text(self, sid: int | None) -> str:
        ct, wt = self.ct, self.wt
        output = wt.LPWSTR()
        if not sid or not self.sid_text(sid, ct.byref(output)):
            raise OSError("sid")
        try:
            return str(output.value)
        finally:
            self.free(ct.cast(output, ct.c_void_p))

    def _user(self) -> str:
        ct, wt = self.ct, self.wt
        token = wt.HANDLE()
        if not self.open_token(self.process(), 0x08, ct.byref(token)):  # TOKEN_QUERY
            raise OSError("token")
        try:
            size = wt.DWORD()
            self.token_info(token, 1, None, 0, ct.byref(size))  # TokenUser
            if not size.value:
                raise OSError("token")
            data = ct.create_string_buffer(size.value)
            if not self.token_info(token, 1, data, size, ct.byref(size)):
                raise OSError("token")
            return self._text(ct.cast(data, ct.POINTER(ct.c_void_p)).contents.value)
        finally:
            self.close(token)

    def _private_descriptor(self, *, directory: bool) -> Any:
        """Proprietario l'utente, DACL protetta, accesso completo a utente e SYSTEM."""
        ct = self.ct
        flags = "OICI" if directory else ""
        sddl = f"O:{self.user}D:P(A;{flags};FA;;;{self.user})"
        if self.user != _SYSTEM:
            sddl += f"(A;{flags};FA;;;SY)"
        descriptor = ct.c_void_p()
        if not self.descriptor(sddl, 1, ct.byref(descriptor), None):
            raise OSError("descriptor")
        return descriptor

    def create_dir(self, path: Path) -> None:
        ct = self.ct
        descriptor = self._private_descriptor(directory=True)
        try:
            attributes = self.SecurityAttributes(
                ct.sizeof(self.SecurityAttributes), descriptor, False
            )
            if not self.mkdir(str(path), ct.byref(attributes)):
                code = ct.get_last_error()
                if code != _ERROR_ALREADY_EXISTS:
                    raise OSError(code, "CreateDirectoryW", str(path))
        finally:
            self.free(descriptor)

    def restrict(self, path: Path) -> None:
        ct, wt = self.ct, self.wt
        descriptor = self._private_descriptor(directory=path.is_dir())
        try:
            owner, dacl = ct.c_void_p(), ct.c_void_p()
            present, defaulted = wt.BOOL(), wt.BOOL()
            if not self.descriptor_owner(
                descriptor, ct.byref(owner), ct.byref(defaulted)
            ) or not self.descriptor_dacl(
                descriptor, ct.byref(present), ct.byref(dacl), ct.byref(defaulted)
            ):
                raise OSError("descriptor")
            # 1 = SE_FILE_OBJECT; proprietario + DACL + DACL protetta (non ereditata)
            code = self.set_security(
                str(path), 1, 0x1 | 0x4 | 0x80000000, owner, None, dacl, None
            )
            if code:
                raise OSError(code, "SetNamedSecurityInfoW", str(path))
        finally:
            self.free(descriptor)

    def _aces(self, path: Path) -> tuple[str, bool, list[tuple[int, int, int, str]]]:
        """Proprietario, DACL protetta?, e le voci (tipo, flag, maschera, SID)."""
        ct, wt = self.ct, self.wt
        owner, dacl, descriptor = ct.c_void_p(), ct.c_void_p(), ct.c_void_p()
        code = self.get_security(
            str(path),
            1,
            0x1 | 0x4,
            ct.byref(owner),
            None,
            ct.byref(dacl),
            None,
            ct.byref(descriptor),
        )
        if code:
            raise OSError(code, "GetNamedSecurityInfoW", str(path))
        try:
            control, revision = wt.WORD(), wt.DWORD()
            if not self.descriptor_control(
                descriptor, ct.byref(control), ct.byref(revision)
            ):
                raise OSError("descriptor")
            if not dacl.value:
                raise PermissionError("null_dacl")
            count = ct.cast(dacl.value + 4, ct.POINTER(wt.WORD)).contents.value
            entries = []
            for index in range(count):
                entry = ct.c_void_p()
                if not self.ace(dacl, index, ct.byref(entry)) or not entry.value:
                    raise OSError("ace")
                kind = ct.cast(entry.value, ct.POINTER(ct.c_ubyte)).contents.value
                flags = ct.cast(entry.value + 1, ct.POINTER(ct.c_ubyte)).contents.value
                mask = ct.cast(entry.value + 4, ct.POINTER(wt.DWORD)).contents.value
                entries.append((kind, flags, mask, self._text(entry.value + 8)))
            return self._text(owner.value), bool(control.value & 0x1000), entries
        finally:
            self.free(descriptor)

    def is_private(self, path: Path) -> bool:
        try:
            owner, protected, entries = self._aces(path)
        except PermissionError:
            return False
        # una cartella deve avere la DACL protetta; un file può ereditarla dalla sua cartella
        return (
            owner == self.user
            and (protected or not path.is_dir())
            and all(
                kind == 0 and sid in (self.user, _SYSTEM)
                for kind, _f, _m, sid in entries
            )
        )

    def writable_by_others(self, path: Path) -> bool:
        try:
            owner, _protected, entries = self._aces(path)
        except PermissionError:
            return True  # DACL assente: accesso completo a chiunque
        trusted = (self.user, _SYSTEM, _ADMINISTRATORS)
        if owner not in trusted:
            return True  # il proprietario può sempre riscrivere i permessi
        trusted += _OWNER_RIGHTS
        return any(
            kind == 0
            and not flags & _INHERIT_ONLY
            and mask & _WRITE_MASK
            and sid not in trusted
            for kind, flags, mask, sid in entries
        )


_windows: _Windows | None = None


def _api() -> _Windows:
    global _windows
    if _windows is None:
        _windows = _Windows()
    return _windows


def private_dir(path: str | os.PathLike[str]) -> None:
    """Crea la cartella, privata, se manca; i genitori mancanti nascono con i permessi normali.

    Una cartella che esiste già resta com'è: chi la usa decide se fidarsi (``is_private``).
    """
    target = Path(path)
    if os.name != "nt":
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
        return
    if target.is_dir():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    _api().create_dir(target)


def make_private(path: str | os.PathLike[str]) -> None:
    """Restringe all'utente un file o una cartella che questo processo ha appena creato."""
    target = Path(path)
    if os.name != "nt":
        os.chmod(target, 0o700 if target.is_dir() else 0o600)
        return
    _api().restrict(target)


def open_private(path: str | os.PathLike[str], flags: int) -> int:
    """``os.open`` di un file dell'utente: se lo crea questa chiamata, nasce privato."""
    target = Path(path)
    if os.name != "nt":
        return os.open(target, flags, 0o600)
    existed = os.path.lexists(target)
    descriptor = os.open(target, flags, 0o600)
    if not existed:
        try:
            _api().restrict(target)
        except OSError:
            os.close(descriptor)
            raise
    return descriptor


def is_private(path: str | os.PathLike[str]) -> bool:
    """Vero se solo l'utente (e, su Windows, SYSTEM) può accedere al file o alla cartella."""
    target = Path(path)
    if os.name != "nt":
        info = target.stat()
        return info.st_uid == os.geteuid() and not stat.S_IMODE(info.st_mode) & 0o077
    return _api().is_private(target)


def writable_by_others(path: str | os.PathLike[str]) -> bool:
    """Vero se qualcuno che non è l'utente può riscrivere il file."""
    target = Path(path)
    if os.name != "nt":
        return bool(target.stat().st_mode & 0o022)
    return _api().writable_by_others(target)
