import io
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import monthasdevmind
from monthasdevmind import cli
from monthasdevmind.cli import ExitCode, main
from monthasdevmind.knowledge.policy import ConfigurationError, ReasonCode
from monthasdevmind.knowledge.scanner import RepositoryScanner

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


@pytest.mark.parametrize("command", ("changes", "chunk"))
def test_json_flag_is_parsed_and_reports_structured_error(command, capsys):
    argv = [command, "--json"] if command != "chunk" else ["chunk", "a.md", "--json"]
    code = main(argv)

    document = _json_stdout(capsys)
    assert code == ExitCode.INTERNAL
    assert document["command"] == command
    assert document["schema_version"] == 1
    assert document["error"]["kind"] == "not_implemented"


@pytest.mark.parametrize("command", ("changes", "chunk"))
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
    (tmp_path / "a.py").write_text("x", encoding="utf-8")

    assert main(["scan", "--json"]) == ExitCode.OK
    document = _json_stdout(capsys)
    assert document["eligible"] == ["a.py"]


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


SCAN_KEYS = {
    "command",
    "complete",
    "counts",
    "denied_by_reason",
    "denials",
    "eligible",
    "not_reported",
    "repository",
    "schema_version",
}


def _write(root: Path, relative: str, data: bytes | str) -> Path:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = data.encode("utf-8") if isinstance(data, str) else data
    target.write_bytes(payload)
    return target


def _tree_snapshot(root: Path) -> dict[str, bytes | None]:
    snapshot: dict[str, bytes | None] = {}
    for path in sorted(root.rglob("*")):
        key = path.relative_to(root).as_posix()
        snapshot[key] = path.read_bytes() if path.is_file() else None
    return snapshot


def _scan(capsys, *argv: str) -> tuple[int, dict]:
    code = main(["scan", *argv, "--json"])
    return code, _json_stdout(capsys)


def test_scan_explicit_repository_reports_eligible_files(tmp_path, capsys):
    _write(tmp_path, "b.py", "x")
    _write(tmp_path, "docs/a.md", "y")

    code, document = _scan(capsys, str(tmp_path))

    assert code == ExitCode.OK
    assert document["eligible"] == ["b.py", "docs/a.md"]
    assert document["counts"] == {"eligible": 2, "policy_denied": 0, "scan_errors": 0}
    assert document["complete"] is True


def test_empty_repository_is_complete_with_zero_counts(tmp_path, capsys):
    code, document = _scan(capsys, str(tmp_path))

    assert code == ExitCode.OK
    assert document["counts"] == {"eligible": 0, "policy_denied": 0, "scan_errors": 0}
    assert document["eligible"] == []
    assert document["complete"] is True


def test_repository_without_git_directory_is_accepted(tmp_path, capsys):
    _write(tmp_path, "a.py", "x")
    assert not (tmp_path / ".git").exists()

    code, document = _scan(capsys, str(tmp_path))

    assert code == ExitCode.OK
    assert document["eligible"] == ["a.py"]


def test_scan_results_are_deterministic(tmp_path, capsys):
    _write(tmp_path, "z.py", "x")
    _write(tmp_path, "a.py", "x")
    _write(tmp_path, "sub/m.json", "{}")

    main(["scan", str(tmp_path)])
    first = capsys.readouterr().out
    main(["scan", str(tmp_path)])
    second = capsys.readouterr().out

    assert first == second
    _, document = _scan(capsys, str(tmp_path))
    assert document["eligible"] == ["a.py", "sub/m.json", "z.py"]


def test_json_schema_and_key_order_are_stable(tmp_path, capsys):
    _write(tmp_path, "a.py", "x")
    main(["scan", str(tmp_path), "--json"])
    raw = capsys.readouterr().out
    document = json.loads(raw)

    assert set(document) == SCAN_KEYS
    assert list(document) == sorted(document)
    assert set(document["counts"]) == {"eligible", "policy_denied", "scan_errors"}
    assert document["schema_version"] == 1
    assert document["not_reported"] == [
        "candidates",
        "discovered",
        "excluded_by_scanner",
    ]
    assert list(json.loads(raw)["counts"]) == sorted(document["counts"])


