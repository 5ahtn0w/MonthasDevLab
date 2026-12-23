"""F033 — workspace isolato: un ``git worktree`` su ramo temporaneo, fuori dalla repository.

La copia di lavoro principale non viene mai toccata da questo modulo, con una sola eccezione
esplicita: ``apply_to_repository``, che F036 autorizza con un grant monouso. Git è chiamato
solo con argv (mai shell) e solo con i sottocomandi di ``GIT_ALLOWLIST``; ogni chiamata
resta in ``commands`` con il suo codice d'uscita.

L'identità del contenuto è l'hash dell'albero (``git write-tree``), non un commit: nessun
commit nasce qui, quindi la capacità ``git_commit`` di F023 resta fuori gioco.

Limite dichiarato: è isolamento Git, non una sandbox del sistema operativo.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from monthasdevmind.private_fs import open_private, private_dir

__all__ = [
    "BRANCH_NAMESPACE",
    "GIT_ALLOWLIST",
    "CleanupResult",
    "GitCommand",
    "IsolatedWorkspace",
    "WorkspaceError",
    "WorkspaceLease",
    "WorkspaceManager",
    "WorkspaceState",
]

BRANCH_NAMESPACE = "monthasdevmind/proposal"
GIT_ALLOWLIST = frozenset(
    {
        "add",
        "apply",
        "branch",
        "diff",
        "rev-parse",
        "status",
        "symbolic-ref",
        "worktree",
        "write-tree",
    }
)
_PROPOSAL_ID = re.compile(r"cp-[0-9a-f]{16}")
_SHA = re.compile(r"[0-9a-f]{40}")
_TIMEOUT = 120

GitRunner = Callable[[Sequence[str], Path, "str | None", "dict[str, str] | None"], Any]


class WorkspaceError(Exception):
    """Errore di dominio; ``code`` stabile. ``conflict`` distingue «esiste già»."""

    def __init__(self, code: str, detail: str = "", *, conflict: bool = False) -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
        self.conflict = conflict


class WorkspaceState(StrEnum):
    ACTIVE = "active"
    CLEANED = "cleaned"
    BLOCKED = "blocked"


@dataclass(frozen=True, slots=True)
class GitCommand:
    argv: tuple[str, ...]
    exit_code: int

    def to_json(self) -> dict[str, Any]:
        return {"argv": list(self.argv), "exit_code": self.exit_code}


@dataclass(frozen=True, slots=True)
class WorkspaceLease:
    """Diritto d'uso esclusivo di un workspace: uno solo per proposta."""

    proposal_id: str
    path: Path
    branch: str
    base_sha: str
    created_at: datetime

    def to_json(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "path": str(self.path),
            "branch": self.branch,
            "base_sha": self.base_sha,
            "created_at": self.created_at.astimezone(UTC).isoformat(),
        }


@dataclass(frozen=True, slots=True)
class CleanupResult:
    state: WorkspaceState
    reason: str
    removed: bool

    def to_json(self) -> dict[str, Any]:
        return {
            "state": str(self.state),
            "reason": self.reason,
            "removed": self.removed,
        }


@dataclass(frozen=True, slots=True)
class IsolatedWorkspace:
    """Fotografia di un workspace: lease, stato e albero corrente (se attivo)."""

    lease: WorkspaceLease
    state: WorkspaceState
    tree: str | None

    def to_json(self) -> dict[str, Any]:
        return {**self.lease.to_json(), "state": str(self.state), "tree": self.tree}


def _run_git(
    args: Sequence[str], cwd: Path, stdin: str | None, extra_env: dict[str, str] | None
) -> Any:
    env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": os.environ.get("HOME", ""),
        "LC_ALL": "C",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        **(extra_env or {}),
    }
    return subprocess.run(  # argv, mai shell
        ["git", *args],
        cwd=cwd,
        input=stdin,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_TIMEOUT,
        check=False,
    )


def _utc_now() -> datetime:
    return datetime.now(UTC)


