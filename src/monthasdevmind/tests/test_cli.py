import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import monthasdevmind
from monthasdevmind import cli
from monthasdevmind.cli import ExitCode, main

SENTINEL = "SEGRETO-CLI-7731"
COMMANDS = ("scan", "changes", "chunk")
PYPROJECT = Path(__file__).resolve().parents[3] / "pyproject.toml"


def _json_stdout(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_top_level_help_lists_all_subcommands(capsys, flag):
    assert main([flag]) == ExitCode.OK
    output = capsys.readouterr().out
    assert all(command in output for command in COMMANDS)


@pytest.mark.parametrize("command", COMMANDS)
def test_subcommand_help_documents_json_option(capsys, command):
    assert main([command, "--help"]) == ExitCode.OK
    output = capsys.readouterr().out
    assert f"monthasdevmind {command}" in output
    assert "--json" in output


def test_version_flag_succeeds(capsys):
    assert main(["--version"]) == ExitCode.OK
    assert "monthasdevmind" in capsys.readouterr().out


def test_help_does_not_resolve_the_repository(monkeypatch, capsys):
    def forbidden(value):
        raise AssertionError("--help non deve toccare il filesystem")

    monkeypatch.setattr(cli, "_resolve_repository", forbidden)
    assert main(["scan", "--help"]) == ExitCode.OK


def test_missing_command_is_usage_error(capsys):
    assert main([]) == ExitCode.USAGE
    assert "Errore: usage" in capsys.readouterr().err


def test_unknown_command_is_usage_error_without_echoing_input(capsys):
    assert main([f"bogus-{SENTINEL}"]) == ExitCode.USAGE
    captured = capsys.readouterr()
    assert SENTINEL not in captured.out
    assert SENTINEL not in captured.err


def test_chunk_requires_file_argument(capsys):
    assert main(["chunk"]) == ExitCode.USAGE


@pytest.mark.parametrize(
    "argv",
    [
        ["scan", "--state-dir", "x"],
        ["chunk", "a.md", "--state-dir", "x"],
        ["chunk", "a.md", "--show-denied"],
        ["scan", "--format", "json"],
    ],
)
def test_options_not_allowed_for_command_are_usage_errors(argv, capsys):
    assert main(argv) == ExitCode.USAGE


@pytest.mark.parametrize("command", COMMANDS)
def test_json_flag_is_parsed_and_reports_structured_error(command, capsys):
    argv = [command, "--json"] if command != "chunk" else ["chunk", "a.md", "--json"]
    code = main(argv)

    document = _json_stdout(capsys)
    assert code == ExitCode.INTERNAL
    assert document["command"] == command
    assert document["schema_version"] == 1
    assert document["error"]["kind"] == "not_implemented"


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("json_flag", [[], ["--json"]])
def test_placeholder_commands_never_report_success(command, json_flag, capsys):
    argv = [command] + (["a.md"] if command == "chunk" else []) + json_flag
    assert main(argv) != ExitCode.OK
    assert main(argv) == ExitCode.INTERNAL


def test_missing_repository_is_safe_usage_error(tmp_path, capsys):
    missing = tmp_path / "non-esiste"

    assert main(["scan", str(missing), "--json"]) == ExitCode.USAGE

    captured = capsys.readouterr()
    document = json.loads(captured.out)
    assert document["error"]["kind"] == "repository_not_found"
    assert str(tmp_path) not in captured.out
    assert str(tmp_path) not in captured.err


def test_repository_that_is_a_file_is_invalid_argument(tmp_path, capsys):
    file_path = tmp_path / "file.txt"
    file_path.write_text("contenuto", encoding="utf-8")

    assert main(["changes", str(file_path), "--json"]) == ExitCode.USAGE
    document = _json_stdout(capsys)
    assert document["error"]["kind"] == "invalid_argument"
    assert str(tmp_path) not in json.dumps(document)


def test_chunk_repository_option_is_validated(tmp_path, capsys):
    assert main(["chunk", "a.md", "--repository", str(tmp_path / "x"), "--json"]) == (
        ExitCode.USAGE
    )
    assert _json_stdout(capsys)["error"]["kind"] == "repository_not_found"


def test_default_repository_is_current_directory(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)

    assert main(["scan", "--json"]) == ExitCode.INTERNAL
    assert _json_stdout(capsys)["error"]["kind"] == "not_implemented"


def test_human_error_output_does_not_contain_paths_or_content(tmp_path, capsys):
    missing = tmp_path / SENTINEL

    main(["scan", str(missing)])

    captured = capsys.readouterr()
    assert str(tmp_path) not in captured.err
    assert SENTINEL not in captured.err
    assert captured.out == ""


def test_unexpected_exception_is_internal_without_traceback(
    monkeypatch, tmp_path, capsys
):
    def boom(args):
        raise RuntimeError(SENTINEL)

    monkeypatch.setitem(cli._COMMANDS, "scan", boom)
    assert main(["scan", str(tmp_path), "--json"]) == ExitCode.INTERNAL
    captured = capsys.readouterr()
    document = json.loads(captured.out)
    assert document["error"]["kind"] == "internal_error"
    assert SENTINEL not in captured.out
    assert "Traceback" not in captured.out + captured.err


def test_unexpected_exception_human_output_has_no_traceback(
    monkeypatch, tmp_path, capsys
):
    def boom(args):
        raise RuntimeError(SENTINEL)

    monkeypatch.setitem(cli._COMMANDS, "scan", boom)
    assert main(["scan", str(tmp_path)]) == ExitCode.INTERNAL
    captured = capsys.readouterr()
    assert "Errore: internal (internal_error)" in captured.err
    assert SENTINEL not in captured.err
    assert "Traceback" not in captured.err


def test_usage_error_json_uses_null_command(capsys):
    assert main(["bogus", "--json"]) == ExitCode.USAGE
    document = _json_stdout(capsys)
    assert document["command"] is None
    assert document["error"]["category"] == "usage"


def test_exit_code_values_match_f038_contract():
    assert {code.name: int(code) for code in ExitCode} == {
        "OK": 0,
        "INTERNAL": 1,
        "USAGE": 2,
        "POLICY_DENIED": 3,
        "CONFIGURATION": 4,
        "CHANGE_DETECTION": 5,
        "CHUNKING": 6,
        "PARTIAL": 7,
    }


def test_console_entry_point_targets_cli_main():
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    assert project["project"]["scripts"] == {
        "monthasdevmind": "monthasdevmind.cli:main"
    }


def test_placeholder_main_is_removed_from_package():
    assert not hasattr(monthasdevmind, "main")


def test_python_module_entry_point_runs():
    result = subprocess.run(
        [sys.executable, "-m", "monthasdevmind", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == ExitCode.OK
    assert "monthasdevmind" in result.stdout