def test_human_output_shows_counts_and_completeness(tmp_path, capsys):
    _write(tmp_path, "a.py", "x")
    _write(tmp_path, "grande.py", b"a" * (1_048_576 + 1))

    code = main(["scan", str(tmp_path)])

    output = capsys.readouterr().out
    assert code == ExitCode.OK
    assert "File eleggibili: 1" in output
    assert "Negazioni di policy: 1" in output
    assert "too_large: 1" in output
    assert "Completa: si" in output
    assert "grande.py" not in output


def test_show_denied_lists_only_relative_paths(tmp_path, capsys):
    _write(tmp_path, "dir/grande.py", b"a" * (1_048_576 + 1))

    code, document = _scan(capsys, str(tmp_path), "--show-denied")

    assert code == ExitCode.OK
    assert document["denials"] == [
        {"category": "policy", "path": "dir/grande.py", "reason_code": "too_large"}
    ]
    assert str(tmp_path) not in json.dumps(document)


def test_show_denied_human_output_has_no_absolute_path(tmp_path, capsys):
    _write(tmp_path, "dir/grande.py", b"a" * (1_048_576 + 1))

    main(["scan", str(tmp_path), "--show-denied"])

    output = capsys.readouterr().out
    assert "dir/grande.py [too_large]" in output
    assert str(tmp_path) not in output


def test_denials_are_listed_in_deterministic_order(tmp_path, capsys):
    oversized = b"a" * (1_048_576 + 1)
    for name in ("z.py", "a/b.py", "m.md"):
        _write(tmp_path, name, oversized)

    _, document = _scan(capsys, str(tmp_path), "--show-denied")

    paths = [entry["path"] for entry in document["denials"]]
    assert paths == ["a/b.py", "m.md", "z.py"]
    assert document["counts"]["policy_denied"] == 3


def test_sensitive_files_are_silently_ignored_and_not_counted(tmp_path, capsys):
    _write(tmp_path, ".env", "SEGRETO")
    _write(tmp_path, ".env.local", "SEGRETO")
    _write(tmp_path, "chiave.pem", "SEGRETO")
    _write(tmp_path, "app.py", "x")

    code, document = _scan(capsys, str(tmp_path), "--show-denied")

    assert code == ExitCode.OK
    assert document["eligible"] == ["app.py"]
    assert document["counts"]["policy_denied"] == 0
    assert document["denials"] == []
    assert "SEGRETO" not in json.dumps(document)


def test_unsupported_extensions_are_silently_ignored_and_not_counted(tmp_path, capsys):
    _write(tmp_path, "img.png", b"\x89PNG")
    _write(tmp_path, "lib.dll", b"MZ")

    code, document = _scan(capsys, str(tmp_path), "--show-denied")

    assert code == ExitCode.OK
    assert document["eligible"] == []
    assert document["counts"]["policy_denied"] == 0
    assert document["denied_by_reason"] == {}
    assert "img.png" not in json.dumps(document)


def test_excluded_directories_are_ignored_without_counts(tmp_path, capsys):
    _write(tmp_path, "node_modules/x.py", "x")
    _write(tmp_path, ".venv/y.py", "x")
    _write(tmp_path, "__pycache__/z.py", "x")
    _write(tmp_path, ".git/config.py", "x")

    code, document = _scan(capsys, str(tmp_path), "--show-denied")

    assert code == ExitCode.OK
    assert document["eligible"] == []
    assert document["counts"]["policy_denied"] == 0
    assert document["denials"] == []


