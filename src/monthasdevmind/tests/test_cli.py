import io
import json
import os
import shutil
import stat
import subprocess
import sys
import threading
import tomllib
from pathlib import Path

import pytest

import monthasdevmind
from monthasdevmind import cli
from monthasdevmind.cli import ExitCode, main
from monthasdevmind.knowledge.change_orchestrator import RepositoryChangeOrchestrator
from monthasdevmind.knowledge.changes import (
    BaselineConflictError,
    StateStoreBusyError,
    StateStoreError,
)
from monthasdevmind.knowledge.policy import ConfigurationError, ReasonCode
from monthasdevmind.knowledge.scanner import RepositoryScanner
from monthasdevmind.knowledge.state_store import (
    RepositoryStateStore,
    compute_repository_identity,
)
from monthasdevmind.private_fs import is_private

SENTINEL = "SEGRETO-CLI-7731"
COMMANDS = ("scan", "changes", "chunk", "index")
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


def test_json_flag_is_parsed_and_reports_structured_error(tmp_path, capsys):
    code = main(["chunk", "assente.md", "--repository", str(tmp_path), "--json"])

    document = _json_stdout(capsys)
    assert code == ExitCode.POLICY_DENIED
    assert document["command"] == "chunk"
    assert document["schema_version"] == 1
    assert document["error"]["kind"] == "access_denied"


def test_missing_file_never_reports_success(tmp_path, capsys):
    argv = ["chunk", "assente.md", "--repository", str(tmp_path)]
    assert main(argv) == ExitCode.POLICY_DENIED
    assert main(argv + ["--json"]) == ExitCode.POLICY_DENIED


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
        "SOURCE_DENIED": 8,
        "SOURCE_CHANGED": 9,
        "POLICY_CHANGED": 10,
        "LIMIT": 11,
        "CANCELLED": 12,
        "TIMEOUT": 13,
        "PLANNING_FAILURE": 14,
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


CHANGES_KEYS = {
    "added",
    "baseline",
    "command",
    "deleted",
    "has_changes",
    "modified",
    "newly_excluded",
    "newly_excluded_count",
    "previous_snapshot_id",
    "repository",
    "schema_version",
    "snapshot_id",
    "unchanged_count",
}
CHANGES_SENTINEL = "SEGRETO-CHANGES-5150"


