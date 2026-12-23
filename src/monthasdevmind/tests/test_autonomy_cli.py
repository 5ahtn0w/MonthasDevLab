"""E07 — comando ``autonomy``: il percorso intero e i suoi rifiuti, su una repository vera."""

import json
import sys

import pytest

from monthasdevmind.autonomy import testing as autonomy_testing
from monthasdevmind.cli import ExitCode, main
from monthasdevmind.cli_recommendations import project_id
from monthasdevmind.private_fs import private_dir
from monthasdevmind.recommendations.generator import GenerationResult
from monthasdevmind.recommendations.history import RecommendationRepository
from monthasdevmind.tests.support_autonomy import PATCH, git, make_repo
from monthasdevmind.tests.test_autonomy_proposals import rec

# pytest vero, lanciato dall'interprete dei test; -B perché i file compilati non sporchino
# la copia isolata. KO punta a un percorso che non esiste: pytest esce con errore.
RUNNER = (sys.executable, "-B", "-m", "pytest")
OK = " ".join((*RUNNER, "-q", "-p", "no:cacheprovider"))
KO = f"{OK} manca"


@pytest.fixture
def env(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    root, sha = make_repo(tmp_path)
    state = tmp_path / "state"
    private_dir(state)
    history = RecommendationRepository(
        state / "recommendations.sqlite", project_id=project_id(root)
    )
    summary = history.record_snapshot(
        GenerationResult("snap", (rec(),), (), True, {}), actor="t", origin="test"
    )
    (stream,) = summary.created

    class Executor(autonomy_testing.TestExecutor):
        __test__ = False

        def __init__(self, **kw):
            super().__init__(allowlist=(RUNNER,), **kw)

    monkeypatch.setattr(autonomy_testing, "TestExecutor", Executor)
    patch = tmp_path / "modifica.diff"
    patch.write_text(PATCH, encoding="utf-8")

    def cli(*argv, json_out=True):
        args = ["autonomy", *argv, "--repository", str(root), "--state-dir", str(state)]
        code = main(args + (["--json"] if json_out else []))
        out = capsys.readouterr().out
        return code, (json.loads(out) if json_out and out.strip() else out)

    def accept():
        history.append(stream, "accepted", expected_version=1, actor="t", origin="test")

    return {
        "root": root,
        "sha": sha,
        "state": state,
        "stream": stream,
        "patch": str(patch),
        "cli": cli,
        "accept": accept,
        "history": history,
        "tmp": tmp_path,
    }


def propose(env, *extra, test=OK):
    code, doc = env["cli"](
        "propose",
        "--recommendation",
        env["stream"],
        "--patch",
        env["patch"],
        "--test",
        test,
        *extra,
    )
    return code, doc


def snapshot(root):
    return (
        git(root, "rev-parse", "HEAD"),
        git(root, "status", "--porcelain"),
        git(root, "branch", "--list"),
        (root / "pkg" / "mod.py").read_text(encoding="utf-8"),
    )


def test_full_path_stops_for_a_human_and_applies_only_with_a_grant(env):
    cli, root = env["cli"], env["root"]
    before = snapshot(root)
    env["accept"]()
    code, doc = propose(env)
    assert code == ExitCode.OK and doc["status"] == "ready"
    pid = doc["proposal"]["id"]
    assert snapshot(root) == before  # la proposta non scrive nulla

    code, _ = cli("run", "--id", pid)
    assert code == ExitCode.USAGE  # spento di default
    code, run = cli("run", "--id", pid, "--enable", "--baseline")
    assert code == ExitCode.OK
    assert run["validation"]["recommendation"] == "ready_for_review"
    assert run["changed_files"] == [
        ["pkg/mod.py", "update"],
        ["tests/test_mod.py", "create"],
    ]
    assert run["tests"]["passed"] is True
    # sulla base il test nuovo non esiste ancora: pytest non raccoglie nulla ed esce con errore
    assert run["baseline"]["passed"] is False
    assert [c["argv"][1] for c in run["git_commands"]].count("commit") == 0
    assert (root / "pkg" / "mod.py").read_text(encoding="utf-8").endswith("return 1\n")
    assert git(root, "status", "--porcelain") == ""

    code, shown = cli("show", "--id", pid)
    assert shown["state"] == "approval_pending"
    assert cli("apply", "--id", pid, "--enable")[0] == ExitCode.POLICY_DENIED
    assert (
        cli("decide", "--id", pid, "--decision", "approve")[0] == ExitCode.POLICY_DENIED
    )
    assert (root / "pkg" / "mod.py").read_text(encoding="utf-8").endswith("return 1\n")

    code, decision = cli(
        "decide", "--id", pid, "--decision", "approve", "--actor", "ada"
    )
    assert code == ExitCode.OK and decision["decision"] == "approve"
    assert "nonce" not in json.dumps(decision)  # il permesso non esce dal registro
    code, shown = cli("show", "--id", pid)
    assert "nonce" not in json.dumps(shown["approval"]["events"])

    code, applied = cli("apply", "--id", pid, "--enable")
    assert code == ExitCode.OK and applied["verified"] is True
    assert (root / "pkg" / "mod.py").read_text(encoding="utf-8").endswith("return 2\n")
    assert (root / "tests" / "test_mod.py").exists()
    assert git(root, "rev-parse", "HEAD") == env["sha"]  # nessun commit
    assert git(root, "diff", "--cached", "--name-only") == ""  # nulla in stage
    assert cli("apply", "--id", pid, "--enable")[0] != ExitCode.OK  # monouso

    code, cleaned = cli("cleanup", "--id", pid)
    assert code == ExitCode.OK and cleaned["removed"] is True
    assert cli("cleanup", "--id", pid)[1]["reason"] == "already_clean"
    assert "monthasdevmind/proposal" not in git(root, "branch", "--list")
    code, listed = cli("list")
    assert [(i["id"], i["state"]) for i in listed["items"]] == [(pid, "applied")]


def test_propose_refusals(env):
    cli = env["cli"]
    code, doc = propose(env)
    assert (
        code == ExitCode.POLICY_DENIED
        and doc["reason"] == "recommendation_not_accepted"
    )
    env["accept"]()
    assert cli("propose")[0] == ExitCode.USAGE
    assert cli("propose", "--recommendation", "rh-inesistente")[0] == ExitCode.USAGE
    bad = env["tmp"] / "bad.diff"
    bad.write_text(PATCH.replace("b/pkg/mod.py\n@@", "b/../x.py\n@@"), encoding="utf-8")
    code, _ = cli("propose", "--recommendation", env["stream"], "--patch", str(bad))
    assert code == ExitCode.USAGE
    code, _ = cli("propose", "--recommendation", env["stream"], "--patch", "manca.diff")
    assert code == ExitCode.USAGE
    code, plan = cli("propose", "--recommendation", env["stream"])
    assert code == ExitCode.PARTIAL and plan["status"] == "plan_only"
    code, _ = cli("run", "--id", plan["proposal"]["id"], "--enable")
    assert code == ExitCode.USAGE  # senza diff non è eseguibile
    assert cli("list")[1]["total"] == 1


def test_failing_tests_block_and_blocked_validation_cannot_be_approved(env):
    cli = env["cli"]
    env["accept"]()
    pid = propose(env, test=KO)[1]["proposal"]["id"]
    code, run = cli("run", "--id", pid, "--enable")
    assert code == ExitCode.PARTIAL
    assert run["validation"]["recommendation"] == "blocked"
    assert "tests" in run["validation"]["blockers"] or run["validation"]["unknown"]
    code, _ = cli("decide", "--id", pid, "--decision", "approve", "--actor", "ada")
    assert code == ExitCode.POLICY_DENIED
    code, _ = cli("decide", "--id", pid, "--decision", "reject", "--actor", "ada")
    assert code == ExitCode.OK
    assert cli("apply", "--id", pid, "--enable")[0] == ExitCode.POLICY_DENIED
    assert cli("show", "--id", pid)[1]["state"] == "approval_rejected"
    assert git(env["root"], "status", "--porcelain") == ""


def test_run_refuses_stale_base_dirty_repository_and_second_workspace(env):
    cli, root = env["cli"], env["root"]
    env["accept"]()
    pid = propose(env)[1]["proposal"]["id"]
    (root / "pkg" / "mod.py").write_text("def f():\n    return 7\n", encoding="utf-8")
    assert cli("run", "--id", pid, "--enable")[0] == ExitCode.CONFIGURATION
    git(root, "checkout", "--", ".")
    assert cli("run", "--id", pid, "--enable")[0] == ExitCode.OK
    assert cli("run", "--id", pid, "--enable")[0] == ExitCode.POLICY_DENIED
    git(root, "commit", "-q", "--allow-empty", "-m", "avanti")
    assert cli("run", "--id", pid, "--enable")[0] == ExitCode.SOURCE_CHANGED
    cli("decide", "--id", pid, "--decision", "approve", "--actor", "ada")
    assert cli("apply", "--id", pid, "--enable")[0] == ExitCode.SOURCE_CHANGED
    assert (root / "pkg" / "mod.py").read_text(encoding="utf-8").endswith("return 1\n")


def test_patch_that_does_not_apply_leaves_no_workspace_behind(env):
    cli = env["cli"]
    env["accept"]()
    wrong = env["tmp"] / "wrong.diff"
    wrong.write_text(PATCH.replace("return 1", "return 99"), encoding="utf-8")
    _, doc = cli("propose", "--recommendation", env["stream"], "--patch", str(wrong))
    pid = doc["proposal"]["id"]
    assert cli("run", "--id", pid, "--enable")[0] == ExitCode.CONFIGURATION
    assert "monthasdevmind/proposal" not in git(env["root"], "branch", "--list")
    assert cli("cleanup", "--id", pid)[1]["reason"] == "already_clean"


def test_cleanup_keeps_manual_work_until_discard_and_revoke_kills_the_grant(env):
    cli = env["cli"]
    env["accept"]()
    pid = propose(env)[1]["proposal"]["id"]
    _, run = cli("run", "--id", pid, "--enable")
    workspace = run["workspace"]["path"]
    cli("decide", "--id", pid, "--decision", "approve", "--actor", "ada")
    assert cli("revoke", "--id", pid)[0] == ExitCode.POLICY_DENIED  # serve un nome
    assert cli("revoke", "--id", pid, "--actor", "ada")[1]["revoked"] == 1
    assert cli("apply", "--id", pid, "--enable")[0] == ExitCode.POLICY_DENIED
    with open(f"{workspace}/appunti.txt", "w", encoding="utf-8") as handle:
        handle.write("a mano\n")
    code, blocked = cli("cleanup", "--id", pid)
    assert code == ExitCode.POLICY_DENIED and blocked["reason"] == "workspace_dirty"
    assert cli("cleanup", "--id", pid, "--discard")[1]["removed"] is True


def test_text_output_tells_the_next_step(env):
    cli = env["cli"]
    env["accept"]()
    code, text = cli(
        "propose",
        "--recommendation",
        env["stream"],
        "--patch",
        env["patch"],
        "--test",
        OK,
        json_out=False,
    )
    assert code == ExitCode.OK and "Nulla è stato applicato" in text
    pid = text.split()[1]
    code, text = cli("run", "--id", pid, "--enable", json_out=False)
    assert "PRONTA PER LA REVISIONE" in text and "Fermo in attesa" in text
    code, text = cli("show", "--id", pid, json_out=False)
    assert "Approvazione" in text and "pending" in text


def test_grant_of_an_earlier_run_cannot_apply_after_a_later_rejection(env):
    cli, root = env["cli"], env["root"]
    env["accept"]()
    pid = propose(env)[1]["proposal"]["id"]
    assert cli("run", "--id", pid, "--enable")[0] == ExitCode.OK
    cli("decide", "--id", pid, "--decision", "approve", "--actor", "ada")
    cli("cleanup", "--id", pid)
    assert cli("run", "--id", pid, "--enable")[0] == ExitCode.OK  # giro nuovo
    assert cli("apply", "--id", pid, "--enable")[0] == ExitCode.POLICY_DENIED
    cli("decide", "--id", pid, "--decision", "reject", "--actor", "ada")
    assert cli("apply", "--id", pid, "--enable")[0] == ExitCode.POLICY_DENIED
    assert (root / "pkg" / "mod.py").read_text(encoding="utf-8").endswith("return 1\n")


def test_interrupted_run_leaves_no_workspace_behind(env, monkeypatch):
    from monthasdevmind.autonomy.validation import ChangeValidator

    cli = env["cli"]
    env["accept"]()
    pid = propose(env)[1]["proposal"]["id"]

    def interrupted(self, *a, **kw):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(ChangeValidator, "validate", interrupted)
        with pytest.raises(KeyboardInterrupt):
            cli("run", "--id", pid, "--enable")
    assert "monthasdevmind/proposal" not in git(env["root"], "branch", "--list")
    assert cli("run", "--id", pid, "--enable")[0] == ExitCode.OK  # si può ripartire


def test_patch_must_be_a_regular_file(env):
    env["accept"]()
    code, _ = env["cli"](
        "propose", "--recommendation", env["stream"], "--patch", "/dev/zero"
    )
    assert code == ExitCode.USAGE


def test_withdrawn_recommendation_stops_run_and_apply(env):
    """Revisione del 23/12: lo stato della raccomandazione era letto solo da propose.
    Approvata la modifica e poi ritirata la raccomandazione, apply scriveva lo stesso."""
    cli, root, history = env["cli"], env["root"], env["history"]
    env["accept"]()
    pid = propose(env)[1]["proposal"]["id"]
    assert cli("run", "--id", pid, "--enable")[0] == ExitCode.OK
    cli("decide", "--id", pid, "--decision", "approve", "--actor", "ada")
    before = snapshot(root)
    history.append(
        env["stream"], "dismissed", expected_version=2, actor="ada", origin="test"
    )
    code, doc = cli("apply", "--id", pid, "--enable")
    assert code == ExitCode.POLICY_DENIED
    assert "recommendation_not_accepted" in json.dumps(doc)
    assert snapshot(root) == before  # niente scritto nella copia di lavoro
    cli("cleanup", "--id", pid)
    assert cli("run", "--id", pid, "--enable")[0] == ExitCode.POLICY_DENIED


def test_still_accepted_recommendation_applies(env):
    """L'innocente: stessa strada senza ritiro, apply passa."""
    cli, root = env["cli"], env["root"]
    env["accept"]()
    pid = propose(env)[1]["proposal"]["id"]
    assert cli("run", "--id", pid, "--enable")[0] == ExitCode.OK
    cli("decide", "--id", pid, "--decision", "approve", "--actor", "ada")
    assert cli("apply", "--id", pid, "--enable")[0] == ExitCode.OK
    assert (root / "pkg" / "mod.py").read_text(encoding="utf-8").endswith("return 2\n")


def test_prepare_pr_only_after_approval_and_no_network(env, monkeypatch):
    import socket
    import subprocess
    from pathlib import Path

    cli = env["cli"]
    env["accept"]()
    pid = propose(env)[1]["proposal"]["id"]
    args = ("prepare-pr", "--id", pid)
    assert cli(*args)[0] == ExitCode.POLICY_DENIED
    code, run = cli("run", "--id", pid, "--enable", "--baseline")
    assert code == 0
    path = Path(run["workspace"]["path"])
    before = snapshot(env["root"]), snapshot(path)
    code, denied = cli(*args)
    assert (
        code == ExitCode.POLICY_DENIED
        and denied["error"]["kind"] == "no_valid_grant"
        and "body" not in denied
    )
    assert cli("decide", "--id", pid, "--decision", "approve", "--actor", "ada")[0] == 0
    popen = subprocess.Popen
    seen = []

    def local(argv, *a, **kw):
        assert argv[0] == "git" and argv[1] in {
            "rev-parse",
            "symbolic-ref",
            "status",
            "diff",
        }
        assert kw["env"]["GIT_ALLOW_PROTOCOL"] == ""
        seen.append(argv[1])
        return popen(argv, *a, **kw)

    with monkeypatch.context() as guard:
        guard.setattr(subprocess, "Popen", local)
        guard.setattr(
            socket, "socket", lambda *a, **kw: pytest.fail("unexpected network")
        )
        code, draft = cli(*args)
        assert code == 0 and draft["dry_run"]
        assert cli(*args) == (code, draft)
        assert draft["body"] in cli(*args, json_out=False)[1]
    assert "diff" in seen
    assert before == (snapshot(env["root"]), snapshot(path))
    assert draft["head"] == run["workspace"]["branch"]
    assert draft["base_sha"] == env["sha"] and draft["head_tree"] == run["head_tree"]
    assert draft["commits"] == [draft["title"]]
    assert len(draft["checks"]) == len(run["validation"]["checks"]) == 9
    for check in run["validation"]["checks"]:
        assert f"{check['id']} [{check['status']}]" in draft["body"]
    for part in [
        "## Scopo",
        "## Modifiche",
        "## Rischi",
        "## Checklist",
        "## Riferimenti",
        "## Ripristino",
        "pkg/mod.py",
        "Base #1: failed",
        "Proposta #1: passed",
    ]:
        assert part in draft["body"]
    assert all(
        x not in json.dumps(draft) for x in ("nonce", "stdout", "stderr", str(path))
    )
    (path / "extra").write_text("extra")
    assert cli(*args)[0] == ExitCode.POLICY_DENIED
    assert cli("show", "--id", pid)[1]["state"] == "approval_approved"
    assert cli("revoke", "--id", pid, "--actor", "ada")[0] == 0
    assert cli(*args)[0] == ExitCode.POLICY_DENIED


def test_prepare_pr_validation_and_scope(env):
    from pathlib import Path

    from monthasdevmind.autonomy.store import AutonomyStore

    env["accept"]()
    cli = env["cli"]
    pid = propose(env)[1]["proposal"]["id"]
    run = cli("run", "--id", pid, "--enable")[1]
    assert cli("decide", "--id", pid, "--decision", "approve", "--actor", "ada")[0] == 0
    args = ("prepare-pr", "--id", pid)
    store = AutonomyStore(
        env["state"] / "autonomy.sqlite", project_id=project_id(env["root"])
    )
    assert cli(*args)[0] == 0
    for change in (
        {"validation": {**run["validation"], "blockers": ["tests"]}},
        {"approval_request": "other"},
        {"tree_after_tests": "bad"},
        {"validation": {**run["validation"], "residual_risks": ["extra"]}},
        {"validation": {}},
    ):
        store.put("run", pid, {**run, **change})
        code, denied = cli(*args)
        assert code == ExitCode.POLICY_DENIED and "body" not in denied
    store.put("run", pid, run)
    assert cli(*args)[0] == 0
    path = Path(run["workspace"]["path"])
    (path / "pkg/mod.py").write_text("changed")
    assert cli(*args)[0] == ExitCode.POLICY_DENIED
    git(path, "add", "pkg/mod.py")
    assert cli(*args)[0] == ExitCode.POLICY_DENIED


def test_prepare_pr_redaction_branch_and_consumption(env):
    cli = env["cli"]
    env["accept"]()
    pid = propose(env, "--intent", "Modifica test token=hidden-demo")[1]["proposal"][
        "id"
    ]
    assert cli("run", "--id", pid, "--enable")[0] == 0
    assert cli("decide", "--id", pid, "--decision", "approve", "--actor", "ada")[0] == 0
    args = ("prepare-pr", "--id", pid)
    code, draft = cli(*args)
    assert code == 0 and "hidden-demo" not in json.dumps(draft)
    root = env["root"]
    branch = git(root, "branch", "--show-current").strip()
    git(root, "switch", "-c", "other")
    assert cli(*args)[1]["error"]["kind"] == "branch_mismatch"
    git(root, "switch", branch)
    assert cli(*args)[0] == 0
    assert cli("apply", "--enable", "--id", pid)[0] == 0
    assert cli(*args)[1]["error"]["kind"] == "no_valid_grant"