def test_external_symlink_is_denied(tmp_path, capsys):
    repo = tmp_path / "repo"
    secret = _write(tmp_path / "outside", "secret.py", "SEGRETO-SYMLINK")
    repo.mkdir()
    try:
        os.symlink(secret, repo / "link.py")
    except (OSError, NotImplementedError) as exc:
        pytest.skip(
            f"symlink non disponibili su questa piattaforma: {type(exc).__name__}"
        )

    _, document = _scan(capsys, str(repo), "--show-denied")

    assert "link.py" not in document["eligible"]
    assert document["denials"] == [
        {"category": "policy", "path": "link.py", "reason_code": "symlink_external"}
    ]
    assert "SEGRETO-SYMLINK" not in json.dumps(document)
    assert str(tmp_path) not in json.dumps(document)


def test_broken_symlink_is_denied(tmp_path, capsys):
    try:
        os.symlink(tmp_path / "inesistente.py", tmp_path / "rotto.py")
    except (OSError, NotImplementedError) as exc:
        pytest.skip(
            f"symlink non disponibili su questa piattaforma: {type(exc).__name__}"
        )

    _, document = _scan(capsys, str(tmp_path), "--show-denied")

    assert document["eligible"] == []
    assert document["denials"] == [
        {"category": "policy", "path": "rotto.py", "reason_code": "broken_symlink"}
    ]


def test_oversized_file_is_denied(tmp_path, capsys):
    _write(tmp_path, "grande.py", b"a" * (1_048_576 + 1))

    code, document = _scan(capsys, str(tmp_path), "--show-denied")

    assert code == ExitCode.OK
    assert document["eligible"] == []
    assert document["denials"] == [
        {"category": "policy", "path": "grande.py", "reason_code": "too_large"}
    ]


def test_scan_does_not_read_content_so_binary_content_is_still_listed(tmp_path, capsys):
    _write(tmp_path, "dati.json", b"{\x00\x00}")

    _, document = _scan(capsys, str(tmp_path))

    assert document["eligible"] == ["dati.json"]


def test_file_contents_never_appear_in_output(tmp_path, capsys):
    sentinel = "SEGRETO-CONTENUTO-9413"
    _write(tmp_path, "codice.py", sentinel)
    _write(tmp_path, ".env", sentinel)

    main(["scan", str(tmp_path), "--show-denied"])
    human = capsys.readouterr()
    main(["scan", str(tmp_path), "--show-denied", "--json"])
    machine = capsys.readouterr()

    for captured in (human, machine):
        assert sentinel not in captured.out
        assert sentinel not in captured.err


def test_scan_does_not_modify_the_repository(tmp_path, capsys):
    _write(tmp_path, "a.py", "x")
    _write(tmp_path, ".env", "SEGRETO")
    before = _tree_snapshot(tmp_path)

    main(["scan", str(tmp_path), "--show-denied", "--json"])

    assert _tree_snapshot(tmp_path) == before


def test_permission_error_during_walk_is_partial(tmp_path, monkeypatch, capsys):
    _write(tmp_path, "a.py", "x")
    real_walk = os.walk

    def walk_with_permission_error(top, *args, **kwargs):
        onerror = kwargs.get("onerror")
        if onerror is not None:
            onerror(PermissionError(13, "Permesso negato", str(Path(top) / "locked")))
        return real_walk(top, *args, **kwargs)

    monkeypatch.setattr(os, "walk", walk_with_permission_error)
    code, document = _scan(capsys, str(tmp_path), "--show-denied")

    assert code == ExitCode.PARTIAL
    assert document["complete"] is False
    assert document["denied_by_reason"] == {"permission_denied": 1}
    assert document["eligible"] == ["a.py"]
    assert document["denials"] == [
        {"category": "scan_error", "path": "locked", "reason_code": "permission_denied"}
    ]
    assert str(tmp_path) not in json.dumps(document)


def test_io_error_during_walk_is_partial_and_human_warns(tmp_path, monkeypatch, capsys):
    _write(tmp_path, "a.py", "x")
    real_walk = os.walk

    def walk_with_io_error(top, *args, **kwargs):
        onerror = kwargs.get("onerror")
        if onerror is not None:
            onerror(OSError(5, "Errore I/O", str(Path(top) / "guasto")))
        return real_walk(top, *args, **kwargs)

    monkeypatch.setattr(os, "walk", walk_with_io_error)
    code = main(["scan", str(tmp_path)])

    output = capsys.readouterr().out
    assert code == ExitCode.PARTIAL
    assert "Completa: no" in output
    assert "AVVISO: scansione incompleta" in output
    assert "io_error: 1" in output
    assert "a.py" in output


