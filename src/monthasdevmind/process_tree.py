"""Chiudere un processo insieme a tutto ciò che ha lanciato, su POSIX e su Windows.

Su POSIX il figlio nasce in una sessione sua (``spawn_options``) e si chiude il gruppo con
``killpg``. Su Windows i gruppi di processi non coprono i nipoti: il figlio viene messo in un
*job object* subito dopo l'avvio, e chiudere il job chiude lui e i suoi discendenti, anche
quando il figlio diretto è già uscito.

Limite su Windows: un nipote lanciato nei pochi istanti fra l'avvio del figlio e la sua
assegnazione al job resta fuori dal job.
"""

from __future__ import annotations

import os
import signal
from typing import Any

__all__ = ["ProcessTree", "spawn_options"]


def spawn_options() -> dict[str, Any]:
    """Opzioni da passare a ``Popen`` o a ``create_subprocess_exec``."""
    return {"start_new_session": True} if os.name == "posix" else {}


class ProcessTree:
    """L'albero di un processo appena avviato: ``kill`` lo chiude tutto, ``close`` lo rilascia.

    ``process`` è un ``subprocess.Popen`` o un processo di ``asyncio``: servono ``pid`` e ``kill``.
    """

    def __init__(self, process: Any) -> None:
        self._process = process
        self._job: Any = None
        pid = getattr(process, "pid", None)
        if os.name == "nt" and isinstance(pid, int):
            self._job = _job_for(pid)

    def kill(self) -> None:
        if self._job is not None:
            _kernel().TerminateJobObject(self._job, 1)
            return
        if os.name == "posix":
            try:
                os.killpg(self._process.pid, signal.SIGKILL)
                return
            except (ProcessLookupError, PermissionError):
                pass
        try:
            self._process.kill()
        except (ProcessLookupError, OSError):
            pass

    def close(self) -> None:
        if self._job is not None:
            _kernel().CloseHandle(self._job)
            self._job = None


_kernel32: Any = None


def _kernel() -> Any:
    global _kernel32
    if _kernel32 is None:
        import ctypes as ct
        from ctypes import wintypes as wt

        kernel = ct.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        kernel.CreateJobObjectW.restype = wt.HANDLE
        kernel.CreateJobObjectW.argtypes = (ct.c_void_p, wt.LPCWSTR)
        kernel.OpenProcess.restype = wt.HANDLE
        kernel.OpenProcess.argtypes = (wt.DWORD, wt.BOOL, wt.DWORD)
        kernel.AssignProcessToJobObject.restype = wt.BOOL
        kernel.AssignProcessToJobObject.argtypes = (wt.HANDLE, wt.HANDLE)
        kernel.TerminateJobObject.restype = wt.BOOL
        kernel.TerminateJobObject.argtypes = (wt.HANDLE, wt.UINT)
        kernel.CloseHandle.restype = wt.BOOL
        kernel.CloseHandle.argtypes = (wt.HANDLE,)
        _kernel32 = kernel
    return _kernel32


def _job_for(pid: int) -> Any:
    """Un job con dentro il processo ``pid``; None se non si riesce (resta ``process.kill``)."""
    kernel = _kernel()
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        return None
    # PROCESS_SET_QUOTA | PROCESS_TERMINATE: il minimo per assegnare a un job
    handle = kernel.OpenProcess(0x0100 | 0x0001, False, pid)
    if not handle:
        kernel.CloseHandle(job)
        return None
    try:
        if not kernel.AssignProcessToJobObject(job, handle):
            kernel.CloseHandle(job)
            return None
    finally:
        kernel.CloseHandle(handle)
    return job
