"""F033 — workspace isolato: creazione, conflitti, percorsi, pulizia nei due versi."""

import subprocess
from datetime import UTC, datetime

import pytest

from monthasdevmind.autonomy.workspace import (
    BRANCH_NAMESPACE,
    WorkspaceError,
    WorkspaceManager,
    WorkspaceState,
)
from monthasdevmind.tests.support_autonomy import PATCH, git, make_repo

PID = "cp-0123456789abcdef"
NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


@pytest.fixture
def env(tmp_path):
    root, sha = make_repo(tmp_path)
    manager = WorkspaceManager(root, tmp_path / "ws", clock=lambda: NOW)
    return root, sha, manager


def main_fingerprint(root):
    return (
        git(root, "rev-parse", "HEAD"),
        git(root, "status", "--porcelain"),
        git(root, "symbolic-ref", "HEAD"),
        (root / "pkg" / "mod.py").read_text(encoding="utf-8"),
    )


def test_create_makes_worktree_on_temporary_branch_and_leaves_main_untouched(env):
    root, sha, manager = env
    before = main_fingerprint(root)
    lease = manager.create(PID, sha)
    assert lease.branch == f"{BRANCH_NAMESPACE}/{PID}" and lease.base_sha == sha
    assert lease.path.parent == manager.workspaces_dir
    assert (lease.path / "pkg" / "mod.py").exists()
    assert git(lease.path, "symbolic-ref", "--short", "HEAD") == lease.branch
    assert main_fingerprint(root) == before
    assert manager.lease(PID) == lease
    assert all(c.argv[0] == "git" for c in manager.commands)
    assert ("git", "worktree", "add", "-b", lease.branch, str(lease.path), sha) in [
        c.argv for c in manager.commands
    ]


def test_apply_patch_changes_only_the_workspace(env):
    root, sha, manager = env
    before = main_fingerprint(root)
    lease = manager.create(PID, sha)
    base_tree = manager.tree(lease)
    head_tree = manager.apply_patch(lease, PATCH)
    assert head_tree != base_tree and manager.tree(lease) == head_tree
    assert manager.changed_files(lease) == (
        ("pkg/mod.py", "update"),
        ("tests/test_mod.py", "create"),
    )
    assert main_fingerprint(root) == before
    assert not (root / "tests").exists()
    assert (
        git(root, "log", "--oneline", "--all").count("\n") == 0
    )  # nessun commit nuovo


def test_apply_patch_that_does_not_apply_is_refused_and_workspace_stays_at_base(env):
    _, sha, manager = env
    lease = manager.create(PID, sha)
    base_tree = manager.tree(lease)
    with pytest.raises(WorkspaceError, match="patch_does_not_apply"):
        manager.apply_patch(lease, PATCH.replace("return 1", "return 99"))
    assert manager.tree(lease) == base_tree


def test_create_refuses_missing_base_dirty_repository_and_bad_ids(env):
    root, sha, manager = env
    with pytest.raises(WorkspaceError, match="base_not_found"):
        manager.create(PID, "f" * 40)
    with pytest.raises(WorkspaceError, match="invalid_base"):
        manager.create(PID, "main")
    for bad in ("../fuori", "cp-xyz", "cp-0123456789abcdef/..", ""):
        with pytest.raises(WorkspaceError, match="invalid_proposal_id"):
            manager.create(bad, sha)
    (root / "pkg" / "mod.py").write_text("sporco\n", encoding="utf-8")
    with pytest.raises(WorkspaceError, match="repository_dirty"):
        manager.create(PID, sha)
    assert (
        manager.lease(PID) is None and not manager.workspaces_dir.joinpath(PID).exists()
    )


def test_workspaces_dir_inside_repository_is_refused(tmp_path):
    root, _ = make_repo(tmp_path)
    with pytest.raises(WorkspaceError, match="workspaces_dir_inside_repository"):
        WorkspaceManager(root, root / "ws")
    with pytest.raises(WorkspaceError, match="workspaces_dir_inside_repository"):
        WorkspaceManager(root, root)


def test_second_lease_on_same_proposal_is_a_conflict(env):
    _, sha, manager = env
    manager.create(PID, sha)
    with pytest.raises(WorkspaceError) as caught:
        manager.create(PID, sha)
    assert caught.value.conflict and caught.value.code == "branch_exists"


def test_stale_lease_file_alone_is_a_conflict(env):
    _, sha, manager = env
    manager.workspaces_dir.mkdir(parents=True)
    (manager.workspaces_dir / f"{PID}.lease").write_text("{}", encoding="utf-8")
    with pytest.raises(WorkspaceError) as caught:
        manager.create(PID, sha)
    assert caught.value.conflict and caught.value.code == "lease_conflict"


