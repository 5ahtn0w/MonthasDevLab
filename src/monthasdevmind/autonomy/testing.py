"""F034 — esecuzione dei test nel workspace isolato, con allowlist, timeout e limiti.

Ogni comando è un argv (mai shell) che deve cominciare con un prefisso ammesso; gira con
cwd = workspace F033, ambiente ricostruito da una allowlist e senza variabili dal nome di
segreto, timeout che termina l'intero gruppo di processi, output letto in streaming e
troncato. Un'uscita diversa da zero è un risultato (``failed``), non un errore.

Limiti dichiarati: i test sono codice della repository e girano con i permessi dell'utente
(nessuna sandbox del sistema operativo); la rete non è bloccata, solo ``UV_OFFLINE=1`` di
default; su Windows il timeout termina il processo ma non è provato sui suoi figli.
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

__all__ = [
    "DEFAULT_ALLOWLIST",
    "CommandResult",
    "CommandStatus",
    "TestExecutionError",
    "TestExecutor",
    "TestPlan",
    "TestRunReport",
]

DEFAULT_ALLOWLIST: tuple[tuple[str, ...], ...] = (
    ("uv", "run", "pytest"),
    ("uv", "run", "ruff", "check"),
    ("uv", "run", "ruff", "format", "--check"),
)
DEFAULT_ENV_ALLOWLIST = (
    "PATH",
    "HOME",
    "LANG",
    "LC_ALL",
    "TMPDIR",
    "TEMP",
    "TMP",
    "SYSTEMROOT",
    "USERPROFILE",
    "UV_CACHE_DIR",
    "XDG_CACHE_HOME",
    "XDG_DATA_HOME",
)
_SECRET_NAME = re.compile(r"(?i)(token|secret|passw|credential|api[_-]?key|auth)")


class CommandStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    INFRASTRUCTURE_ERROR = "infrastructure_error"
    DENIED = "denied"
    SKIPPED = "skipped"


class TestExecutionError(Exception):
    __test__ = False

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True, slots=True)
class TestPlan:
    """Comandi in sequenza. ``stop_on_failure``: al primo non ``passed`` i successivi
    risultano ``skipped`` (mai omessi dal rapporto)."""

    __test__ = False

    commands: tuple[tuple[str, ...], ...]
    stop_on_failure: bool = True
    timeout_seconds: float = 900.0
    max_output_bytes: int = 20_000
    env_allowlist: tuple[str, ...] = DEFAULT_ENV_ALLOWLIST
    offline: bool = True

    def __post_init__(self) -> None:
        commands = tuple(tuple(str(a) for a in c) for c in self.commands)
        if not commands or not all(commands):
            raise TestExecutionError("empty_plan")
        if self.timeout_seconds <= 0 or self.max_output_bytes < 0:
            raise TestExecutionError("invalid_limits")
        object.__setattr__(self, "commands", commands)

    def to_json(self) -> dict[str, Any]:
        return {
            "commands": [list(c) for c in self.commands],
            "stop_on_failure": self.stop_on_failure,
            "timeout_seconds": self.timeout_seconds,
            "max_output_bytes": self.max_output_bytes,
            "env_allowlist": list(self.env_allowlist),
            "offline": self.offline,
        }


@dataclass(frozen=True, slots=True)
class CommandResult:
    argv: tuple[str, ...]
    cwd: str
    status: CommandStatus
    exit_code: int | None
    duration_seconds: float
    stdout: str = ""
    stderr: str = ""
    stdout_truncated: bool = False
    stderr_truncated: bool = False
    reason: str = ""

    def to_json(self) -> dict[str, Any]:
        return {
            "argv": list(self.argv),
            "cwd": self.cwd,
            "status": str(self.status),
            "exit_code": self.exit_code,
            "duration_seconds": round(self.duration_seconds, 3),
            "stdout": self.stdout,
            "stderr": self.stderr,
            "stdout_truncated": self.stdout_truncated,
            "stderr_truncated": self.stderr_truncated,
            "reason": self.reason,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> CommandResult:
        return cls(
            tuple(data["argv"]),
            data["cwd"],
            CommandStatus(data["status"]),
            data["exit_code"],
            float(data["duration_seconds"]),
            data.get("stdout", ""),
            data.get("stderr", ""),
            bool(data.get("stdout_truncated")),
            bool(data.get("stderr_truncated")),
            data.get("reason", ""),
        )


@dataclass(frozen=True, slots=True)
class TestRunReport:
    """Rapporto di un giro, legato all'albero su cui è partito (``workspace_tree``)."""

    __test__ = False

    workspace_tree: str
    plan: TestPlan
    results: tuple[CommandResult, ...] = field(default_factory=tuple)

    @property
    def passed(self) -> bool:
        return bool(self.results) and all(
            r.status is CommandStatus.PASSED for r in self.results
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "workspace_tree": self.workspace_tree,
            "passed": self.passed,
            "plan": self.plan.to_json(),
            "results": [r.to_json() for r in self.results],
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> TestRunReport:
        plan = data["plan"]
        return cls(
            data["workspace_tree"],
            TestPlan(
                tuple(tuple(c) for c in plan["commands"]),
                plan["stop_on_failure"],
                plan["timeout_seconds"],
                plan["max_output_bytes"],
                tuple(plan["env_allowlist"]),
                plan["offline"],
            ),
            tuple(CommandResult.from_json(r) for r in data["results"]),
        )


class _Capture(threading.Thread):
    """Legge un flusso fino alla fine tenendo solo i primi ``limit`` byte."""

    def __init__(self, stream: Any, limit: int) -> None:
        super().__init__(daemon=True)
        self._stream = stream
        self._limit = limit
        self.data = bytearray()
        self.truncated = False

    def run(self) -> None:
        try:
            # read1 restituisce ciò che c'è: l'uscita non resta ferma in attesa della fine
            # del flusso, che un figlio lasciato vivo terrebbe aperto
            read = getattr(self._stream, "read1", self._stream.read)
            while chunk := read(65536):
                room = self._limit - len(self.data)
                if room > 0:
                    self.data += chunk[:room]
                if len(chunk) > room:
                    self.truncated = True
        except (OSError, ValueError):
            self.truncated = True  # flusso chiuso dal kill: l'output resta parziale

    def text(self) -> str:
        return bytes(self.data).decode("utf-8", "replace")


def _kill_tree(process: Any) -> None:
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGKILL)
            return
        except (ProcessLookupError, PermissionError):
            pass
    process.kill()


