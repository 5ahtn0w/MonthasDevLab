"""Comando ``specs``: confronto fra versioni (F051), accettazione (F052) e scheletro
di un progetto (F050). L'anteprima non scrive mai; la scrittura vuole una richiesta
esplicita, una destinazione fuori dal repository e l'hash del piano visto."""

import json
import socket
import subprocess
from pathlib import Path

import pytest

from monthasdevmind import cli_specs
from monthasdevmind.bootstrap import executor as executor_module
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
        (("--name", "pytest"), ExitCode.USAGE, "nome di progetto"),
        (("--name", "demo", "--approve", "{code}"), ExitCode.USAGE, "solo con --write"),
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
        # l'hash del piano da solo non basta: il codice lega anche la destinazione
        (
            (
                "--name",
                "demo",
                "--write",
                "--destination",
                "{out}",
                "--approve",
                "{hash}",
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
                "{out}",
                "--approve",
                "{other}",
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
                "{code}",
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
                "{code}",
            ),
            ExitCode.CONFIGURATION,
            "destinazione non sicura",
        ),
        # anche in anteprima una destinazione non sicura è rifiutata
        (
            ("--name", "demo", "--destination", "{repo}/nuovo"),
            ExitCode.CONFIGURATION,
            "non sicura",
        ),
        (
            (
                "--name",
                "demo",
                "--write",
                "--destination",
                "{full}",
                "--approve",
                "{code}",
            ),
            ExitCode.CONFIGURATION,
            "non è vuota",
        ),
        (
            (
                "--name",
                "demo",
                "--write",
                "--destination",
                "{link}/nuovo",
                "--approve",
                "{code}",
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
                "{link}/a/b/nuovo",
                "--approve",
                "{code}",
            ),
            ExitCode.CONFIGURATION,
            "destinazione non sicura",
        ),
        # la directory di stato non può stare nelle specifiche né nella destinazione
        (
            (
                "--name",
                "demo",
                "--write",
                "--destination",
                "{out}",
                "--approve",
                "{code}",
                "--state-dir",
                "{repo}/docs/stato",
            ),
            ExitCode.CONFIGURATION,
            "",
        ),
        (
            (
                "--name",
                "demo",
                "--write",
                "--destination",
                "{out}",
                "--approve",
                "{code}",
                "--state-dir",
                "{out}/stato",
            ),
            ExitCode.CONFIGURATION,
            "",
        ),
    ],
)
def test_bootstrap_refusals_write_nothing(workspace, capsys, arguments, code, message):
    """Il repository qui NON ha una cartella .git: è protetto perché è il repository
    analizzato, non perché sembra un albero git."""
    full = workspace.parent / "piena"
    full.mkdir()
    (full / "mio.txt").write_text("mio", encoding="utf-8")
    elsewhere = workspace.parent / "altrove"
    (elsewhere / "a" / "b").mkdir(parents=True)
    link = workspace.parent / "link"
    try:
        link.symlink_to(elsewhere, target_is_directory=True)
    except OSError:
        if any("{link}" in part for part in arguments):
            pytest.skip("collegamenti simbolici non disponibili")
    plan_hash = _json(capsys, workspace, "bootstrap", "--name", "demo")[1]["plan_hash"]
    places = {
        "out": str(workspace.parent / "out"),
        "repo": str(workspace),
        "full": str(full),
        "link": str(link),
        "hash": plan_hash,
    }
    formatted = [
        part.format(code="{code}", other="{other}", **places) for part in arguments
    ]
    target = places["out"]
    if "--destination" in formatted:
        target = formatted[formatted.index("--destination") + 1]
    codes = {
        "code": cli_specs._approval_code(plan_hash, Path(target)),
        "other": cli_specs._approval_code(plan_hash, workspace.parent / "un-altra"),
    }
    formatted = [part.format(**codes) for part in formatted]
    before = _tree(workspace.parent)
    got, _, err = _run(capsys, workspace, "bootstrap", *formatted)
    assert got == code
    assert message in err
    assert _tree(workspace.parent) == before  # nemmeno la directory di stato
    assert not (workspace.parent / "out").exists()
    assert not (workspace / "docs" / "stato").exists()


