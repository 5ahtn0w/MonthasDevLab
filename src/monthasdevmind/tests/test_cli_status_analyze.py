"""Comandi minimi di F038 che mancavano: ``status`` e ``analyze``."""

import json

import pytest

from monthasdevmind.cli import ExitCode, main
from monthasdevmind.private_fs import private_dir


@pytest.fixture
def env(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    repo = tmp_path / "repo"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    state = tmp_path / "state"
    private_dir(state)

    def run(*argv):
        code = main([*argv, "--state-dir", str(state)])
        return code, capsys.readouterr().out

    return repo, state, run


def _files(state):
    return sorted(p.name for p in state.iterdir())


def test_status_without_an_index_is_partial_and_writes_nothing(env):
    repo, state, run = env
    code, out = run("status", "--repository", str(repo), "--json")
    document = json.loads(out)
    assert code == ExitCode.PARTIAL
    assert document["command"] == "status" and document["schema_version"] == 1
    assert document["state"] == "empty"
    assert document["data"] == {"indexed": False}
    assert document["diagnostics"] == ["index_missing"]
    assert _files(state) == []


def test_status_after_index_reports_counts_and_unchecked_freshness(env):
    repo, state, run = env
    assert run("index", str(repo), "--no-embeddings", "--json")[0] == ExitCode.OK
    before = _files(state)
    code, out = run("status", "--repository", str(repo), "--json")
    document = json.loads(out)
    assert code == ExitCode.OK and document["state"] == "ok"
    assert document["data"]["indexed"] is True
    assert document["data"]["files"] == 1 and document["data"]["chunks"] >= 1
    assert document["data"]["mode"] == "lexical" and document["data"]["vectors"] == 0
    # nessun monitor ha guardato: la freschezza non è garantita, e lo dice
    assert document["diagnostics"] == ["freshness_unchecked"]
    assert _files(state) == before  # sola lettura

    code, text = run("status", "--repository", str(repo))
    assert code == ExitCode.OK
    assert "file 1" in text and "freshness_unchecked" in text


def test_analyze_is_the_quality_analysis_under_the_card_name(env):
    repo, _state, run = env
    assert run("index", str(repo), "--no-embeddings", "--json")[0] == ExitCode.OK
    arguments = ("--repository", str(repo), "--no-ruff", "--json")
    code_a, out_a = run("analyze", *arguments)
    code_q, out_q = run("quality", *arguments)
    assert code_a == code_q
    assert json.loads(out_a) == json.loads(out_q)
    assert json.loads(out_a)["command"] == "quality"


@pytest.mark.parametrize("command", ["status", "analyze"])
def test_help_of_the_new_commands_exits_cleanly(command, capsys):
    assert main([command, "--help"]) == ExitCode.OK
    assert "--repository" in capsys.readouterr().out