def test_stat_failure_makes_scan_partial(tmp_path, monkeypatch, capsys):
    _write(tmp_path, "a.py", "x")
    _write(tmp_path, "b.py", "x")
    real_stat = Path.stat

    def failing_stat(self, *args, **kwargs):
        if self.name == "b.py":
            raise OSError(5, "Errore I/O")
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", failing_stat)
    code, document = _scan(capsys, str(tmp_path))

    assert code == ExitCode.PARTIAL
    assert document["complete"] is False
    assert "b.py" not in document["eligible"]
    assert document["eligible"] == ["a.py"]


def test_ascii_console_output_does_not_crash_on_unicode_names(tmp_path, monkeypatch):
    _write(tmp_path, "é.py", "x")
    buffer = io.BytesIO()
    stream = io.TextIOWrapper(buffer, encoding="ascii", write_through=True)
    monkeypatch.setattr(sys, "stdout", stream)

    code = main(["scan", str(tmp_path)])

    stream.flush()
    assert code == ExitCode.OK
    assert "\\xe9.py" in buffer.getvalue().decode("ascii")


def test_unrepresentable_denied_path_is_omitted(tmp_path, capsys):
    try:
        _write(tmp_path, "a\tb.py", b"a" * (1_048_576 + 1))
    except OSError as exc:
        pytest.skip(
            f"nome con caratteri di controllo non supportato: {type(exc).__name__}"
        )

    _, document = _scan(capsys, str(tmp_path), "--show-denied")

    assert document["denials"] == [
        {"category": "policy", "path": None, "reason_code": "too_large"}
    ]


def test_empty_repository_argument_is_rejected_not_cwd(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path, "a.py", "x")

    code = main(["scan", "", "--json"])

    assert code == ExitCode.USAGE
    assert _json_stdout(capsys)["error"]["kind"] == "invalid_argument"


def test_unexpected_scan_exception_has_no_traceback(tmp_path, monkeypatch, capsys):
    sentinel = "SEGRETO-ECCEZIONE-22"

    def boom(self):
        raise RuntimeError(sentinel)

    monkeypatch.setattr(RepositoryScanner, "scan_with_metadata", boom)
    code = main(["scan", str(tmp_path), "--json"])

    captured = capsys.readouterr()
    assert code == ExitCode.INTERNAL
    assert json.loads(captured.out)["error"]["kind"] == "internal_error"
    assert sentinel not in captured.out + captured.err
    assert "Traceback" not in captured.out + captured.err


def test_configuration_error_is_mapped_without_paths(tmp_path, monkeypatch, capsys):
    def refuse(**kwargs):
        raise ConfigurationError(f"radice non valida: {tmp_path}")

    monkeypatch.setattr(cli, "PolicyConfig", refuse)
    code = main(["scan", str(tmp_path), "--json"])

    captured = capsys.readouterr()
    assert code == ExitCode.CONFIGURATION
    assert json.loads(captured.out)["error"]["kind"] == "configuration_error"
    assert str(tmp_path) not in captured.out + captured.err


SCAN_ERROR_CODES = frozenset(
    {"io_error", "permission_denied", "not_found", "invalid_metadata", "invalid_path"}
)
OVERSIZED = b"a" * (1_048_576 + 1)


def _patch_walk_error(monkeypatch, error: OSError, name: str = "locked") -> None:
    real_walk = os.walk

    def walk(top, *args, **kwargs):
        onerror = kwargs.get("onerror")
        if onerror is not None:
            error.filename = str(Path(top) / name)
            onerror(error)
        return real_walk(top, *args, **kwargs)

    monkeypatch.setattr(os, "walk", walk)