class WorkspaceManager:
    def __init__(
        self,
        repository: Path,
        workspaces_dir: Path,
        *,
        runner: GitRunner = _run_git,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.repository = Path(repository).resolve()
        self.workspaces_dir = Path(workspaces_dir).resolve()
        if self.workspaces_dir == self.repository or self.repository in (
            self.workspaces_dir.parents
        ):
            raise WorkspaceError("workspaces_dir_inside_repository")
        self._runner = runner
        self._clock = clock
        self.commands: list[GitCommand] = []

    # ── git ──

    def _git(
        self,
        *args: str,
        cwd: Path | None = None,
        stdin: str | None = None,
        env: dict[str, str] | None = None,
        check: bool = True,
    ) -> Any:
        if not args or args[0] not in GIT_ALLOWLIST:
            raise WorkspaceError("git_command_not_allowed", args[0] if args else "")
        try:
            done = self._runner(args, cwd or self.repository, stdin, env)
        except FileNotFoundError as error:
            raise WorkspaceError("git_unavailable") from error
        except subprocess.TimeoutExpired as error:
            raise WorkspaceError("git_timeout", args[0]) from error
        self.commands.append(GitCommand(("git", *args), done.returncode))
        if check and done.returncode != 0:
            raise WorkspaceError(f"git_{args[0].replace('-', '_')}_failed")
        return done

    def _require_repository(self) -> None:
        done = self._git("rev-parse", "--show-toplevel", check=False)
        if done.returncode != 0:
            raise WorkspaceError("not_a_repository")
        if Path(done.stdout.strip()).resolve() != self.repository:
            raise WorkspaceError("not_repository_root")

    def head(self) -> str:
        self._require_repository()
        return self._git("rev-parse", "--verify", "HEAD^{commit}").stdout.strip()

    def current_branch(self) -> str | None:
        """Ramo della copia di lavoro; None con HEAD staccata."""
        done = self._git("symbolic-ref", "--quiet", "--short", "HEAD", check=False)
        return done.stdout.strip() if done.returncode == 0 else None

    def is_clean(self, *, untracked: bool = False) -> bool:
        mode = "--untracked-files=" + ("normal" if untracked else "no")
        return not self._git("status", "--porcelain", mode).stdout.strip()

    # ── percorsi ──

    def _paths(self, proposal_id: str) -> tuple[Path, Path, str]:
        if not _PROPOSAL_ID.fullmatch(proposal_id):
            raise WorkspaceError("invalid_proposal_id")
        path = (self.workspaces_dir / proposal_id).resolve()
        if path.parent != self.workspaces_dir:
            raise WorkspaceError("path_outside_workspaces_dir")
        lease = self.workspaces_dir / f"{proposal_id}.lease"
        return path, lease, f"{BRANCH_NAMESPACE}/{proposal_id}"

    def lease(self, proposal_id: str) -> WorkspaceLease | None:
        """Lease registrato su disco per la proposta, se esiste."""
        _, lease_file, _ = self._paths(proposal_id)
        try:
            data = json.loads(lease_file.read_text(encoding="utf-8"))
            return WorkspaceLease(
                data["proposal_id"],
                Path(data["path"]),
                data["branch"],
                data["base_sha"],
                datetime.fromisoformat(data["created_at"]),
            )
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise WorkspaceError("lease_unreadable") from error

    # ── ciclo di vita ──

    def create(self, proposal_id: str, base_sha: str) -> WorkspaceLease:
        """Crea il worktree sul ramo temporaneo della proposta, a partire da ``base_sha``.

        Prima controlla: repository valida e senza modifiche tracciate in sospeso, base
        esistente, nessun lease, worktree o ramo già presenti (conflitto, mai riuso).
        """
        path, lease_file, branch = self._paths(proposal_id)
        if not _SHA.fullmatch(base_sha):
            raise WorkspaceError("invalid_base")
        self._require_repository()
        if self._git(
            "rev-parse", "--verify", "--quiet", f"{base_sha}^{{commit}}", check=False
        ).returncode:
            raise WorkspaceError("base_not_found")
        if not self.is_clean():
            raise WorkspaceError("repository_dirty")
        if not self._git(
            "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False
        ).returncode:
            raise WorkspaceError("branch_exists", branch, conflict=True)
        private_dir(self.workspaces_dir)
        lease = WorkspaceLease(proposal_id, path, branch, base_sha, self._clock())
        # scrittura atomica: il lease compare già completo, o non compare affatto
        draft = lease_file.with_name(f"{lease_file.name}.{os.getpid()}.tmp")
        try:
            fd = open_private(draft, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(lease.to_json(), handle)
            os.link(draft, lease_file)
        except FileExistsError:
            raise WorkspaceError("lease_conflict", proposal_id, conflict=True) from None
        except OSError as error:
            raise WorkspaceError("workspaces_dir_unwritable") from error
        finally:
            draft.unlink(missing_ok=True)
        try:
            if path.exists():
                raise WorkspaceError("workspace_exists", proposal_id, conflict=True)
            self._git("worktree", "add", "-b", branch, str(path), base_sha)
        except WorkspaceError:
            lease_file.unlink(missing_ok=True)
            raise
        return lease

    def _active(self, lease: WorkspaceLease) -> Path:
        path, lease_file, _ = self._paths(lease.proposal_id)
        if lease.path != path or not lease_file.exists():
            raise WorkspaceError("invalid_lease")
        if not path.is_dir() or not (path / ".git").is_file():
            raise WorkspaceError("workspace_missing")
        return path

    def tree(self, lease: WorkspaceLease) -> str:
        """Hash dell'albero del workspace com'è adesso (indice del solo worktree)."""
        path = self._active(lease)
        self._git("add", "-A", cwd=path)
        return self._git("write-tree", cwd=path).stdout.strip()

    def apply_patch(self, lease: WorkspaceLease, diff: str) -> str:
        """Applica il diff nel workspace (prima ``--check``) e restituisce il nuovo albero."""
        path = self._active(lease)
        if not self._applies(diff, path):
            raise WorkspaceError("patch_does_not_apply")
        self._git("apply", "-", cwd=path, stdin=diff)
        return self.tree(lease)

    def _applies(self, diff: str, cwd: Path | None = None) -> bool:
        """Il diff si applica E git tocca esattamente i file che il controllo della
        proposta ha visto: se i due elenchi divergono, il diff non è quello dichiarato."""
        from monthasdevmind.autonomy.proposals import ProposalError, parse_unified_diff

        try:
            declared = sorted(name for name, _ in parse_unified_diff(diff))
        except ProposalError:
            return False
        if self._git(
            "apply", "--check", "-", cwd=cwd, stdin=diff, check=False
        ).returncode:
            return False
        stat = self._git(
            "apply", "--numstat", "-z", "-", cwd=cwd, stdin=diff, check=False
        )
        if stat.returncode:
            return False
        seen = sorted(
            entry.split("\t", 2)[2]
            for entry in stat.stdout.split("\0")
            if entry.count("\t") >= 2
        )
        return seen == declared

    def changed_files(self, lease: WorkspaceLease) -> tuple[tuple[str, str], ...]:
        """(percorso, create|update|delete) rispetto alla base, dopo ``tree``."""
        path = self._active(lease)
        out = self._git(
            "diff",
            "--cached",
            "--name-status",
            "--no-renames",
            "-z",
            lease.base_sha,
            cwd=path,
        ).stdout
        kinds = {"A": "create", "M": "update", "D": "delete"}
        fields = out.split("\0")
        # con -z i nomi arrivano tali e quali (niente virgolette né sequenze ottali)
        changed = [
            (name, kinds.get(status[:1], "update"))
            for status, name in zip(fields[0::2], fields[1::2], strict=False)
        ]
        return tuple(sorted(changed))

    def inspect(self, proposal_id: str) -> IsolatedWorkspace | None:
        lease = self.lease(proposal_id)
        if lease is None:
            return None
        if not lease.path.is_dir():
            return IsolatedWorkspace(lease, WorkspaceState.BLOCKED, None)
        return IsolatedWorkspace(lease, WorkspaceState.ACTIVE, self.tree(lease))

    def cleanup(
        self,
        proposal_id: str,
        *,
        expected_tree: str | None = None,
        discard: bool = False,
    ) -> CleanupResult:
        """Rimuove worktree, ramo temporaneo e lease. Idempotente.

        Il workspace è «pulito» se il suo albero è quello atteso (``expected_tree``, cioè
        quanto registrato dopo l'applicazione, oppure la base). Se qualcuno ci ha lavorato
        dentro, l'albero è diverso: resta ``blocked`` finché non arriva ``discard=True``.
        """
        path, lease_file, branch = self._paths(proposal_id)
        try:
            lease = self.lease(proposal_id)
        except WorkspaceError:
            # lease illeggibile: non si sa cosa c'era, quindi si toglie solo su richiesta
            if not discard:
                return CleanupResult(WorkspaceState.BLOCKED, "lease_unreadable", False)
            lease = None
        if lease is None and not path.exists() and not lease_file.exists():
            return CleanupResult(WorkspaceState.CLEANED, "already_clean", False)
        self._require_repository()
        if lease is None and path.is_dir() and not discard:
            # una cartella senza lease non è verificabile: non si cancella da sola
            return CleanupResult(WorkspaceState.BLOCKED, "workspace_dirty", False)
        if lease is not None and path.is_dir() and not discard:
            if expected_tree is None:
                expected_tree = self._git(
                    "rev-parse", f"{lease.base_sha}^{{tree}}"
                ).stdout.strip()
            if self.tree(lease) != expected_tree:
                return CleanupResult(WorkspaceState.BLOCKED, "workspace_dirty", False)
        if path.exists():
            self._git("worktree", "remove", "--force", str(path))
        self._git("worktree", "prune")
        if not self._git(
            "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False
        ).returncode:
            self._git("branch", "-D", branch)
        lease_file.unlink(missing_ok=True)
        return CleanupResult(WorkspaceState.CLEANED, "removed", True)

    # ── unica uscita verso la copia di lavoro (autorizzata da F036) ──

    def repository_tree(self) -> str:
        """Albero della copia di lavoro principale, calcolato su un indice temporaneo:
        l'indice vero non viene toccato."""
        index = self.workspaces_dir / f".index-{os.getpid()}"
        private_dir(self.workspaces_dir)
        env = {"GIT_INDEX_FILE": str(index)}
        try:
            self._git("add", "-A", env=env)
            return self._git("write-tree", env=env).stdout.strip()
        finally:
            index.unlink(missing_ok=True)

    def check_applies(self, diff: str) -> bool:
        return self._applies(diff)

    def apply_to_repository(self, diff: str) -> None:
        """Porta il diff nella copia di lavoro, senza ``add`` né commit. Chi chiama deve
        avere già consumato un grant F036 legato a questo diff e a questa base."""
        if not self._applies(diff):
            raise WorkspaceError("patch_does_not_apply")
        self._git("apply", "-", stdin=diff)