def test_not_a_repository_and_git_missing_are_distinct_errors(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(WorkspaceError, match="not_a_repository"):
        WorkspaceManager(plain, tmp_path / "ws").head()

    def no_git(args, cwd, stdin, env):
        raise FileNotFoundError("git")

    with pytest.raises(WorkspaceError, match="git_unavailable"):
        WorkspaceManager(plain, tmp_path / "ws", runner=no_git).head()

    def slow(args, cwd, stdin, env):
        raise subprocess.TimeoutExpired("git", 1)

    with pytest.raises(WorkspaceError, match="git_timeout"):
        WorkspaceManager(plain, tmp_path / "ws", runner=slow).head()


def test_git_subcommands_outside_allowlist_are_refused(env):
    _, _, manager = env
    for command in ("commit", "push", "merge", "checkout", "reset"):
        with pytest.raises(WorkspaceError, match="git_command_not_allowed"):
            manager._git(command)
    assert manager.commands == []


def test_cleanup_clean_removes_everything_and_is_idempotent(env):
    root, sha, manager = env
    lease = manager.create(PID, sha)
    head_tree = manager.apply_patch(lease, PATCH)
    result = manager.cleanup(PID, expected_tree=head_tree)
    assert (result.state, result.removed) == (WorkspaceState.CLEANED, True)
    assert not lease.path.exists() and manager.lease(PID) is None
    assert git(root, "branch", "--list", lease.branch) == ""
    again = manager.cleanup(PID, expected_tree=head_tree)
    assert (again.state, again.reason, again.removed) == (
        WorkspaceState.CLEANED,
        "already_clean",
        False,
    )
    manager.create(PID, sha)  # dopo la pulizia la proposta può avere un workspace nuovo


def test_cleanup_dirty_is_blocked_until_discard(env):
    _, sha, manager = env
    lease = manager.create(PID, sha)
    head_tree = manager.apply_patch(lease, PATCH)
    (lease.path / "appunti.txt").write_text("lavoro a mano\n", encoding="utf-8")
    blocked = manager.cleanup(PID, expected_tree=head_tree)
    assert (blocked.state, blocked.reason, blocked.removed) == (
        WorkspaceState.BLOCKED,
        "workspace_dirty",
        False,
    )
    assert (lease.path / "appunti.txt").exists()
    assert manager.cleanup(PID, expected_tree=head_tree, discard=True).removed
    assert not lease.path.exists()


def test_cleanup_without_expected_tree_compares_with_base(env):
    _, sha, manager = env
    lease = manager.create(PID, sha)
    manager.apply_patch(lease, PATCH)
    assert manager.cleanup(PID).reason == "workspace_dirty"
    assert manager.cleanup(PID, discard=True).removed


def test_inspect_reports_state_and_tree(env):
    _, sha, manager = env
    assert manager.inspect(PID) is None
    lease = manager.create(PID, sha)
    view = manager.inspect(PID)
    assert view.state is WorkspaceState.ACTIVE and view.tree == manager.tree(lease)
    assert view.to_json()["branch"] == lease.branch


def test_repository_tree_does_not_touch_the_real_index_and_apply_matches_workspace(env):
    root, sha, manager = env
    lease = manager.create(PID, sha)
    head_tree = manager.apply_patch(lease, PATCH)
    assert manager.repository_tree() != head_tree
    assert manager.check_applies(PATCH)
    manager.apply_to_repository(PATCH)
    assert manager.repository_tree() == head_tree
    assert git(root, "diff", "--cached", "--name-only") == ""  # nulla in stage
    assert git(root, "rev-parse", "HEAD") == sha  # nessun commit
    assert not manager.check_applies(PATCH)  # già applicato: non si riapplica


# ── difetti trovati in revisione ──


def test_patch_that_touches_other_files_than_declared_is_not_applied(env, monkeypatch):
    from monthasdevmind.autonomy import proposals

    _root, sha, manager = env
    lease = manager.create("cp-" + "a" * 16, sha)
    # anche se il controllo della proposta sbagliasse elenco, git fa da secondo metro
    with monkeypatch.context() as patch:
        patch.setattr(
            proposals, "parse_unified_diff", lambda diff: (("pkg/mod.py", "update"),)
        )
        with pytest.raises(WorkspaceError) as error:
            manager.apply_patch(lease, PATCH)
        assert error.value.code == "patch_does_not_apply"
        assert manager.check_applies(PATCH) is False
    assert manager.check_applies(PATCH) is True
    assert manager.apply_patch(lease, PATCH)


def test_empty_lease_blocks_until_discard_and_then_frees_the_proposal(env):
    _root, sha, manager = env
    pid = "cp-" + "b" * 16
    manager.workspaces_dir.mkdir(parents=True, exist_ok=True)
    lease_file = manager._paths(pid)[1]
    lease_file.write_text("", encoding="utf-8")  # crash a metà scrittura
    assert manager.cleanup(pid).reason == "lease_unreadable"
    assert lease_file.exists()
    assert manager.cleanup(pid, discard=True).removed is True
    assert manager.create(pid, sha).proposal_id == pid


def test_directory_without_lease_is_not_removed_without_discard(env):
    _root, sha, manager = env
    pid = "cp-" + "c" * 16
    lease = manager.create(pid, sha)
    (lease.path / "appunti.txt").write_text("a mano\n", encoding="utf-8")
    manager._paths(pid)[1].unlink()
    assert manager.cleanup(pid).reason == "workspace_dirty"
    assert (lease.path / "appunti.txt").exists()
    assert manager.cleanup(pid, discard=True).removed is True


def test_changed_files_keep_non_ascii_names(env):
    _root, sha, manager = env
    lease = manager.create("cp-" + "d" * 16, sha)
    (lease.path / "pkg" / "città.py").write_text("x = 1\n", encoding="utf-8")
    manager.tree(lease)
    assert manager.changed_files(lease) == (("pkg/città.py", "create"),)
