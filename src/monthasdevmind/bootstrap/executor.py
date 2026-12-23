"""Esecutore dei comandi di verifica dello scheletro (F050, FR-7).

È l'unico punto del pacchetto che avvia un processo: mai una shell, sempre un elenco di
argomenti, tempo massimo, ambiente ridotto e niente rete salvo consenso esplicito.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from monthasdevmind.bootstrap.bootstrapper import CommandOutcome
from monthasdevmind.observability import redact

_ENVIRONMENT = (
    "PATH",
    "HOME",
    "LANG",
    "LC_ALL",
    "SYSTEMROOT",
    "TEMP",
    "TMP",
    "TMPDIR",
    "USERPROFILE",
    "APPDATA",
    "LOCALAPPDATA",
)


def _run_in_group(argv, *, cwd, env, timeout, errors="replace", **_ignored):
    """Come ``subprocess.run``, ma allo scadere del tempo ferma tutto il gruppo di
    processi, non solo il primo: un figlio rimasto vivo scriverebbe ancora nello
    scheletro. Su Windows si ferma il solo processo avviato."""
    posix = os.name == "posix"
    process = subprocess.Popen(
        argv,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors=errors,
        shell=False,
        start_new_session=posix,
    )
    try:
        out, err = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if posix:
            with contextlib.suppress(OSError):
                os.killpg(process.pid, signal.SIGKILL)
        process.kill()
        process.communicate()
        raise
    except BaseException:
        if posix:
            with contextlib.suppress(OSError):
                os.killpg(process.pid, signal.SIGKILL)
        process.kill()
        raise
    return subprocess.CompletedProcess(argv, process.returncode, out, err)


class SubprocessExecutor:
    def __init__(
        self,
        *,
        run: Callable[..., Any] | None = None,
        timeout_seconds: float = 600.0,
        max_output_chars: int = 4000,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self._run = run
        self._timeout = timeout_seconds
        self._max = max_output_chars
        self._environ = os.environ if environ is None else environ

    def run(
        self, cwd: Path, argv: Sequence[str], *, offline: bool = True
    ) -> CommandOutcome:
        command = tuple(str(part) for part in argv)
        env = {
            name: self._environ[name] for name in _ENVIRONMENT if name in self._environ
        }
        if offline:
            env["UV_OFFLINE"] = "1"
        try:
            done = (self._run or _run_in_group)(
                list(command),
                cwd=str(cwd),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self._timeout,
                shell=False,
                check=False,
            )
        except FileNotFoundError:
            return CommandOutcome(command, "error", None, reason="command_not_found")
        except subprocess.TimeoutExpired:
            return CommandOutcome(command, "timed_out", None, reason="timeout")
        except OSError:
            return CommandOutcome(command, "error", None, reason="os_error")
        text = (done.stdout or "") + (done.stderr or "")
        output = redact(text[-self._max :], home=str(Path.home()))
        status = "passed" if done.returncode == 0 else "failed"
        return CommandOutcome(command, status, done.returncode, output=output)