def _patch_os_stat(monkeypatch, failure: OSError, name: str) -> None:
    real_stat = os.stat

    def stat(path, *args, **kwargs):
        if Path(path).name == name:
            raise failure
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", stat)


def test_every_reason_code_has_exactly_one_category():
    for code in ReasonCode:
        expected = "scan_error" if code.value in SCAN_ERROR_CODES else "policy"
        if code is ReasonCode.ALLOWED:
            expected = "scan_error"
        assert cli._category_for(str(code)) == expected, code


def test_unknown_reason_code_is_conservative_scan_error():
    assert cli._category_for("codice_futuro") == "scan_error"


def test_policy_only_denials_keep_the_scan_complete_with_exit_zero(tmp_path, capsys):
    _write(tmp_path, "a.py", "x")
    _write(tmp_path, "grande1.py", OVERSIZED)
    _write(tmp_path, "grande2.md", OVERSIZED)

    code, document = _scan(capsys, str(tmp_path))

    assert code == ExitCode.OK
    assert document["complete"] is True
    assert document["counts"] == {"eligible": 1, "policy_denied": 2, "scan_errors": 0}
    assert document["denied_by_reason"] == {"too_large": 2}


def test_complete_scan_with_exclusions_exits_zero(tmp_path, capsys):
    _write(tmp_path, "app.py", "x")
    _write(tmp_path, "img.png", b"x")
    _write(tmp_path, ".env", "SEGRETO")
    _write(tmp_path, "node_modules/lib.py", "x")

    code, document = _scan(capsys, str(tmp_path), "--show-denied")

    assert code == ExitCode.OK
    assert document["eligible"] == ["app.py"]
    assert document["counts"] == {"eligible": 1, "policy_denied": 0, "scan_errors": 0}
    assert document["denied_by_reason"] == {}
    assert document["denials"] == []


def test_walk_permission_error_is_scan_error_not_policy(tmp_path, monkeypatch, capsys):
    _write(tmp_path, "a.py", "x")
    _patch_walk_error(monkeypatch, PermissionError(13, "negato"))

    code, document = _scan(capsys, str(tmp_path), "--show-denied")

    assert code == ExitCode.PARTIAL
    assert document["complete"] is False
    assert document["counts"] == {"eligible": 1, "policy_denied": 0, "scan_errors": 1}
    assert document["denied_by_reason"] == {"permission_denied": 1}
    assert document["denials"] == [
        {"category": "scan_error", "path": "locked", "reason_code": "permission_denied"}
    ]


def test_walk_io_error_is_scan_error(tmp_path, monkeypatch, capsys):
    _write(tmp_path, "a.py", "x")
    _patch_walk_error(monkeypatch, OSError(5, "I/O"))

    code, document = _scan(capsys, str(tmp_path))

    assert code == ExitCode.PARTIAL
    assert document["counts"] == {"eligible": 1, "policy_denied": 0, "scan_errors": 1}
    assert document["denied_by_reason"] == {"io_error": 1}


def test_stat_failure_is_scan_error(tmp_path, monkeypatch, capsys):
    _write(tmp_path, "a.py", "x")
    _write(tmp_path, "b.py", "x")
    real_stat = Path.stat

    def failing_stat(self, *args, **kwargs):
        if self.name == "b.py":
            raise OSError(5, "I/O")
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", failing_stat)
    code, document = _scan(capsys, str(tmp_path))

    assert code == ExitCode.PARTIAL
    assert document["counts"] == {"eligible": 1, "policy_denied": 0, "scan_errors": 1}
    assert document["denied_by_reason"] == {"io_error": 1}


def test_permission_error_during_evaluation_is_scan_error(
    tmp_path, monkeypatch, capsys
):
    _write(tmp_path, "a.py", "x")
    _write(tmp_path, "b.py", "x")
    _patch_os_stat(monkeypatch, PermissionError(13, "negato"), "b.py")

    code, document = _scan(capsys, str(tmp_path))

    assert code == ExitCode.PARTIAL
    assert document["counts"] == {"eligible": 1, "policy_denied": 0, "scan_errors": 1}
    assert document["denied_by_reason"] == {"permission_denied": 1}