@pytest.fixture(autouse=True)
def _isolate_user_state(tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    monkeypatch.setenv("XDG_STATE_HOME", str(home / "state"))


def _changes(capsys, repo: Path, state: Path, *extra: str) -> tuple[int, dict]:
    code = main(["changes", str(repo), "--state-dir", str(state), "--json", *extra])
    return code, json.loads(capsys.readouterr().out)


def _databases(state: Path) -> list[Path]:
    return sorted(state.glob("*.sqlite3")) if state.exists() else []


def _first_run(capsys, repo: Path, state: Path) -> dict:
    code, document = _changes(capsys, repo, state)
    assert code == ExitCode.OK
    return document


def test_first_run_creates_baseline_without_reporting_existing_files(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    _write(repo, "docs/b.md", "y")
    state = tmp_path / "state"

    document = _first_run(capsys, repo, state)

    assert document["baseline"] == "created"
    assert document["previous_snapshot_id"] is None
    assert document["added"] == []
    assert document["modified"] == []
    assert document["deleted"] == []
    assert document["has_changes"] is False
    assert document["snapshot_id"].startswith("s1:")
    assert len(_databases(state)) == 1


def test_empty_repository_first_run_succeeds(tmp_path, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()

    document = _first_run(capsys, repo, tmp_path / "state")

    assert document["baseline"] == "created"
    assert document["unchanged_count"] == 0


def test_repeated_execution_updates_baseline_and_counts_unchanged(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    _write(repo, "b.py", "y")
    state = tmp_path / "state"
    _first_run(capsys, repo, state)
    before = _tree_snapshot(repo)

    code, document = _changes(capsys, repo, state)

    assert code == ExitCode.OK
    assert document["baseline"] == "updated"
    assert document["previous_snapshot_id"].startswith("s1:")
    assert document["unchanged_count"] == 2
    assert document["has_changes"] is False
    assert _tree_snapshot(repo) == before


def test_added_file_is_reported(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = tmp_path / "state"
    _first_run(capsys, repo, state)
    _write(repo, "nuovo.py", "novita")

    _, document = _changes(capsys, repo, state)

    assert document["added"] == ["nuovo.py"]
    assert document["has_changes"] is True


def test_modified_file_is_reported(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "versione 1")
    state = tmp_path / "state"
    _first_run(capsys, repo, state)
    _write(repo, "a.py", "versione 2")

    _, document = _changes(capsys, repo, state)

    assert document["modified"] == ["a.py"]
    assert document["has_changes"] is True


def test_deleted_file_is_reported(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    _write(repo, "b.py", "y")
    state = tmp_path / "state"
    _first_run(capsys, repo, state)
    (repo / "b.py").unlink()

    _, document = _changes(capsys, repo, state)

    assert document["deleted"] == ["b.py"]
    assert document["unchanged_count"] == 1


def test_file_that_becomes_ineligible_is_newly_excluded_not_deleted(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = tmp_path / "state"
    _first_run(capsys, repo, state)
    _write(repo, "a.py", b"a" * (1_048_576 + 1))

    code, document = _changes(capsys, repo, state, "--show-denied")

    assert code == ExitCode.OK
    assert document["deleted"] == []
    assert document["newly_excluded_count"] == 1
    assert document["newly_excluded"] == [{"path": "a.py", "reason_code": "too_large"}]


def test_policy_mismatch_is_explicit_error_and_keeps_baseline(
    tmp_path, monkeypatch, capsys
):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = tmp_path / "state"
    _first_run(capsys, repo, state)
    real_config = cli.PolicyConfig
    monkeypatch.setattr(
        cli,
        "PolicyConfig",
        lambda **kwargs: real_config(**{**kwargs, "max_file_size_bytes": 10}),
    )

    code, document = _changes(capsys, repo, state)

    assert code == ExitCode.CHANGE_DETECTION
    assert document["error"]["kind"] == "policy_fingerprint_mismatch"
    assert "added" not in document and "baseline" not in document
    monkeypatch.setattr(cli, "PolicyConfig", real_config)
    code, document = _changes(capsys, repo, state)
    assert code == ExitCode.OK
    assert document["baseline"] == "updated"


def test_cas_conflict_is_explicit_and_never_retried(tmp_path, monkeypatch, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = tmp_path / "state"
    _first_run(capsys, repo, state)
    calls: list[int] = []

    def conflict(self, *args, **kwargs):
        calls.append(1)
        raise BaselineConflictError("conflitto")

    monkeypatch.setattr(RepositoryStateStore, "commit_baseline", conflict)
    code, document = _changes(capsys, repo, state)

    assert code == ExitCode.CHANGE_DETECTION
    assert document["error"]["kind"] == "baseline_conflict"
    assert calls == [1]
    assert "baseline" not in document and "added" not in document


@pytest.mark.parametrize(
    ("error_type", "kind"),
    [(StateStoreError, "state_store_error"), (StateStoreBusyError, "state_store_busy")],
)
def test_sqlite_failure_is_explicit_error_without_sensitive_text(
    tmp_path, monkeypatch, capsys, error_type, kind
):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = tmp_path / "state"
    _first_run(capsys, repo, state)

    def failing_load(self, *args, **kwargs):
        raise error_type(CHANGES_SENTINEL)

    monkeypatch.setattr(RepositoryStateStore, "load_baseline", failing_load)
    code = main(["changes", str(repo), "--state-dir", str(state)])

    captured = capsys.readouterr()
    assert code == ExitCode.CHANGE_DETECTION
    assert "Errore: change_detection (" + kind + ")" in captured.err
    assert CHANGES_SENTINEL not in captured.out + captured.err
    assert captured.out == ""


def test_state_dir_that_is_a_file_is_configuration_error(tmp_path, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = tmp_path / "state"
    state.write_text("non una directory", encoding="utf-8")

    code, document = _changes(capsys, repo, state)

    assert code == ExitCode.CONFIGURATION
    assert document["error"]["kind"] == "configuration_error"


def test_empty_state_dir_argument_is_usage_error(tmp_path, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()

    code = main(["changes", str(repo), "--state-dir", "", "--json"])

    assert code == ExitCode.USAGE
    assert _json_stdout(capsys)["error"]["kind"] == "invalid_argument"


def test_state_dir_inside_repository_is_refused_without_creating_anything(
    tmp_path, capsys
):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = repo / "stato"
    before = _tree_snapshot(repo)

    code, document = _changes(capsys, repo, state)

    assert code == ExitCode.CONFIGURATION
    assert document["error"]["kind"] == "configuration_error"
    assert not state.exists()
    assert _tree_snapshot(repo) == before


def test_repository_relocation_creates_separate_database(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = tmp_path / "state"
    _first_run(capsys, repo, state)
    original_database = _databases(state)[0]
    original_bytes = original_database.read_bytes()
    moved = tmp_path / "moved"
    shutil.copytree(repo, moved)

    document = _first_run(capsys, moved, state)

    assert document["baseline"] == "created"
    assert document["added"] == []
    assert len(_databases(state)) == 2
    assert original_database.read_bytes() == original_bytes


def test_database_of_another_repository_is_refused_and_not_overwritten(
    tmp_path, capsys
):
    repo_a = tmp_path / "a"
    repo_b = tmp_path / "b"
    _write(repo_a, "a.py", "x")
    _write(repo_b, "b.py", "y")
    state = tmp_path / "state"
    _first_run(capsys, repo_a, state)
    _first_run(capsys, repo_b, state)
    name_a = compute_repository_identity(repo_a).removeprefix("v1:") + ".sqlite3"
    name_b = compute_repository_identity(repo_b).removeprefix("v1:") + ".sqlite3"
    shutil.copyfile(state / name_a, state / name_b)
    tampered = (state / name_b).read_bytes()

    code, document = _changes(capsys, repo_b, state)

    assert code == ExitCode.CHANGE_DETECTION
    assert document["error"]["kind"] == "repository_identity_mismatch"
    assert (state / name_b).read_bytes() == tampered


@pytest.mark.skipif(os.name == "nt", reason="permessi POSIX non applicabili su Windows")
def test_posix_state_directory_is_created_private(tmp_path, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = tmp_path / "state"

    _first_run(capsys, repo, state)

    assert stat.S_IMODE(state.stat().st_mode) & 0o077 == 0


@pytest.mark.skipif(os.name == "nt", reason="permessi POSIX non applicabili su Windows")
def test_posix_group_readable_state_directory_is_refused(tmp_path, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = tmp_path / "state"
    state.mkdir()
    state.chmod(0o755)

    code, document = _changes(capsys, repo, state)

    assert code == ExitCode.CONFIGURATION
    assert document["error"]["kind"] == "configuration_error"
    assert _databases(state) == []


@pytest.mark.skipif(os.name == "nt", reason="permessi POSIX non applicabili su Windows")
@pytest.mark.parametrize("mode", [0o705, 0o750, 0o770])
def test_posix_state_directory_with_group_or_other_access_is_refused(
    tmp_path, capsys, mode
):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = tmp_path / "state"
    state.mkdir()
    state.chmod(mode)

    code, document = _changes(capsys, repo, state)

    assert code == ExitCode.CONFIGURATION
    assert document["error"]["kind"] == "configuration_error"
    assert _databases(state) == []


def test_state_directory_mode_argument_depends_on_platform(
    tmp_path, monkeypatch, capsys
):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = tmp_path / "state"
    real_makedirs = os.makedirs
    calls: list[dict] = []

    def spy(name, *args, **kwargs):
        if Path(name) == state:
            calls.append(kwargs)
        return real_makedirs(name, *args, **kwargs)

    monkeypatch.setattr(os, "makedirs", spy)
    _first_run(capsys, repo, state)

    if os.name == "nt":
        # su Windows la modalità non dice nulla: la directory nasce con un'ACL privata
        assert calls == []
        assert is_private(state)
    else:
        assert len(calls) == 1
        assert calls[0] == {"mode": 0o700}


@pytest.mark.skipif(os.name != "nt", reason="ACL Windows")
def test_windows_state_directory_is_usable_by_current_user(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = tmp_path / "state"

    first = _first_run(capsys, repo, state)

    assert state.is_dir()
    assert os.listdir(state)
    databases = _databases(state)
    assert len(databases) == 1
    assert databases[0].read_bytes()[:16] == b"SQLite format 3\x00"

    code, second = _changes(capsys, repo, state)
    assert code == ExitCode.OK
    assert second["baseline"] == "updated"
    assert second["previous_snapshot_id"] == first["snapshot_id"]
    assert len(_databases(state)) == 1


@pytest.mark.skipif(os.name != "nt", reason="accessibilita' Windows")
def test_inaccessible_existing_state_directory_is_refused_not_recreated(
    tmp_path, monkeypatch, capsys
):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = tmp_path / "state"
    state.mkdir()
    real_listdir = os.listdir

    def denied_listdir(path="."):
        if Path(path) == state:
            raise PermissionError(13, "negato", str(path))
        return real_listdir(path)

    monkeypatch.setattr(os, "listdir", denied_listdir)

    code, document = _changes(capsys, repo, state)

    assert code == ExitCode.CONFIGURATION
    assert document["error"]["kind"] == "configuration_error"
    assert _databases(state) == []
    assert state.is_dir()
    assert str(tmp_path) not in json.dumps(document)


def test_state_directory_under_a_file_is_configuration_error(tmp_path, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()
    blocker = tmp_path / "blocker"
    blocker.write_text("non una directory", encoding="utf-8")

    code, document = _changes(capsys, repo, blocker / "state")

    assert code == ExitCode.CONFIGURATION
    assert document["error"]["kind"] == "configuration_error"
    assert str(tmp_path) not in json.dumps(document)


def test_database_access_denied_is_state_store_error_exit_5(
    tmp_path, monkeypatch, capsys
):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = tmp_path / "state"
    _first_run(capsys, repo, state)
    database = _databases(state)[0]
    before = database.read_bytes()
    real_open = open

    def denied_open(file, *args, **kwargs):
        if Path(file) == database:
            raise PermissionError(13, "negato", str(file))
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(cli, "open", denied_open, raising=False)

    code = main(["changes", str(repo), "--state-dir", str(state), "--json"])

    document = _json_stdout(capsys)
    assert code == ExitCode.CHANGE_DETECTION
    assert document["error"]["kind"] == "state_store_error"
    assert str(tmp_path) not in json.dumps(document)
    assert database.read_bytes() == before


def _junction(link: Path, target: Path) -> None:
    created = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    if created.returncode != 0:
        pytest.skip("junction non creabile su questo sistema")


@pytest.mark.skipif(os.name != "nt", reason="junction solo Windows")
def test_junction_to_repository_is_refused(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    link = tmp_path / "link"
    _junction(link, repo)
    before = _tree_snapshot(repo)

    code, document = _changes(capsys, repo, link)

    assert code == ExitCode.CONFIGURATION
    assert document["error"]["kind"] == "configuration_error"
    assert _tree_snapshot(repo) == before


@pytest.mark.skipif(os.name != "nt", reason="junction solo Windows")
def test_junction_to_external_directory_stores_database_in_target(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    external = tmp_path / "external"
    external.mkdir()
    link = tmp_path / "link"
    _junction(link, external)

    code, _ = _changes(capsys, repo, link)
    assert code == ExitCode.OK
    assert list(repo.rglob("*.sqlite3")) == []


def test_changes_json_schema_and_key_order(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = tmp_path / "state"
    _first_run(capsys, repo, state)
    main(["changes", str(repo), "--state-dir", str(state), "--json"])
    raw = capsys.readouterr().out
    document = json.loads(raw)

    assert set(document) == CHANGES_KEYS
    assert list(document) == sorted(document)
    assert document["schema_version"] == 1
    assert document["command"] == "changes"


def test_changes_human_output_reports_success(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = tmp_path / "state"
    main(["changes", str(repo), "--state-dir", str(state)])
    first = capsys.readouterr().out
    _write(repo, "nuovo.py", "novita")

    code = main(["changes", str(repo), "--state-dir", str(state)])
    second = capsys.readouterr().out

    assert "Baseline: creato" in first
    assert "Esito: completato" in first
    assert code == ExitCode.OK
    assert "Baseline: aggiornato" in second
    assert "File aggiunti: 1" in second
    assert "  nuovo.py" in second


def test_changes_output_and_database_contain_no_contents_or_absolute_paths(
    tmp_path, capsys
):
    repo = tmp_path / "repo"
    _write(repo, "codice.py", CHANGES_SENTINEL)
    _write(repo, ".env", CHANGES_SENTINEL)
    state = tmp_path / "state"

    main(["changes", str(repo), "--state-dir", str(state), "--show-denied", "--json"])
    json_out = capsys.readouterr().out
    main(["changes", str(repo), "--state-dir", str(state), "--show-denied"])
    human_out = capsys.readouterr().out

    for output in (json_out, human_out):
        assert CHANGES_SENTINEL not in output
        assert str(tmp_path) not in output
    for database in _databases(state):
        assert CHANGES_SENTINEL.encode() not in database.read_bytes()


def test_changes_never_writes_inside_the_repository(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = tmp_path / "state"
    before = _tree_snapshot(repo)

    _first_run(capsys, repo, state)
    _write(repo, "b.py", "y")
    before = _tree_snapshot(repo)
    _changes(capsys, repo, state)

    assert _tree_snapshot(repo) == before


def test_changes_never_calls_replace_baseline(tmp_path, monkeypatch, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    state = tmp_path / "state"

    def forbidden(self, *args, **kwargs):
        raise AssertionError("replace_baseline non deve essere invocato")

    monkeypatch.setattr(RepositoryStateStore, "replace_baseline", forbidden)
    _first_run(capsys, repo, state)
    code, document = _changes(capsys, repo, state)

    assert code == ExitCode.OK
    assert document["baseline"] == "updated"


def test_default_state_directory_is_outside_repository_and_used(
    tmp_path, monkeypatch, capsys
):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "x")
    monkeypatch.chdir(repo)

    code = main(["changes", "--json"])

    default = cli._default_state_dir()
    assert code == ExitCode.OK
    assert _json_stdout(capsys)["baseline"] == "created"
    assert default is not None
    assert not cli._is_within(default.resolve(), repo.resolve())
    assert len(_databases(default)) == 1


def test_unexpected_exception_during_changes_has_no_traceback(
    tmp_path, monkeypatch, capsys
):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = tmp_path / "state"

    def boom(self):
        raise RuntimeError(CHANGES_SENTINEL)

    monkeypatch.setattr(RepositoryChangeOrchestrator, "detect_changes", boom)
    code, document = _changes(capsys, repo, state)

    assert code == ExitCode.INTERNAL
    assert document["error"]["kind"] == "internal_error"
    assert CHANGES_SENTINEL not in json.dumps(document)


def _write_bytes(path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def test_chunk_human_output_lists_chunk_metadata(tmp_path, capsys):
    _write_bytes(tmp_path / "nota.md", b"# Titolo\n\nTesto.\n")

    assert main(["chunk", "nota.md", "--repository", str(tmp_path)]) == ExitCode.OK

    out = capsys.readouterr().out
    assert "nota.md" in out
    assert "Chunk totali: 1" in out
    assert str(tmp_path) not in out


def test_chunk_json_schema_is_stable_and_has_no_content(tmp_path, capsys):
    _write_bytes(tmp_path / "a.py", b"linea uno\r\nlinea due\r\n")

    assert (
        main(["chunk", "a.py", "--repository", str(tmp_path), "--json"]) == ExitCode.OK
    )

    document = _json_stdout(capsys)
    assert document["command"] == "chunk"
    assert document["schema_version"] == 1
    assert document["source_file"] == "a.py"
    assert document["chunk_count"] == len(document["chunks"]) == 1
    chunk = document["chunks"][0]
    assert set(chunk) == {
        "ordinal",
        "start_offset",
        "end_offset",
        "length",
        "chunk_id",
        "content_hash",
    }
    assert "content" not in chunk
    assert str(tmp_path) not in json.dumps(document)


def test_chunk_output_is_deterministic(tmp_path, capsys):
    _write_bytes(tmp_path / "a.md", ("riga\n" * 400).encode("utf-8"))
    argv = ["chunk", "a.md", "--repository", str(tmp_path), "--json"]

    assert main(argv) == ExitCode.OK
    first = _json_stdout(capsys)
    assert main(argv) == ExitCode.OK
    second = _json_stdout(capsys)

    assert first == second
    assert first["chunk_count"] > 1
    ordinals = [item["ordinal"] for item in first["chunks"]]
    assert ordinals == list(range(len(ordinals)))


def test_chunk_empty_file_is_accepted(tmp_path, capsys):
    _write_bytes(tmp_path / "vuoto.md", b"")

    assert (
        main(["chunk", "vuoto.md", "--repository", str(tmp_path), "--json"])
        == ExitCode.OK
    )
    assert _json_stdout(capsys)["chunk_count"] == 0


def test_chunk_absolute_path_inside_root_is_accepted(tmp_path, capsys):
    target = tmp_path / "src" / "modulo.py"
    _write_bytes(target, b"x = 1\n")

    assert (
        main(["chunk", str(target), "--repository", str(tmp_path), "--json"])
        == ExitCode.OK
    )
    assert _json_stdout(capsys)["source_file"] == "src/modulo.py"


def test_chunk_outside_root_is_denied_without_leaking_paths(tmp_path, capsys):
    outside = tmp_path / "esterno"
    root = tmp_path / "repo"
    _write_bytes(outside / "x.py", b"x = 1\n")
    root.mkdir()

    assert (
        main(["chunk", str(outside / "x.py"), "--repository", str(root)]) != ExitCode.OK
    )
    captured = capsys.readouterr()
    assert str(tmp_path) not in captured.out + captured.err


def test_chunk_traversal_attempt_is_rejected(tmp_path, capsys):
    root = tmp_path / "repo"
    _write_bytes(tmp_path / "segreto.md", b"dato\n")
    root.mkdir()

    assert main(["chunk", "../segreto.md", "--repository", str(root)]) != ExitCode.OK
    assert "dato" not in capsys.readouterr().out


def test_chunk_env_file_is_denied_and_content_not_exposed(tmp_path, capsys):
    _write_bytes(tmp_path / ".env", b"TOKEN=segreto-123\n")

    assert (
        main(["chunk", ".env", "--repository", str(tmp_path), "--json"])
        == ExitCode.POLICY_DENIED
    )
    captured = capsys.readouterr()
    assert "segreto-123" not in captured.out + captured.err


def test_chunk_directory_missing_and_binary_are_denied(tmp_path, capsys):
    (tmp_path / "cartella").mkdir()
    _write_bytes(tmp_path / "binario.bin", b"abc\x00def")

    assert (
        main(["chunk", "cartella", "--repository", str(tmp_path)])
        == ExitCode.POLICY_DENIED
    )
    assert (
        main(["chunk", "mancante.py", "--repository", str(tmp_path)])
        == ExitCode.POLICY_DENIED
    )
    assert main(["chunk", "binario.bin", "--repository", str(tmp_path)]) != ExitCode.OK
    assert "abc" not in capsys.readouterr().out


def test_chunk_does_not_modify_source(tmp_path):
    source = tmp_path / "a.md"
    _write_bytes(source, b"contenuto\r\n")
    before = source.read_bytes()

    assert main(["chunk", "a.md", "--repository", str(tmp_path)]) == ExitCode.OK
    assert source.read_bytes() == before


def test_chunk_external_symlink_and_broken_symlink_are_denied(tmp_path, capsys):
    root = tmp_path / "repo"
    root.mkdir()
    _write_bytes(tmp_path / "fuori.py", b"x = 1\n")
    try:
        (root / "esterno.py").symlink_to(tmp_path / "fuori.py")
        (root / "rotto.py").symlink_to(tmp_path / "non_esiste.py")
    except OSError:
        pytest.skip("creazione di symlink non consentita su questo sistema")

    assert (
        main(["chunk", "esterno.py", "--repository", str(root)])
        == ExitCode.POLICY_DENIED
    )
    assert (
        main(["chunk", "rotto.py", "--repository", str(root)]) == ExitCode.POLICY_DENIED
    )


def test_chunk_invalid_utf8_is_chunking_error(tmp_path, capsys):
    _write_bytes(tmp_path / "bad.md", b"\xff\xfe\xfd")

    assert (
        main(["chunk", "bad.md", "--repository", str(tmp_path), "--json"])
        == ExitCode.CHUNKING
    )
    document = _json_stdout(capsys)
    assert document["error"]["category"] == "chunking"
    assert document["error"]["kind"] == "decode_error"


def test_chunk_access_denied_maps_to_policy_exit(tmp_path, capsys):
    assert (
        main(["chunk", "assente.py", "--repository", str(tmp_path), "--json"])
        == ExitCode.POLICY_DENIED
    )
    assert _json_stdout(capsys)["error"]["kind"] == "access_denied"


def test_chunk_configuration_error_maps_to_config_exit(tmp_path, capsys, monkeypatch):
    from monthasdevmind.knowledge.chunking import text as chunking_text
    from monthasdevmind.knowledge.policy import ConfigurationError

    _write_bytes(tmp_path / "a.md", b"x\n")

    def fail(self, path):
        raise ConfigurationError("configurazione non valida")

    monkeypatch.setattr(chunking_text.TextChunker, "chunk_file", fail)
    assert (
        main(["chunk", "a.md", "--repository", str(tmp_path)]) == ExitCode.CONFIGURATION
    )
    assert "configurazione non valida" not in capsys.readouterr().out


def test_chunk_chunking_error_maps_to_chunking_exit(tmp_path, capsys, monkeypatch):
    from monthasdevmind.knowledge.chunking import text as chunking_text

    _write_bytes(tmp_path / "a.md", b"x\n")

    def fail(self, path):
        raise chunking_text.ChunkingError("unsplittable_boundary")

    monkeypatch.setattr(chunking_text.TextChunker, "chunk_file", fail)
    assert (
        main(["chunk", "a.md", "--repository", str(tmp_path), "--json"])
        == ExitCode.CHUNKING
    )
    assert _json_stdout(capsys)["error"]["kind"] == "unsplittable_boundary"


def test_chunk_unexpected_error_is_internal_without_traceback(
    tmp_path, capsys, monkeypatch
):
    from monthasdevmind.knowledge.chunking import text as chunking_text

    _write_bytes(tmp_path / "a.md", b"x\n")

    def fail(self, path):
        raise RuntimeError("dettaglio-interno-segreto")

    monkeypatch.setattr(chunking_text.TextChunker, "chunk_file", fail)
    assert main(["chunk", "a.md", "--repository", str(tmp_path)]) == ExitCode.INTERNAL
    captured = capsys.readouterr()
    assert "dettaglio-interno-segreto" not in captured.out + captured.err
    assert "Traceback" not in captured.out + captured.err


_NATIVE = pytest.mark.skipif(sys.platform != "win32", reason="Native Windows NTFS")
ALPHA_LABEL = "ALPHA_DRY_RUN_NON_AUTHORITATIVE"
INDEX_KEYS = {
    "command",
    "dry_run",
    "label",
    "mode",
    "previous_binding",
    "schema_version",
    "snapshot_id",
    "targets",
}
ALPHA_PROFILE = {
    "max_eligible_files": 256,
    "max_visited_entries": 2048,
    "max_changed_files": 24,
    "max_deleted_files": 8,
    "max_mutation_targets": 24,
    "max_source_bytes": 16777216,
    "max_chunks": 1024,
    "max_symbols": 2048,
    "max_chunk_utf8_bytes": 2097152,
    "max_embedding_inputs": 512,
    "max_provider_batches": 16,
    "max_embedding_input_bytes": 2097152,
    "max_embedding_coordinates": 524288,
    "max_verification_pages": 64,
    "max_elapsed_seconds": 30.0,
}
PLANNING_SCENARIOS = (
    ("coverage_missing", "incomplete"),
    ("invalid_plan", "invalid_plan"),
    ("observation_stale", "stale"),
    ("path_alias", "conflict"),
)
UNEXPECTED_SCENARIOS = (
    "mutation_denied",
    "provider_failure",
    "store_unavailable",
    "ambiguous_commit",
    "recovery_required",
    "ownership_mismatch",
    "pipeline_or_space_mismatch",
)
DIRECT_SCENARIOS = (
    ("source_denied", ExitCode.SOURCE_DENIED, "source_denied", "source_denied"),
    ("source_changed", ExitCode.SOURCE_CHANGED, "source_changed", "source_changed"),
    ("policy_changed", ExitCode.POLICY_CHANGED, "policy_changed", "policy_changed"),
    ("resource_limit", ExitCode.LIMIT, "limit", "resource_limit"),
    ("cancelled", ExitCode.CANCELLED, "cancelled", "cancelled"),
    ("timeout", ExitCode.TIMEOUT, "timeout", "timeout"),
)


def _as_windows(monkeypatch):
    monkeypatch.setattr(cli, "_is_windows_platform", lambda: True)


def _inject_failure(monkeypatch, scenario):
    from monthasdevmind.knowledge.indexing._errors import _failure

    def run(policy, limits, **kwargs):
        raise _failure(scenario)

    _as_windows(monkeypatch)
    monkeypatch.setattr(cli, "_run_alpha_dry_run", run)


def _error_document(capsys) -> dict:
    document = _json_stdout(capsys)
    assert set(document) == {"command", "error", "schema_version"}
    assert set(document["error"]) == {"category", "kind", "reason_code"}
    assert document["error"]["reason_code"] is None
    assert document["command"] == "index"
    return document


def test_index_help_identifies_experimental_non_authoritative_command(capsys):
    assert main(["index", "--help"]) == ExitCode.OK
    output = capsys.readouterr().out
    assert "Esperimento Alpha" in output
    assert "non autoritativo" in output
    assert "--dry-run" in output
    assert "--json" in output


def test_index_without_dry_run_builds_a_real_lexical_index(tmp_path, capsys):
    # Contratto cambiato (sviluppo M1): senza --dry-run `index` indicizza davvero.
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("def somma(a, b):\n    return a + b\n")
    state = tmp_path / "stato"
    before = sorted(p.name for p in repo.iterdir())
    argv = ["index", str(repo), "--state-dir", str(state), "--no-embeddings", "--json"]
    assert main(argv) == ExitCode.OK
    document = _json_stdout(capsys)
    assert (document["indexed"], document["chunks"] > 0, document["semantic"]) == (
        1,
        True,
        False,
    )
    assert sorted(p.name for p in repo.iterdir()) == before


@pytest.mark.parametrize(
    "flag",
    ["--previous", "--incremental", "--publish", "--recover", "--enroll", "--apply"],
)
def test_index_rejects_forbidden_modes_as_usage_errors(
    tmp_path, monkeypatch, capsys, flag
):
    _as_windows(monkeypatch)
    assert main(["index", str(tmp_path), "--dry-run", flag, SENTINEL]) == (
        ExitCode.USAGE
    )
    captured = capsys.readouterr()
    assert SENTINEL not in captured.out + captured.err


def test_index_invalid_repository_is_usage_error(tmp_path, monkeypatch, capsys):
    _as_windows(monkeypatch)
    missing = tmp_path / "non-esiste"
    assert main(["index", str(missing), "--dry-run", "--json"]) == ExitCode.USAGE
    document = _error_document(capsys)
    assert document["error"]["kind"] == "repository_not_found"
    assert str(tmp_path) not in json.dumps(document)


def test_index_unsupported_platform_fails_closed_before_any_access(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(cli, "_is_windows_platform", lambda: False)

    def forbidden(*args, **kwargs):
        raise AssertionError("nessun accesso prima del controllo di piattaforma")

    monkeypatch.setattr(cli, "_resolve_repository", forbidden)
    monkeypatch.setattr(cli, "_run_alpha_dry_run", forbidden)
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == (
        ExitCode.CONFIGURATION
    )
    document = _error_document(capsys)
    assert document["error"] == {
        "category": "configuration",
        "kind": "platform_unsupported",
        "reason_code": None,
    }


def test_index_invokes_only_initial_pipeline_with_alpha_profile(
    tmp_path, monkeypatch, capsys
):
    import dataclasses

    from monthasdevmind.knowledge.indexing._errors import _failure

    _as_windows(monkeypatch)
    calls = []

    def spy(policy, limits, **kwargs):
        calls.append((type(policy).__name__, limits, kwargs))
        raise _failure("cancelled")

    monkeypatch.setattr(cli, "_run_alpha_dry_run", spy)
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == (ExitCode.CANCELLED)
    ((policy_name, limits, kwargs),) = calls
    assert policy_name == "FileAccessPolicy"
    assert kwargs == {}
    assert dataclasses.asdict(limits) == ALPHA_PROFILE


@_NATIVE
def test_index_valid_initial_dry_run_has_exact_json_schema(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "b.py", "b = 1\n")
    _write(repo, "a.py", "a = 1\n")
    _write(repo, "sub/c.py", "c = 1\n")

    assert main(["index", str(repo), "--dry-run", "--json"]) == ExitCode.OK
    document = _json_stdout(capsys)
    assert set(document) == INDEX_KEYS
    assert document["command"] == "index"
    assert document["schema_version"] == 1
    assert document["label"] == ALPHA_LABEL
    assert document["mode"] == "initial"
    assert document["dry_run"] is True
    assert document["previous_binding"] == "not_applicable"
    assert document["snapshot_id"].startswith("s1:")
    assert document["targets"] == [
        {"operation": "added", "path": "a.py"},
        {"operation": "added", "path": "b.py"},
        {"operation": "added", "path": "sub/c.py"},
    ]


@_NATIVE
def test_index_output_is_deterministic_and_repository_relative(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "a = 1\n")
    _write(repo, "sub/b.py", "b = 1\n")

    assert main(["index", str(repo), "--dry-run", "--json"]) == ExitCode.OK
    first = capsys.readouterr().out
    assert main(["index", str(repo), "--dry-run", "--json"]) == ExitCode.OK
    second = capsys.readouterr().out
    assert first == second
    assert str(repo) not in first
    assert "\\" not in first.split('"targets"', 1)[1]


@_NATIVE
def test_index_human_output_is_labelled_non_authoritative(tmp_path, capsys):
    repo = tmp_path / "repo"
    _write(repo, "a.py", "a = 1\n")
    assert main(["index", str(repo), "--dry-run"]) == ExitCode.OK
    output = capsys.readouterr().out
    assert "non autoritativo" in output
    assert "added a.py" in output
    assert str(repo) not in output


@_NATIVE
def test_index_budget_over_24_targets_is_limit_without_partial_plan(tmp_path, capsys):
    repo = tmp_path / "repo"
    for index in range(25):
        _write(repo, f"f{index:02d}.py", f"x = {index}\n")

    assert main(["index", str(repo), "--dry-run", "--json"]) == ExitCode.LIMIT
    document = _error_document(capsys)
    assert document["error"] == {
        "category": "limit",
        "kind": "resource_limit",
        "reason_code": None,
    }
    assert "targets" not in document


@_NATIVE
def test_index_source_denied_maps_to_exit_8_without_native_detail(
    tmp_path, monkeypatch, capsys
):
    from monthasdevmind.knowledge._strict_windows import _Windows

    repo = tmp_path / "repo"
    _write(repo, "secret.py", "s = 1\n")
    _write(repo, "open.py", "o = 1\n")
    original = _Windows.child

    def child(self, parent, name, **options):
        if name == "secret.py":
            raise PermissionError("native-secret-marker")
        return original(self, parent, name, **options)

    monkeypatch.setattr(_Windows, "child", child)
    assert main(["index", str(repo), "--dry-run", "--json"]) == (ExitCode.SOURCE_DENIED)
    captured = capsys.readouterr()
    assert _json_stdout_from(captured)["error"]["kind"] == "source_denied"
    assert "native-secret-marker" not in captured.out + captured.err
    assert str(repo) not in captured.out + captured.err


@_NATIVE
def test_index_source_changed_maps_to_exit_9(tmp_path, monkeypatch, capsys):
    from monthasdevmind.knowledge import _strict_source as strict

    repo = tmp_path / "repo"
    _write(repo, "a.py", "a = 1\n")
    _write(repo, "b.py", "b = 1\n")
    original = strict._StrictInventory._observe
    changed = []

    def observe_then_change(self, relative, remaining):
        if relative == "a.py" and not changed:
            changed.append(relative)
            (repo / "b.py").write_bytes(b"b = 'changed'\n")
        return original(self, relative, remaining)

    monkeypatch.setattr(strict._StrictInventory, "_observe", observe_then_change)
    assert main(["index", str(repo), "--dry-run", "--json"]) == (
        ExitCode.SOURCE_CHANGED
    )
    assert _json_stdout(capsys)["error"]["kind"] == "source_changed"


@_NATIVE
def test_index_writes_no_database_state_or_sqlite_and_no_f008_mutation(
    tmp_path, monkeypatch, capsys
):
    import sqlite3

    from monthasdevmind.knowledge.store import SQLiteKnowledgeStore

    repo = tmp_path / "repo"
    _write(repo, "a.py", "a = 1\n")

    def forbidden(*args, **kwargs):
        raise AssertionError("nessuna scrittura o accesso SQLite o F008")

    monkeypatch.setattr(sqlite3, "connect", forbidden)
    for name in ("create", "open", "apply_batch"):
        monkeypatch.setattr(SQLiteKnowledgeStore, name, forbidden)

    assert main(["index", str(repo), "--dry-run", "--json"]) == ExitCode.OK
    state = Path(os.environ["LOCALAPPDATA"]) / "MonthasDevMind"
    assert not state.exists()
    document = _json_stdout(capsys)
    assert set(document) == INDEX_KEYS
    assert "complete" not in document
    assert "readiness" not in document
    assert "receipt" not in json.dumps(document).lower()


@pytest.mark.parametrize(
    ("scenario", "exit_code", "category", "kind"), DIRECT_SCENARIOS
)
def test_index_direct_failures_map_to_fixed_exit_codes(
    tmp_path, monkeypatch, capsys, scenario, exit_code, category, kind
):
    _inject_failure(monkeypatch, scenario)
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == exit_code
    document = _error_document(capsys)
    assert document["error"] == {
        "category": category,
        "kind": kind,
        "reason_code": None,
    }


def test_index_configuration_failure_maps_to_exit_4(tmp_path, monkeypatch, capsys):
    _inject_failure(monkeypatch, "invalid_input")
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == (
        ExitCode.CONFIGURATION
    )
    assert _error_document(capsys)["error"]["kind"] == "configuration_error"


@pytest.mark.parametrize(("scenario", "kind"), PLANNING_SCENARIOS)
def test_index_planning_failures_map_to_exit_14_with_specific_kind(
    tmp_path, monkeypatch, capsys, scenario, kind
):
    _inject_failure(monkeypatch, scenario)
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == (
        ExitCode.PLANNING_FAILURE
    )
    document = _error_document(capsys)
    assert document["error"] == {
        "category": "planning_failure",
        "kind": kind,
        "reason_code": None,
    }


@pytest.mark.parametrize("scenario", UNEXPECTED_SCENARIOS)
def test_index_unexpected_domain_categories_fail_closed_as_internal(
    tmp_path, monkeypatch, capsys, scenario
):
    _inject_failure(monkeypatch, scenario)
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == (ExitCode.INTERNAL)
    document = _error_document(capsys)
    assert document["error"] == {
        "category": "internal",
        "kind": "internal_error",
        "reason_code": None,
    }


def test_index_unknown_future_category_fails_closed_without_disclosure(
    tmp_path, monkeypatch, capsys
):
    from monthasdevmind.knowledge.indexing._errors import _failure

    def run(policy, limits, **kwargs):
        error = _failure("invalid_plan")
        error.category = f"futuro-{SENTINEL}"
        raise error

    _as_windows(monkeypatch)
    monkeypatch.setattr(cli, "_run_alpha_dry_run", run)
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == (ExitCode.INTERNAL)
    captured = capsys.readouterr()
    assert SENTINEL not in captured.out + captured.err
    assert _json_stdout_from(captured)["error"]["kind"] == "internal_error"


def test_index_unexpected_python_exception_is_internal_without_traceback(
    tmp_path, monkeypatch, capsys
):
    def boom(policy, limits, **kwargs):
        raise RuntimeError(SENTINEL)

    _as_windows(monkeypatch)
    monkeypatch.setattr(cli, "_run_alpha_dry_run", boom)
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == (ExitCode.INTERNAL)
    captured = capsys.readouterr()
    assert SENTINEL not in captured.out + captured.err
    assert "Traceback" not in captured.out + captured.err


def test_index_adds_no_public_indexing_exports():
    from monthasdevmind.knowledge import indexing

    assert sorted(indexing.__all__) == [
        "IndexingError",
        "IndexingItemResult",
        "IndexingJob",
        "IndexingLimits",
        "IndexingPlan",
        "IndexingReport",
        "PublicationReceipt",
        "ReadinessPublication",
    ]


def _json_stdout_from(captured) -> dict:
    return json.loads(captured.out)


def _valid_alpha_document(**overrides) -> dict:
    document = {
        "schema_version": 1,
        "label": ALPHA_LABEL,
        "mode": "initial",
        "dry_run": True,
        "snapshot_id": "s1:" + "a" * 64,
        "previous_binding": "not_applicable",
        "targets": [
            {"operation": "added", "path": "a.py"},
            {"operation": "added", "path": "b.py"},
        ],
    }
    document.update(overrides)
    return document


class _InjectedResult:
    def __init__(self, document):
        self._document = document

    def to_dict(self):
        return json.loads(json.dumps(self._document))


def _inject_result(monkeypatch, result):
    _as_windows(monkeypatch)
    monkeypatch.setattr(
        cli, "_run_alpha_dry_run", lambda policy, limits, **kwargs: result
    )


def _set_key(key, value):
    def mutate(document):
        document[key] = value
        return document

    return mutate


def _set_targets(*targets):
    return _set_key("targets", list(targets))


def _added(path):
    return {"operation": "added", "path": path}


def _drop_key(key):
    def mutate(document):
        del document[key]
        return document

    return mutate


MALFORMED_RESULTS = [
    ("wrong_label", _set_key("label", "AUTORITATIVO")),
    ("wrong_previous_binding", _set_key("previous_binding", "caller_supplied")),
    ("wrong_mode", _set_key("mode", "incremental")),
    ("dry_run_string", _set_key("dry_run", "true")),
    ("dry_run_false", _set_key("dry_run", False)),
    ("dry_run_int", _set_key("dry_run", 1)),
    ("schema_version_bool", _set_key("schema_version", True)),
    ("schema_version_other", _set_key("schema_version", 2)),
    ("missing_key", _drop_key("snapshot_id")),
    ("extra_key", _set_key("complete", True)),
    ("snapshot_bad_prefix", _set_key("snapshot_id", "s2:" + "a" * 64)),
    ("snapshot_short", _set_key("snapshot_id", "s1:abc")),
    ("snapshot_uppercase", _set_key("snapshot_id", "s1:" + "A" * 64)),
    ("snapshot_not_string", _set_key("snapshot_id", 7)),
    ("targets_dict", _set_key("targets", {"path": "a.py"})),
    ("targets_string", _set_key("targets", "a.py")),
    ("target_not_dict", _set_targets("a.py")),
    (
        "target_extra_key",
        _set_targets({"operation": "added", "path": "a.py", "readiness": True}),
    ),
    ("target_missing_operation", _set_targets({"path": "a.py"})),
    ("target_path_not_str", _set_targets({"operation": "added", "path": 5})),
    ("operation_modified", _set_targets({"operation": "modified", "path": "a.py"})),
    ("operation_deleted", _set_targets({"operation": "deleted", "path": "a.py"})),
    ("duplicate_paths", _set_targets(_added("a.py"), _added("a.py"))),
    ("unsorted_paths", _set_targets(_added("b.py"), _added("a.py"))),
    (
        "more_than_24_targets",
        _set_targets(*[_added(f"f{index:02d}.py") for index in range(25)]),
    ),
    ("absolute_drive_path", _set_targets(_added("C:/secret/a.py"))),
    ("absolute_posix_path", _set_targets(_added("/etc/a.py"))),
    ("parent_traversal", _set_targets(_added("../a.py"))),
    ("embedded_traversal", _set_targets(_added("sub/../a.py"))),
    ("backslash_path", _set_targets(_added("sub\\a.py"))),
    ("empty_path", _set_targets(_added(""))),
    ("dot_path", _set_targets(_added("."))),
    ("control_character_path", _set_targets(_added("a\x01.py"))),
]


@pytest.mark.parametrize(
    "mutate",
    [mutate for _, mutate in MALFORMED_RESULTS],
    ids=[n for n, _ in MALFORMED_RESULTS],
)
def test_malformed_pipeline_result_is_internal_without_partial_output(
    tmp_path, monkeypatch, capsys, mutate
):
    _inject_result(monkeypatch, _InjectedResult(mutate(_valid_alpha_document())))
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == (ExitCode.INTERNAL)
    document = _json_stdout(capsys)
    assert document == {
        "command": "index",
        "error": {
            "category": "internal",
            "kind": "internal_error",
            "reason_code": None,
        },
        "schema_version": 1,
    }


def test_injected_valid_pipeline_result_is_accepted(tmp_path, monkeypatch, capsys):
    _inject_result(monkeypatch, _InjectedResult(_valid_alpha_document()))
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == ExitCode.OK
    document = _json_stdout(capsys)
    assert set(document) == INDEX_KEYS
    assert document["targets"] == [_added("a.py"), _added("b.py")]


def test_result_without_to_dict_is_internal(tmp_path, monkeypatch, capsys):
    _inject_result(monkeypatch, object())
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == ExitCode.INTERNAL
    assert _json_stdout(capsys)["error"]["kind"] == "internal_error"


def test_malformed_result_human_output_is_fixed_and_privacy_safe(
    tmp_path, monkeypatch, capsys
):
    hostile = _added(f"../{SENTINEL}.py")
    _inject_result(
        monkeypatch, _InjectedResult(_set_targets(hostile)(_valid_alpha_document()))
    )
    assert main(["index", str(tmp_path), "--dry-run"]) == ExitCode.INTERNAL
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "Errore: internal (internal_error): errore interno\n"
    assert SENTINEL not in captured.err
    assert str(tmp_path) not in captured.err


def test_malformed_result_json_hides_hostile_path_and_absolute_root(
    tmp_path, monkeypatch, capsys
):
    hostile = _added(str(tmp_path / f"{SENTINEL}.py"))
    _inject_result(
        monkeypatch, _InjectedResult(_set_targets(hostile)(_valid_alpha_document()))
    )
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == ExitCode.INTERNAL
    captured = capsys.readouterr()
    assert SENTINEL not in captured.out + captured.err
    assert str(tmp_path) not in captured.out + captured.err
    assert "Traceback" not in captured.out + captured.err


def test_base_exception_from_pipeline_is_not_caught(tmp_path, monkeypatch):
    def interrupted(policy, limits, **kwargs):
        raise KeyboardInterrupt

    _as_windows(monkeypatch)
    monkeypatch.setattr(cli, "_run_alpha_dry_run", interrupted)
    with pytest.raises(KeyboardInterrupt):
        main(["index", str(tmp_path), "--dry-run", "--json"])


def _repository_inventory(root: Path) -> dict[str, object]:
    import hashlib

    files: dict[str, dict[str, object]] = {}
    directories: list[str] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_dir():
            directories.append(relative)
            continue
        data = path.read_bytes()
        files[relative] = {
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "mtime_ns": path.stat().st_mtime_ns,
        }
    return {"files": files, "directories": directories}


@_NATIVE
def test_index_dry_run_leaves_repository_byte_identical(tmp_path, capsys):
    import re

    repo = tmp_path / "repo"
    _write(repo, "a.py", b"a = 1\n")
    _write(repo, "sub/b.py", b"b = 2\n")
    _write(repo, "sub/c.py", b"c = 3\n")

    local_app_data = Path(os.environ["LOCALAPPDATA"])
    state = local_app_data / "MonthasDevMind"
    assert local_app_data.is_relative_to(tmp_path.parent)
    assert not state.exists()
    before = _repository_inventory(repo)
    assert sorted(before["files"]) == ["a.py", "sub/b.py", "sub/c.py"]
    assert before["directories"] == ["sub"]

    assert main(["index", str(repo), "--dry-run", "--json"]) == ExitCode.OK
    captured = capsys.readouterr()
    document = json.loads(captured.out)

    assert set(document) == INDEX_KEYS
    assert document["command"] == "index"
    assert document["schema_version"] == 1
    assert document["label"] == ALPHA_LABEL
    assert document["mode"] == "initial"
    assert document["dry_run"] is True
    assert document["previous_binding"] == "not_applicable"
    assert re.fullmatch(r"s1:[0-9a-f]{64}", document["snapshot_id"])
    assert document["targets"] == [
        {"operation": "added", "path": "a.py"},
        {"operation": "added", "path": "sub/b.py"},
        {"operation": "added", "path": "sub/c.py"},
    ]
    assert not {"complete", "readiness", "publication", "receipt"} & set(document)
    assert str(repo) not in captured.out + captured.err

    after = _repository_inventory(repo)
    assert set(after["files"]) - set(before["files"]) == set()
    assert set(before["files"]) - set(after["files"]) == set()
    assert after["directories"] == before["directories"]
    assert after == before
    assert not state.exists()


class _FakeStdout:
    """Stream finto: registra i byte solo dopo una write riuscita; nessuna I/O reale."""

    encoding = "utf-8"

    def __init__(self, *, write_error=None, partial=None, flush_error=None):
        self.chunks: list[str] = []
        self.write_calls = 0
        self.flushed = False
        self.states_seen: list[str] = []
        self.tracker = None
        self._write_error = write_error
        self._partial = partial
        self._flush_error = flush_error

    def write(self, text):
        self.write_calls += 1
        self.tracker = cli._OUTPUT.get()
        self.states_seen.append(self.tracker.state.name)
        if self._write_error is not None:
            raise self._write_error
        if self._partial is not None:
            self.chunks.append(text[: self._partial])
            raise OSError("fake partial write")
        self.chunks.append(text)
        return len(text)

    def flush(self):
        self.states_seen.append(self.tracker.state.name)
        if self._flush_error is not None:
            raise self._flush_error
        self.flushed = True

    def getvalue(self) -> str:
        return "".join(self.chunks)


_FIXED_TRANSPORT_DIAGNOSTIC = "Errore: internal (internal_error): errore interno\n"


def _invoke_index(monkeypatch, repository, stdout, *, json_output=True):
    stderr = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)
    argv = ["index", str(repository), "--dry-run"]
    if json_output:
        argv.append("--json")
    return main(argv), stderr.getvalue()


def test_transport_normal_emission_is_one_complete_json_line(tmp_path, monkeypatch):
    _inject_result(monkeypatch, _InjectedResult(_valid_alpha_document()))
    stdout = _FakeStdout()
    code, stderr = _invoke_index(monkeypatch, tmp_path, stdout)
    assert code == ExitCode.OK
    assert stdout.write_calls == 1
    assert stdout.flushed
    assert stdout.getvalue().count("\n") == 1
    document = json.loads(stdout.getvalue())
    assert set(document) == INDEX_KEYS
    assert document["schema_version"] == 1
    assert stderr == ""


def test_transport_state_is_emitting_during_write_and_flush_then_completed(
    tmp_path, monkeypatch
):
    _inject_result(monkeypatch, _InjectedResult(_valid_alpha_document()))
    stdout = _FakeStdout()
    code, _ = _invoke_index(monkeypatch, tmp_path, stdout)
    assert code == ExitCode.OK
    assert stdout.states_seen == ["EMITTING", "EMITTING"]
    assert stdout.tracker.state is cli._OutputState.COMPLETED


@pytest.mark.parametrize(
    "failure",
    [
        {"write_error": OSError("fake write")},
        {"partial": 10},
        {"flush_error": OSError("fake flush")},
        {"flush_error": ValueError("fake flush")},
        {"write_error": RuntimeError("fake write")},
    ],
    ids=[
        "write_oserror_before_bytes",
        "partial_write_then_oserror",
        "flush_oserror",
        "flush_ordinary_exception",
        "write_ordinary_exception",
    ],
)
def test_transport_failure_after_emission_is_exit_1_without_second_document(
    tmp_path, monkeypatch, failure
):
    _inject_result(monkeypatch, _InjectedResult(_valid_alpha_document()))
    stdout = _FakeStdout(**failure)
    code, stderr = _invoke_index(monkeypatch, tmp_path, stdout)
    assert code == ExitCode.INTERNAL
    assert stdout.write_calls == 1
    assert stdout.getvalue().count('"schema_version"') <= 1
    assert stderr == _FIXED_TRANSPORT_DIAGNOSTIC
    combined = stdout.getvalue() + stderr
    for leaked in ("Traceback", "fake", "OSError", "ValueError", "RuntimeError"):
        assert leaked not in combined
    assert str(tmp_path) not in combined


def test_text_mode_transport_failure_is_exit_1_with_fixed_stderr(tmp_path, monkeypatch):
    _inject_result(monkeypatch, _InjectedResult(_valid_alpha_document()))
    stdout = _FakeStdout(write_error=OSError("fake write"))
    code, stderr = _invoke_index(monkeypatch, tmp_path, stdout, json_output=False)
    assert code == ExitCode.INTERNAL
    assert stdout.getvalue() == ""
    assert stderr == _FIXED_TRANSPORT_DIAGNOSTIC


def test_pre_emission_failure_keeps_exit_code_and_single_envelope(
    tmp_path, monkeypatch, capsys
):
    _inject_failure(monkeypatch, "source_denied")
    assert (
        main(["index", str(tmp_path), "--dry-run", "--json"]) == ExitCode.SOURCE_DENIED
    )
    document = _json_stdout(capsys)
    assert document["error"]["kind"] == "source_denied"
    assert document["error"]["category"] == "source_denied"


def test_system_exit_from_command_propagates_unchanged(tmp_path, monkeypatch):
    _as_windows(monkeypatch)

    def interrupted_with_exit(policy, limits, **kwargs):
        raise SystemExit(3)

    monkeypatch.setattr(cli, "_run_alpha_dry_run", interrupted_with_exit)
    stdout = _FakeStdout()
    with pytest.raises(SystemExit) as caught:
        _invoke_index(monkeypatch, tmp_path, stdout)
    assert caught.value.code == 3
    assert stdout.getvalue() == ""


def test_keyboard_interrupt_is_not_mapped_to_cancelled(tmp_path, monkeypatch):
    _as_windows(monkeypatch)

    def interrupted(policy, limits, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "_run_alpha_dry_run", interrupted)
    stdout = _FakeStdout()
    with pytest.raises(KeyboardInterrupt):
        _invoke_index(monkeypatch, tmp_path, stdout)
    assert stdout.getvalue() == ""


def test_transport_contract_does_not_mutate_repository(tmp_path, monkeypatch):
    _write(tmp_path, "a.py", "a = 1\n")
    before = _repository_inventory(tmp_path)
    _inject_result(monkeypatch, _InjectedResult(_valid_alpha_document()))
    _invoke_index(monkeypatch, tmp_path, _FakeStdout(flush_error=OSError("fake")))
    assert _repository_inventory(tmp_path) == before


class _BrokenStream:
    encoding = "utf-8"

    def __init__(self, error):
        self._error = error

    def write(self, text):
        raise self._error

    def flush(self):
        raise self._error


class _BlockingStdout:
    encoding = "utf-8"

    def __init__(self, entered, release):
        self.chunks: list[str] = []
        self._entered = entered
        self._release = release

    def write(self, text):
        self._entered.set()
        self._release.wait(5)
        self.chunks.append(text)
        return len(text)

    def flush(self):
        raise OSError("fake flush")

    def getvalue(self) -> str:
        return "".join(self.chunks)


def test_sequential_invocations_use_independent_state(tmp_path, monkeypatch):
    _inject_result(monkeypatch, _InjectedResult(_valid_alpha_document()))
    failing = _FakeStdout(flush_error=OSError("fake flush"))
    code_one, _ = _invoke_index(monkeypatch, tmp_path, failing)
    healthy = _FakeStdout()
    code_two, stderr_two = _invoke_index(monkeypatch, tmp_path, healthy)
    assert code_one == ExitCode.INTERNAL
    assert failing.getvalue().count("\n") == 1
    assert code_two == ExitCode.OK
    assert healthy.getvalue().count("\n") == 1
    assert stderr_two == ""
    assert cli._OUTPUT.get() is None


def test_nested_invocation_restores_outer_tracker(tmp_path, monkeypatch):
    seen = {}

    def pipeline(policy, limits, **kwargs):
        seen["outer"] = cli._OUTPUT.get()
        seen["nested_code"] = main(["index", "--bogus"])
        seen["after_nested"] = cli._OUTPUT.get()
        return _InjectedResult(_valid_alpha_document())

    _as_windows(monkeypatch)
    monkeypatch.setattr(cli, "_run_alpha_dry_run", pipeline)
    stdout = _FakeStdout(flush_error=OSError("fake flush"))
    code, stderr = _invoke_index(monkeypatch, tmp_path, stdout)
    assert seen["nested_code"] == ExitCode.USAGE
    assert seen["outer"] is not None
    assert seen["after_nested"] is seen["outer"]
    assert code == ExitCode.INTERNAL
    assert stdout.getvalue().count("\n") == 1
    assert _FIXED_TRANSPORT_DIAGNOSTIC in stderr


def test_concurrent_invocation_does_not_reset_emitting_state(tmp_path, monkeypatch):
    entered = threading.Event()
    release = threading.Event()
    blocking = _BlockingStdout(entered, release)
    stderr = io.StringIO()
    _inject_result(monkeypatch, _InjectedResult(_valid_alpha_document()))
    monkeypatch.setattr(sys, "stdout", blocking)
    monkeypatch.setattr(sys, "stderr", stderr)
    codes = {}

    def outer():
        codes["outer"] = main(["index", str(tmp_path), "--dry-run", "--json"])

    worker = threading.Thread(target=outer)
    worker.start()
    assert entered.wait(5)
    codes["inner"] = main(["index", "--bogus"])
    release.set()
    worker.join(5)
    assert not worker.is_alive()
    assert codes["inner"] == ExitCode.USAGE
    assert codes["outer"] == ExitCode.INTERNAL
    assert blocking.getvalue().count("\n") == 1
    assert _FIXED_TRANSPORT_DIAGNOSTIC in stderr.getvalue()


@pytest.mark.parametrize(
    "error",
    [OSError("fake stderr"), ValueError("fake stderr")],
    ids=["oserror", "other"],
)
def test_text_error_with_broken_stderr_keeps_exit_code_without_traceback(
    monkeypatch, error
):
    stdout = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", _BrokenStream(error))
    assert main(["index", "--bogus"]) == ExitCode.USAGE
    assert stdout.getvalue() == ""


def test_transport_failure_with_broken_stderr_is_exit_1_without_second_document(
    tmp_path, monkeypatch
):
    _inject_result(monkeypatch, _InjectedResult(_valid_alpha_document()))
    monkeypatch.setattr(sys, "stderr", _BrokenStream(OSError("fake stderr")))
    stdout = _FakeStdout(write_error=OSError("fake write"))
    monkeypatch.setattr(sys, "stdout", stdout)
    assert main(["index", str(tmp_path), "--dry-run", "--json"]) == ExitCode.INTERNAL
    assert stdout.getvalue() == ""
    assert stdout.write_calls == 1


def test_completed_then_ordinary_exception_is_exit_1_with_single_document(
    tmp_path, monkeypatch
):
    _inject_result(monkeypatch, _InjectedResult(_valid_alpha_document()))
    original_write_json = cli._write_json

    def write_then_fail(document):
        original_write_json(document)
        raise RuntimeError("fake failure after completed")

    monkeypatch.setattr(cli, "_write_json", write_then_fail)
    stdout = _FakeStdout()
    code, stderr = _invoke_index(monkeypatch, tmp_path, stdout)
    assert code == ExitCode.INTERNAL
    assert stdout.tracker.state is cli._OutputState.COMPLETED
    assert stdout.getvalue().count("\n") == 1
    assert stderr == _FIXED_TRANSPORT_DIAGNOSTIC
    assert "fake failure" not in stdout.getvalue() + stderr


def test_text_usage_error_keeps_exit_code_2(monkeypatch):
    stderr = io.StringIO()
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", stderr)
    assert main(["index", "--bogus"]) == ExitCode.USAGE
    assert stderr.getvalue().startswith("Errore: usage (invalid_argument)")