#: Opzioni che fanno uscire 0 senza verificare nulla, o che riscrivono i file.
_VOIDING_OPTIONS = frozenset(
    {
        "--exit-zero", "--collect-only", "--co", "--version", "-V", "--help", "-h",
        "--fix", "--fix-only", "--unsafe-fixes", "--setup-only", "--setup-plan",
        "--fixtures", "--markers", "--show-settings", "--show-files",
    }
)  # fmt: skip
#: Un percorso assoluto o di casa in qualunque punto dell'argomento: dopo un ``=``, una
#: virgola, un apice, o incollato a un'opzione corta (``-c/x``).
_OUTSIDE = re.compile(r"""(?:^|[=,:'"\s]|^-[A-Za-z])(?:[/~]|[A-Za-z]:[\\/])""")


class TestExecutor:
    """Esegue un ``TestPlan`` in un workspace. Processi, orologio e ambiente sono iniettati."""

    __test__ = False

    def __init__(
        self,
        *,
        allowlist: Sequence[Sequence[str]] = DEFAULT_ALLOWLIST,
        popen: Callable[..., Any] = subprocess.Popen,
        clock: Callable[[], float] = time.monotonic,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self._allowlist = tuple(tuple(p) for p in allowlist)
        self._popen = popen
        self._clock = clock
        self._environ = os.environ if environ is None else environ

    def denial(self, argv: Sequence[str]) -> str | None:
        """Motivo del rifiuto di un comando, None se è ammesso."""
        prefix = next((p for p in self._allowlist if tuple(argv[: len(p)]) == p), None)
        if prefix is None:
            return "command_not_allowlisted"
        # il prefisso è scelto da chi configura; gli argomenti dopo vengono dalla proposta
        for arg in argv[len(prefix) :]:
            if "\x00" in arg or "\n" in arg or arg.startswith("@"):
                return "argument_not_allowed"
            if arg.split("=", 1)[0] in _VOIDING_OPTIONS:
                return "argument_voids_result"
            if _OUTSIDE.search(arg) or ".." in re.split(r"[=/\\'\",:\s]", arg):
                return "argument_outside_workspace"
        return None

    def environment(self, plan: TestPlan) -> dict[str, str]:
        env = {
            name: self._environ[name]
            for name in plan.env_allowlist
            if name in self._environ and not _SECRET_NAME.search(name)
        }
        if plan.offline:
            env["UV_OFFLINE"] = "1"
        return env

    def run(self, workspace: Path, plan: TestPlan, *, tree: str) -> TestRunReport:
        """``workspace`` deve essere un worktree F033 esistente; ``tree`` è il suo albero."""
        cwd = Path(workspace)
        if not cwd.is_absolute() or not cwd.is_dir() or not (cwd / ".git").is_file():
            raise TestExecutionError("invalid_workspace")
        env = self.environment(plan)
        results: list[CommandResult] = []
        stop = False
        for argv in plan.commands:
            if stop:
                results.append(
                    CommandResult(
                        argv,
                        str(cwd),
                        CommandStatus.SKIPPED,
                        None,
                        0.0,
                        reason="stopped",
                    )
                )
                continue
            reason = self.denial(argv)
            if reason is not None:
                result = CommandResult(
                    argv, str(cwd), CommandStatus.DENIED, None, 0.0, reason=reason
                )
            else:
                result = self._run_one(argv, cwd, env, plan)
            results.append(result)
            if plan.stop_on_failure and result.status is not CommandStatus.PASSED:
                stop = True
        return TestRunReport(tree, plan, tuple(results))

    def _run_one(
        self, argv: tuple[str, ...], cwd: Path, env: dict[str, str], plan: TestPlan
    ) -> CommandResult:
        started = self._clock()
        options: dict[str, Any] = {}
        if os.name == "posix":
            options["start_new_session"] = True
        try:
            process = self._popen(
                list(argv),
                cwd=cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=False,
                **options,
            )
        except (FileNotFoundError, PermissionError, NotADirectoryError) as error:
            return CommandResult(
                argv,
                str(cwd),
                CommandStatus.INFRASTRUCTURE_ERROR,
                None,
                self._clock() - started,
                reason=f"executable_unavailable:{type(error).__name__}",
            )
        out = _Capture(process.stdout, plan.max_output_bytes)
        err = _Capture(process.stderr, plan.max_output_bytes)
        out.start()
        err.start()
        timed_out = False
        try:
            code = process.wait(timeout=plan.timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(process)
            code = process.wait()
        else:
            # a comando finito non deve restare vivo nessun figlio del suo gruppo
            _kill_tree(process)
        for capture in (out, err):
            capture.join(timeout=5)
            if capture.is_alive():
                capture.truncated = True  # un figlio fuori dal gruppo tiene il flusso
        duration = self._clock() - started
        if timed_out:
            status, exit_code, reason = CommandStatus.TIMED_OUT, None, "timeout"
        else:
            status = CommandStatus.PASSED if code == 0 else CommandStatus.FAILED
            exit_code, reason = code, ""
        return CommandResult(
            argv,
            str(cwd),
            status,
            exit_code,
            duration,
            out.text(),
            err.text(),
            out.truncated,
            err.truncated,
            reason,
        )