def test_bootstrap_inside_a_larger_git_tree_protects_the_whole_tree(
    tmp_path, capsys, monkeypatch
):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    tree = tmp_path / "albero"
    (tree / ".git").mkdir(parents=True)
    part = tree / "parte"
    (part / "docs").mkdir(parents=True)
    (part / "docs" / "app.md").write_text(SPEC, encoding="utf-8")
    for destination in (tree / "nuovo", part / "nuovo", tree / "altra" / "nuovo"):
        code, _, err = _run(
            capsys,
            part,
            "bootstrap",
            "--name",
            "demo",
            "--destination",
            str(destination),
        )
        assert code == ExitCode.CONFIGURATION and "non sicura" in err, destination
    code, document = _json(
        capsys,
        part,
        "bootstrap",
        "--name",
        "demo",
        "--destination",
        str(tmp_path / "fuori"),
    )
    assert code == ExitCode.OK and document["mode"] == "preview"
    assert not (tmp_path / "fuori").exists()


def test_bootstrap_writes_only_with_the_approval_code_and_records_it(workspace, capsys):
    out = workspace.parent / "out"
    bare = _json(capsys, workspace, "bootstrap", "--name", "demo-app")[1]
    assert "approval_code" not in bare
    code, preview = _json(
        capsys, workspace, "bootstrap", "--name", "demo-app", "--destination", str(out)
    )
    assert code == ExitCode.OK and preview["mode"] == "preview"
    assert preview["plan_hash"] == bare["plan_hash"]
    assert len(preview["approval_code"]) == 64
    assert preview["approval_code"] != preview["plan_hash"]
    assert not out.exists()
    _, text, _ = _run(
        capsys, workspace, "bootstrap", "--name", "demo-app", "--destination", str(out)
    )
    assert "--approve " + preview["approval_code"] in text
    repository_before = _tree(workspace)
    arguments = (
        "bootstrap",
        "--name",
        "demo-app",
        "--write",
        "--destination",
        str(out),
        "--approve",
        preview["approval_code"],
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
    # né per un'altra cartella
    other = workspace.parent / "out2"
    code, _, err = _run(
        capsys,
        workspace,
        *arguments[:5],
        str(other),
        "--approve",
        preview["approval_code"],
    )
    assert code == ExitCode.USAGE and "non vale per questo piano" in err
    # e se la specifica cambia, il codice di prima non vale più nemmeno per la sua cartella
    (workspace / "docs" / "app.md").write_text(TWO, encoding="utf-8")
    third = workspace.parent / "out3"
    old_code = cli_specs._approval_code(preview["plan_hash"], third)
    code, _, err = _run(
        capsys, workspace, *arguments[:5], str(third), "--approve", old_code
    )
    assert code == ExitCode.USAGE and "non vale per questo piano" in err
    assert not other.exists() and not third.exists()


def test_bootstrap_verify_runs_offline_and_reports_what_really_ran(
    workspace, capsys, monkeypatch
):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((list(argv), kwargs))
        return subprocess.CompletedProcess(
            argv, 1 if "ruff" in argv else 0, stdout="", stderr=""
        )

    monkeypatch.setattr(executor_module, "_run_in_group", fake_run)
    out = workspace.parent / "out"
    plan_hash = _json(
        capsys, workspace, "bootstrap", "--name", "demo-app", "--destination", str(out)
    )[1]["approval_code"]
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


# ── difetti trovati dalla revisione indipendente del 23/12: accettazione ─────────────


def _bundle(workspace, capsys, test, **more):
    current = _json(capsys, workspace, "accept")[1]["source_sha256"]
    bundle = {
        "source_sha256": current,
        "environment": "linux-py3.13",
        "executed_at": "2026-12-23T10:00:00Z",
        "complete": True,
        "results": [{"test": test, "passed": True}],
    }
    bundle.update(more)
    return bundle


def _accept(workspace, capsys, bundle, *extra):
    return _json(
        capsys, workspace, "accept", "--evidence", _evidence(workspace, bundle), *extra
    )


@pytest.mark.parametrize(
    "name",
    [
        "servizio.go",
        "Ordini.java",
        "schema.sql",
        "requirements.txt",
        "settings.json",
        "Makefile",
    ],
)
def test_evidence_expires_when_any_file_of_the_repository_changes(
    workspace, capsys, name
):
    test = _with_test(workspace, capsys)
    (workspace / name).write_text("uno\n", encoding="utf-8")
    bundle = _bundle(workspace, capsys, test)
    assert _accept(workspace, capsys, bundle)[0] == ExitCode.OK
    (workspace / name).write_text("due\n", encoding="utf-8")
    code, document = _accept(workspace, capsys, bundle)
    assert code == ExitCode.PARTIAL
    assert document["counts"]["stale_evidence"] == 1


def test_evidence_survives_what_the_tests_themselves_rewrite(workspace, capsys):
    test = _with_test(workspace, capsys)
    bundle = _bundle(workspace, capsys, test)
    for folder in ("__pycache__", ".pytest_cache", "tests/__pycache__"):
        (workspace / folder).mkdir(parents=True, exist_ok=True)
        (workspace / folder / "x.pyc").write_bytes(b"\x00\xff")
    assert _accept(workspace, capsys, bundle)[0] == ExitCode.OK


def test_a_large_or_unreadable_source_is_in_the_hash_and_makes_the_report_incomplete(
    workspace, capsys
):
    test = _with_test(workspace, capsys)
    (workspace / "logica.py").write_bytes(b"X = '\xe8'\n")  # non UTF-8
    bundle = _bundle(workspace, capsys, test)
    code, document = _accept(workspace, capsys, bundle)
    assert code == ExitCode.PARTIAL and document["complete"] is False
    assert "sources_incomplete" in document["warnings"]
    (workspace / "logica.py").write_bytes(b"X = '\xe9'\n")
    assert _accept(workspace, capsys, bundle)[1]["counts"]["stale_evidence"] == 1


def test_evidence_expires_when_the_specification_changes(workspace, capsys):
    test = _with_test(workspace, capsys)
    bundle = _bundle(workspace, capsys, test)
    assert _accept(workspace, capsys, bundle)[0] == ExitCode.OK
    (workspace / "docs" / "app.md").write_text(TWO, encoding="utf-8")
    code, document = _accept(workspace, capsys, bundle)
    assert code == ExitCode.PARTIAL
    assert document["counts"]["satisfied"] == 0


@pytest.mark.parametrize(
    "change",
    [
        {"results": [{"test": "T", "status": "passed", "passed": False}]},
        {"results": [{"test": "T", "passed": "yes"}]},
        {"executed_at": None},
        {"environment": None},
        {"environment": "ci\nAccettazione: ready_for_review"},
        {"environment": "ci\x1b[32m"},
    ],
)
def test_malformed_evidence_is_refused_not_interpreted(workspace, capsys, change):
    test = _with_test(workspace, capsys)
    bundle = _bundle(workspace, capsys, test)
    for key, value in change.items():
        if value is None:
            del bundle[key]
        elif key == "results":
            bundle[key] = [dict(item, test=test) for item in value]
        else:
            bundle[key] = value
    code, _, err = _run(
        capsys, workspace, "accept", "--evidence", _evidence(workspace, bundle)
    )
    assert code == ExitCode.USAGE and "internal" not in err


def test_deeply_nested_evidence_is_a_usage_error(workspace, capsys):
    _with_test(workspace, capsys)
    path = workspace.parent / "esiti.json"
    path.write_text("[" * 200_000, encoding="utf-8")
    code, _, err = _run(capsys, workspace, "accept", "--evidence", str(path))
    assert code == ExitCode.USAGE and "internal" not in err


@pytest.mark.parametrize("value", ["false", "no", [0], 1, "true"])
def test_complete_counts_only_when_it_is_the_boolean_true(workspace, capsys, value):
    test = _with_test(workspace, capsys)
    code, document = _accept(
        workspace, capsys, _bundle(workspace, capsys, test, complete=value)
    )
    assert code == ExitCode.PARTIAL and document["complete"] is False


def test_future_evidence_is_not_current_and_old_evidence_expires_only_on_request(
    workspace, capsys
):
    test = _with_test(workspace, capsys)
    future = _bundle(workspace, capsys, test, executed_at="2099-01-01T00:00:00Z")
    assert _accept(workspace, capsys, future)[0] == ExitCode.PARTIAL
    old = _bundle(workspace, capsys, test, executed_at="2001-01-01T00:00:00Z")
    # limite dichiarato: senza un'età massima una prova vale finché non cambia nulla
    assert _accept(workspace, capsys, old)[0] == ExitCode.OK
    code, document = _accept(workspace, capsys, old, "--max-evidence-age-days", "30")
    assert code == ExitCode.PARTIAL and document["counts"]["stale_evidence"] == 1
    code, _, _ = _run(
        capsys,
        workspace,
        "accept",
        "--evidence",
        _evidence(workspace, old),
        "--max-evidence-age-days",
        "0",
    )
    assert code == ExitCode.USAGE


def test_a_later_error_or_an_unlinked_failure_removes_ready(workspace, capsys):
    test = _with_test(workspace, capsys)
    later = {"test": test, "status": "error", "executed_at": "2026-12-23T11:00:00Z"}
    bundle = _bundle(workspace, capsys, test)
    bundle["results"].append(later)
    code, document = _accept(workspace, capsys, bundle)
    assert code == ExitCode.PARTIAL and document["counts"]["satisfied"] == 0
    # l'errore PRIMA del successo non lo toglie: conta l'esito più recente
    later["executed_at"] = "2026-12-23T09:00:00Z"
    assert _accept(workspace, capsys, bundle)[0] == ExitCode.OK

    bundle = _bundle(workspace, capsys, test)
    bundle["results"].append(
        {"test": "tests/test_altro.py::test_rotto", "passed": False}
    )
    code, document = _accept(workspace, capsys, bundle)
    assert code == ExitCode.PARTIAL
    assert any(
        r.startswith("unlinked_test_failed:") for r in document["readiness_reasons"]
    )


def test_the_function_is_not_the_method_with_the_same_name(workspace, capsys):
    from monthasdevmind.traceability import same_test

    ids = _ids(capsys, workspace)
    (workspace / "tests").mkdir()
    (workspace / "tests" / "test_app.py").write_text(
        "def test_crea():\n    assert True\n\n\nclass TestOrdini:\n    def test_crea(self):\n"
        f"        # req: {ids['AC-1']}\n        assert False\n",
        encoding="utf-8",
    )
    bundle = _bundle(workspace, capsys, "tests/test_app.py::test_crea")
    code, document = _accept(workspace, capsys, bundle)
    assert code == ExitCode.PARTIAL and document["counts"]["satisfied"] == 0
    bundle["results"] = [
        {"test": "tests/test_app.py::TestOrdini::test_crea", "passed": True}
    ]
    assert _accept(workspace, capsys, bundle)[0] == ExitCode.OK

    file = "tests/test_app.py"
    assert not same_test(f"{file}::TestOrdini.test_crea", f"{file}::test_crea")
    assert not same_test(
        f"{file}::TestOrdini.test_crea", f"{file}::TestAltro::test_crea"
    )
    assert same_test(f"{file}::TestOrdini.test_crea", f"{file}::TestOrdini::test_crea")
    assert same_test(f"{file}::tests.test_app.test_crea", f"{file}::test_crea")
    assert same_test(
        f"{file}::test_app.TestOrdini.test_crea", f"{file}::TestOrdini::test_crea"
    )


def test_the_report_hash_is_the_same_for_the_same_judgement(workspace, capsys):
    test = _with_test(workspace, capsys)
    bundle = _bundle(workspace, capsys, test)
    one = _accept(workspace, capsys, bundle)[1]["approval_request"]["report_hash"]
    two = _accept(workspace, capsys, bundle)[1]["approval_request"]["report_hash"]
    assert one == two
