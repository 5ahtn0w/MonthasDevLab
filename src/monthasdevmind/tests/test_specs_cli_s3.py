"""Comando ``specs``: confronto fra versioni (F051), accettazione (F052) e scheletro
di un progetto (F050). L'anteprima non scrive mai; la scrittura vuole una richiesta
esplicita, una destinazione fuori dal repository e l'hash del piano visto."""

import json
import socket
import subprocess
from pathlib import Path

import pytest

from monthasdevmind import cli_specs
from monthasdevmind.cli import ExitCode, main

SPEC = """# Gestionale

## Ordini

- FR-1: il sistema deve creare un ordine dal carrello entro 2 secondi
- AC-1: dato un carrello pieno, quando si conferma, allora FR-1 crea l'ordine
"""
TWO = SPEC + "- FR-2: il sistema deve esportare gli ordini in CSV\n"


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    # su Windows la directory di stato predefinita sta sotto LOCALAPPDATA, non sotto HOME
    monkeypatch.setenv("LOCALAPPDATA", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    repository = tmp_path / "repo"
    (repository / "docs").mkdir(parents=True)
    (repository / "docs" / "app.md").write_text(SPEC, encoding="utf-8")
    return repository


def _run(capsys, repository: Path, *arguments: str, source: Path | None = None):
    source = source or repository / "docs"
    code = main(
        ["specs", *arguments, "--source", str(source), "--repository", str(repository)]
    )
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _json(capsys, repository: Path, *arguments: str, source: Path | None = None):
    code, out, _ = _run(capsys, repository, *arguments, "--json", source=source)
    return code, json.loads(out)


def _tree(root: Path) -> list[str]:
    return sorted(
        p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()
    )


def _ids(capsys, repository: Path) -> dict[str, str]:
    _, document = _json(capsys, repository, "extract")
    return {
        item["explicit_id"]: item["requirement_id"] for item in document["requirements"]
    }


def test_actions_are_listed_in_the_help(capsys):
    assert cli_specs.ACTIONS[-3:] == ("diff", "accept", "bootstrap")
    assert main(["specs", "--help"]) == 0
    out = capsys.readouterr().out
    for word in ("--before", "--destination", "--approve", "--write", "anteprima"):
        assert word in out


# ── diff ────────────────────────────────────────────────────────────────────────────


def _old_version(workspace: Path, text: str) -> Path:
    old = workspace.parent / "prima" / "docs"
    old.mkdir(parents=True)
    (old / "app.md").write_text(text, encoding="utf-8")
    return old


def test_diff_needs_the_previous_version(workspace, capsys):
    code, _, err = _run(capsys, workspace, "diff")
    assert code == ExitCode.USAGE
    assert "diff vuole --before" in err


def test_diff_of_identical_versions_is_clean_and_exits_zero(workspace, capsys):
    old = _old_version(workspace, SPEC)
    code, document = _json(
        capsys, workspace, "diff", "--before", str(old), "--no-record"
    )
    assert code == ExitCode.OK
    assert document["counts"]["unchanged"] == 2 and document["complete"] is True
    assert document["impacted"] == [] and document["needs_decision"] == 0


def test_diff_reports_a_breaking_change_with_its_declared_impact(workspace, capsys):
    old = _old_version(workspace, SPEC)
    ids = _ids(capsys, workspace)
    (workspace / "app.py").write_text(
        f"def crea():\n    # req: {ids['FR-1']}\n    return 1\n", encoding="utf-8"
    )
    (workspace / "docs" / "app.md").write_text(
        TWO.replace("entro 2 secondi", "entro 5 secondi"), encoding="utf-8"
    )
    before = _tree(workspace)
    code, document = _json(capsys, workspace, "diff", "--before", str(old))

    assert code == ExitCode.OK
    assert document["counts"] == {
        "added": 1,
        "ambiguous_match": 0,
        "modified": 1,
        "moved": 0,
        "removed": 0,
        "unchanged": 1,
    }
    modified = next(i for i in document["changes"] if i["change_type"] == "modified")
    assert (modified["severity"], modified["before_id"]) == ("breaking", ids["FR-1"])
    symbols = [i for i in document["impacted"] if i["target_kind"] == "symbol"]
    assert [(i["target_ref"].split("::")[0], i["confidence"]) for i in symbols] == [
        ("app.py", "confirmed")
    ]
    assert len(document["proposed_stale_link_ids"]) == 1
    assert document["before"] == {"complete": True, "documents": 1, "requirements": 2}
    # il confronto non registra nulla: né nel repository né nel registro dei collegamenti
    assert _tree(workspace) == before
    assert not list((workspace.parent / "home").rglob("*.sqlite*"))

    code, out, _ = _run(capsys, workspace, "diff", "--before", str(old))
    assert "modified        breaking" in out and "da decidere a mano: 0" in out
    code, out, _ = _run(capsys, workspace, "diff", "--before", str(old), "--markdown")
    assert "| modified | breaking |" in out


def test_diff_with_an_ambiguous_match_exits_partial(workspace, capsys):
    old = _old_version(
        workspace,
        "# G\n\n## O\n\n- il sistema deve inviare la conferma al cliente via posta\n",
    )
    (workspace / "docs" / "app.md").write_text(
        "# G\n\n## O\n\n- il sistema deve inviare la conferma al cliente via SMS\n"
        "- il sistema deve inviare la conferma al cliente via fax\n",
        encoding="utf-8",
    )
    code, document = _json(
        capsys, workspace, "diff", "--before", str(old), "--no-record"
    )
    assert code == ExitCode.PARTIAL
    assert (
        document["counts"]["ambiguous_match"] == 3 and document["needs_decision"] == 3
    )


# ── accept ──────────────────────────────────────────────────────────────────────────


def _with_test(workspace: Path, capsys) -> str:
    ids = _ids(capsys, workspace)
    (workspace / "tests").mkdir()
    (workspace / "tests" / "test_app.py").write_text(
        f"def test_crea():\n    # req: {ids['AC-1']}\n    assert True\n",
        encoding="utf-8",
    )
    return "tests/test_app.py::test_crea"


def _evidence(workspace: Path, payload) -> str:
    path = workspace.parent / "esiti.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return str(path)


def test_accept_without_evidence_verifies_nothing(workspace, capsys):
    _with_test(workspace, capsys)
    code, document = _json(capsys, workspace, "accept")
    assert code == ExitCode.PARTIAL
    assert (
        document["release_readiness"] == "not_ready" and document["complete"] is False
    )
    assert document["counts"]["unverified"] == 1
    assert len(document["source_sha256"]) == 64
    assert document["approval_request"]["decision"] is None


def test_accept_is_ready_for_review_only_with_current_passed_evidence(
    workspace, capsys
):
    test = _with_test(workspace, capsys)
    _, first = _json(capsys, workspace, "accept")
    current = first["source_sha256"]
    bundle = {
        "source_sha256": current,
        "environment": "linux-py3.13",
        "executed_at": "2026-12-23T10:00:00Z",
        "complete": True,
        "results": [{"test": test, "passed": True}],
    }
    before = _tree(workspace)
    code, ready = _json(
        capsys, workspace, "accept", "--evidence", _evidence(workspace, bundle)
    )
    assert code == ExitCode.OK
    assert (ready["release_readiness"], ready["complete"]) == ("ready_for_review", True)
    assert ready["counts"]["satisfied"] == 1 and ready["environments"] == [
        "linux-py3.13"
    ]
    assert "accepted" not in json.dumps(ready)
    assert _tree(workspace) == before  # accept non scrive e non promuove collegamenti

    # ognuna di queste varianti toglie il «pronto»
    variants = {
        "stale": {**bundle, "source_sha256": "b" * 64},
        "undeclared": {**bundle, "complete": False},
        "failed": {**bundle, "results": [{"test": test, "passed": False}]},
        "skipped": {**bundle, "results": [{"test": test, "status": "skipped"}]},
        "lint": {
            **bundle,
            "results": [
                *bundle["results"],
                {
                    "kind": "lint",
                    "reference": "ruff check",
                    "status": "failed",
                    "exit_code": 1,
                },
            ],
        },
        "plain_list": bundle["results"],
    }
    seen = {}
    for name, payload in variants.items():
        code, document = _json(
            capsys, workspace, "accept", "--evidence", _evidence(workspace, payload)
        )
        assert code == ExitCode.PARTIAL, name
        assert document["release_readiness"] == "not_ready", name
        seen[name] = document
    assert seen["stale"]["counts"]["stale_evidence"] == 1
    assert seen["failed"]["counts"]["not_satisfied"] == 1
    assert seen["skipped"]["counts"]["unverified"] == 1
    assert (
        seen["undeclared"]["counts"]["satisfied"] == 1
    )  # soddisfatto, ma rapporto incompleto
    assert any(r.startswith("lint_failed:") for r in seen["lint"]["readiness_reasons"])
    # un elenco semplice non dice su quali sorgenti è stato raccolto: non è mai corrente
    assert seen["plain_list"]["counts"]["stale_evidence"] == 1

    # dopo una modifica ai sorgenti la stessa prova non vale più
    (workspace / "tests" / "test_app.py").write_text(
        (workspace / "tests" / "test_app.py").read_text(encoding="utf-8")
        + "\n# toccato\n",
        encoding="utf-8",
    )
    code, moved = _json(
        capsys, workspace, "accept", "--evidence", _evidence(workspace, bundle)
    )
    assert code == ExitCode.PARTIAL and moved["source_sha256"] != current
    assert moved["counts"]["satisfied"] == 0


def test_accept_refuses_a_malformed_evidence_file(workspace, capsys):
    _with_test(workspace, capsys)
    for payload in (
        {"results": "no"},
        [{"test": 1, "passed": True}],
        [{"test": "a::b", "status": "accepted"}],
        {"schema_version": 2, "results": []},
        [{"test": "a::b", "passed": True, "executed_at": "ieri"}],
        [{"test": "a::b", "status": "passed", "exit_code": 1}],
    ):
        code, _, err = _run(
            capsys, workspace, "accept", "--evidence", _evidence(workspace, payload)
        )
        assert code == ExitCode.USAGE, payload
        assert "Traceback" not in err


def test_accept_text_says_the_decision_stays_with_a_person(workspace, capsys):
    _with_test(workspace, capsys)
    code, out, _ = _run(capsys, workspace, "accept")
    assert code == ExitCode.PARTIAL
    assert "la decisione resta a una persona" in out and "not_ready" in out
    _, out, _ = _run(capsys, workspace, "accept", "--markdown")
    assert "| Requisito | Stato |" in out or "unverified" in out


# ── bootstrap ───────────────────────────────────────────────────────────────────────


def test_bootstrap_previews_by_default_and_writes_nothing(
    workspace, capsys, monkeypatch
):
    def forbidden(*args, **kwargs):
        raise AssertionError("l'anteprima non avvia processi e non apre connessioni")

    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    before = _tree(workspace.parent)
    code, document = _json(capsys, workspace, "bootstrap", "--name", "demo-app")
    again = _json(capsys, workspace, "bootstrap", "--name", "demo-app")[1]

    assert code == ExitCode.OK
    assert document["mode"] == "preview" and "result" not in document
    assert (
        document["plan_hash"] == again["plan_hash"] and len(document["plan_hash"]) == 64
    )
    assert "src/demo_app/ordini/__init__.py" in [
        i["relative_path"] for i in document["files"]
    ]
    assert _tree(workspace.parent) == before

    code, out, _ = _run(capsys, workspace, "bootstrap", "--name", "demo-app")
    assert "Anteprima: nulla è stato scritto" in out and document["plan_hash"] in out


@pytest.mark.parametrize(
    ("arguments", "code", "message"),
    [
        ((), ExitCode.USAGE, "bootstrap vuole --name"),
        (("--name", "../x"), ExitCode.USAGE, "nome di progetto"),
        (
            ("--name", "demo", "--destination", "{out}"),
            ExitCode.USAGE,
            "solo con --write",
        ),
        (("--name", "demo", "--approve", "{hash}"), ExitCode.USAGE, "solo con --write"),
        (("--name", "demo", "--verify"), ExitCode.USAGE, "solo con --write"),
        (("--name", "demo", "--write"), ExitCode.USAGE, "vuole --destination"),
        (
            ("--name", "demo", "--write", "--destination", "{out}"),
            ExitCode.USAGE,
            "serve --approve",
        ),
        (
            (
                "--name",
                "demo",
                "--write",
                "--destination",
                "{out}",
                "--approve",
                "0" * 64,
            ),
            ExitCode.USAGE,
            "non vale per questo piano",
        ),
        (
            (
                "--name",
                "demo",
                "--write",
                "--destination",
                "{repo}/nuovo",
                "--approve",
                "{hash}",
            ),
            ExitCode.CONFIGURATION,
            "destinazione non sicura",
        ),
        (
            (
                "--name",
                "demo",
                "--write",
                "--destination",
                "{repo}",
                "--approve",
                "{hash}",
            ),
            ExitCode.CONFIGURATION,
            "destinazione non sicura",
        ),
        (
            (
                "--name",
                "demo",
                "--write",
                "--destination",
                "{full}",
                "--approve",
                "{hash}",
            ),
            ExitCode.CONFIGURATION,
            "non è vuota",
        ),
    ],
)
def test_bootstrap_refusals_write_nothing(workspace, capsys, arguments, code, message):
    (workspace / ".git").mkdir()
    full = workspace.parent / "piena"
    full.mkdir()
    (full / "mio.txt").write_text("mio", encoding="utf-8")
    plan_hash = _json(capsys, workspace, "bootstrap", "--name", "demo")[1]["plan_hash"]
    places = {
        "out": str(workspace.parent / "out"),
        "repo": str(workspace),
        "full": str(full),
        "hash": plan_hash,
    }
    before = _tree(workspace.parent)
    got, _, err = _run(
        capsys, workspace, "bootstrap", *(part.format(**places) for part in arguments)
    )
    assert got == code
    assert message in err
    assert [p for p in _tree(workspace.parent) if not p.startswith("home/")] == [
        p for p in before if not p.startswith("home/")
    ]
    assert not (workspace.parent / "out").exists()


def test_bootstrap_writes_only_with_the_approved_hash_and_records_it(workspace, capsys):
    out = workspace.parent / "out"
    preview = _json(capsys, workspace, "bootstrap", "--name", "demo-app")[1]
    repository_before = _tree(workspace)
    arguments = (
        "bootstrap",
        "--name",
        "demo-app",
        "--write",
        "--destination",
        str(out),
        "--approve",
        preview["plan_hash"],
    )
    code, document = _json(capsys, workspace, *arguments)

    assert code == ExitCode.OK
    assert document["mode"] == "write"
    assert (document["result"]["status"], document["result"]["verification"]) == (
        "applied",
        "not_run",
    )
    assert _tree(out) == sorted(item["relative_path"] for item in preview["files"])
    assert _tree(workspace) == repository_before
    audit = list((workspace.parent / "home").rglob(cli_specs.BOOTSTRAP_AUDIT))
    assert len(audit) == 1
    events = [
        json.loads(line) for line in audit[0].read_text(encoding="utf-8").splitlines()
    ]
    assert [entry["event"] for entry in events] == ["grant_consumed", "applied"]
    assert {entry["plan_hash"] for entry in events} == {preview["plan_hash"]}

    # la stessa approvazione non vale una seconda volta sulla cartella ormai piena
    code, _, err = _run(capsys, workspace, *arguments)
    assert code == ExitCode.CONFIGURATION and "non è vuota" in err
    # e se la specifica cambia, l'hash approvato non vale più
    (workspace / "docs" / "app.md").write_text(TWO, encoding="utf-8")
    other = workspace.parent / "out2"
    code, _, err = _run(
        capsys, workspace, *arguments[:5], str(other), "--approve", preview["plan_hash"]
    )
    assert code == ExitCode.USAGE and "non vale per questo piano" in err
    assert not other.exists()


def test_bootstrap_verify_runs_offline_and_reports_what_really_ran(
    workspace, capsys, monkeypatch
):
    calls = []

    real_run = subprocess.run

    def fake_run(argv, **kwargs):
        if list(argv)[:1] != ["uv"]:
            return real_run(argv, **kwargs)
        calls.append((list(argv), kwargs))
        return subprocess.CompletedProcess(
            argv, 1 if "ruff" in argv else 0, stdout="", stderr=""
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    out = workspace.parent / "out"
    plan_hash = _json(capsys, workspace, "bootstrap", "--name", "demo-app")[1][
        "plan_hash"
    ]
    calls.clear()
    code, document = _json(
        capsys,
        workspace,
        "bootstrap",
        "--name",
        "demo-app",
        "--write",
        "--verify",
        "--destination",
        str(out),
        "--approve",
        plan_hash,
    )
    assert code == ExitCode.PARTIAL
    assert document["result"]["verification"] == "failed"
    assert [c["status"] for c in document["result"]["command_results"]] == [
        "passed",
        "failed",
    ]
    assert [call[0] for call in calls] == [
        ["uv", "run", "pytest", "-q"],
        ["uv", "run", "ruff", "check"],
    ]
    for _, kwargs in calls:
        assert kwargs["shell"] is False and kwargs["env"].get("UV_OFFLINE") == "1"
        assert kwargs["cwd"] == str(out.resolve())
    assert (out / "pyproject.toml").is_file()  # un comando fallito non cancella nulla