def test_file_vanished_during_evaluation_is_not_found_scan_error(
    tmp_path, monkeypatch, capsys
):
    _write(tmp_path, "a.py", "x")
    _write(tmp_path, "b.py", "x")
    _patch_os_stat(monkeypatch, FileNotFoundError(2, "assente"), "b.py")

    code, document = _scan(capsys, str(tmp_path))

    assert code == ExitCode.PARTIAL
    assert document["counts"] == {"eligible": 1, "policy_denied": 0, "scan_errors": 1}
    assert document["denied_by_reason"] == {"not_found": 1}


def test_mixed_denials_are_counted_by_category(tmp_path, monkeypatch, capsys):
    _write(tmp_path, "a.py", "x")
    _write(tmp_path, "grande.py", OVERSIZED)
    _patch_walk_error(monkeypatch, PermissionError(13, "negato"))

    code, document = _scan(capsys, str(tmp_path), "--show-denied")

    assert code == ExitCode.PARTIAL
    assert document["counts"] == {"eligible": 1, "policy_denied": 1, "scan_errors": 1}
    assert document["denied_by_reason"] == {"permission_denied": 1, "too_large": 1}
    assert {entry["category"] for entry in document["denials"]} == {
        "policy",
        "scan_error",
    }


def test_walk_error_on_repository_root_has_null_path(tmp_path, monkeypatch, capsys):
    _write(tmp_path, "a.py", "x")
    error = PermissionError(13, "negato")
    real_walk = os.walk

    def walk(top, *args, **kwargs):
        onerror = kwargs.get("onerror")
        if onerror is not None:
            error.filename = str(top)
            onerror(error)
        return real_walk(top, *args, **kwargs)

    monkeypatch.setattr(os, "walk", walk)
    code, document = _scan(capsys, str(tmp_path), "--show-denied")

    assert code == ExitCode.PARTIAL
    assert document["denials"] == [
        {"category": "scan_error", "path": None, "reason_code": "permission_denied"}
    ]
    assert str(tmp_path) not in json.dumps(document)


def test_human_output_reports_scan_errors_and_warning(tmp_path, monkeypatch, capsys):
    _write(tmp_path, "a.py", "x")
    _write(tmp_path, "grande.py", OVERSIZED)
    _patch_walk_error(monkeypatch, PermissionError(13, "negato"))

    code = main(["scan", str(tmp_path), "--show-denied"])

    output = capsys.readouterr().out
    assert code == ExitCode.PARTIAL
    assert "Negazioni di policy: 1" in output
    assert "Errori di scansione: 1" in output
    assert "Completa: no" in output
    assert "AVVISO: scansione incompleta" in output
    assert "locked [permission_denied] (scan_error)" in output
    assert str(tmp_path) not in output


def test_human_output_without_scan_errors_has_no_warning(tmp_path, capsys):
    _write(tmp_path, "a.py", "x")
    _write(tmp_path, "grande.py", OVERSIZED)

    code = main(["scan", str(tmp_path)])

    output = capsys.readouterr().out
    assert code == ExitCode.OK
    assert "Errori di scansione: 0" in output
    assert "Completa: si" in output
    assert "AVVISO" not in output


def test_scan_json_schema_with_scan_errors(tmp_path, monkeypatch, capsys):
    _write(tmp_path, "a.py", "x")
    _write(tmp_path, "grande.py", OVERSIZED)
    _patch_walk_error(monkeypatch, OSError(5, "I/O"))

    main(["scan", str(tmp_path), "--show-denied", "--json"])
    raw = capsys.readouterr().out
    document = json.loads(raw)

    assert set(document) == SCAN_KEYS
    assert list(document) == sorted(document)
    assert set(document["counts"]) == {"eligible", "policy_denied", "scan_errors"}
    assert all(
        set(entry) == {"category", "path", "reason_code"}
        for entry in document["denials"]
    )
    assert str(tmp_path) not in raw
