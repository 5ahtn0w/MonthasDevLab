"""Comando ``specs`` (E09) e chiavi di configurazione ``specs.*``."""

import json
from pathlib import Path

import pytest

import monthasdevmind
from monthasdevmind import cli_specs
from monthasdevmind.cli import ExitCode, main
from monthasdevmind.config import ConfigError, ConfigurationManager

CLEAN = """# Gestionale

## Requisiti funzionali

- FR-1: l'utente deve poter accedere con email e password
- FR-2: il sistema deve esportare gli ordini in CSV

## Criteri di accettazione

- AC-1: dato un utente registrato, quando inserisce le credenziali, allora entra
"""
DIRTY = CLEAN + "\n## Vincoli\n\n- FR-3: il sistema deve essere veloce\n"


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """Cartella di lavoro senza file di configurazione utente né variabili d'ambiente."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    for name in ("MONTHASDEVMIND_SPECS_ASSIST", "MONTHASDEVMIND_SPECS_DISABLED_RULES"):
        monkeypatch.delenv(name, raising=False)
    repository = tmp_path / "repo"
    specs = repository / "docs"
    specs.mkdir(parents=True)
    (specs / "app.md").write_text(CLEAN, encoding="utf-8")
    return repository


def _run(capsys, repository: Path, *arguments: str) -> tuple[int, str]:
    code = main(["specs", *arguments, "--repository", str(repository)])
    return code, capsys.readouterr().out


def test_help_lists_the_specs_command(capsys):
    assert main(["--help"]) == 0
    assert "specs" in capsys.readouterr().out


def test_import_reports_documents_and_exit_zero_when_complete(workspace, capsys):
    code, out = _run(
        capsys, workspace, "import", "--source", str(workspace / "docs"), "--json"
    )
    document = json.loads(out)
    assert code == ExitCode.OK
    assert document["complete"] is True
    assert [item["relative_path"] for item in document["documents"]] == ["app.md"]
    assert "specifications" not in document
    assert "FR-1" not in out  # senza --full il testo delle sezioni non esce


def test_import_full_carries_the_sections_and_partial_import_exits_seven(
    workspace, capsys
):
    (workspace / "docs" / "logo.png").write_bytes(b"x")
    code, out = _run(
        capsys,
        workspace,
        "import",
        "--source",
        str(workspace / "docs"),
        "--json",
        "--full",
    )
    document = json.loads(out)
    assert code == ExitCode.PARTIAL
    assert document["import"]["rejected"] == [
        {"reason_code": "unsupported_format", "relative_path": "logo.png"}
    ]
    assert document["specifications"]["documents"][0]["sections"][0]["section_path"]


def test_extract_prints_requirements_with_provenance(workspace, capsys):
    source = str(workspace / "docs" / "app.md")
    code, out = _run(capsys, workspace, "extract", "--source", source, "--json")
    document = json.loads(out)
    assert code == ExitCode.OK
    assert [item["explicit_id"] for item in document["requirements"]] == [
        "FR-1",
        "FR-2",
        "AC-1",
    ]
    assert document["requirements"][0]["refs"][0]["start_line"] == 5
    assert document["stats"]["assist_status"] == "not_requested"
    code, text = _run(capsys, workspace, "extract", "--source", source)
    assert code == ExitCode.OK
    assert "Requisiti: 3" in text and "FR-2  [functional]" in text


def test_validate_ready_is_zero_and_not_ready_is_seven(workspace, capsys):
    source = str(workspace / "docs")
    code, out = _run(capsys, workspace, "validate", "--source", source, "--json")
    assert (code, json.loads(out)["status"]) == (ExitCode.OK, "ready")
    (workspace / "docs" / "app.md").write_text(DIRTY, encoding="utf-8")
    code, out = _run(capsys, workspace, "validate", "--source", source, "--json")
    document = json.loads(out)
    assert (code, document["status"]) == (ExitCode.PARTIAL, "needs_clarification")
    assert [item["rule_id"] for item in document["findings"]] == ["VAL-TST-001"]
    code, text = _run(capsys, workspace, "validate", "--source", source)
    assert code == ExitCode.PARTIAL
    assert "Validazione: needs_clarification" in text and "regole eseguite" in text


def test_validate_can_disable_a_rule_and_refuses_an_unknown_one(workspace, capsys):
    (workspace / "docs" / "app.md").write_text(DIRTY, encoding="utf-8")
    source = str(workspace / "docs")
    code, out = _run(
        capsys,
        workspace,
        "validate",
        "--source",
        source,
        "--json",
        "--disable-rule",
        "VAL-TST-001",
    )
    document = json.loads(out)
    assert (code, document["status"]) == (ExitCode.OK, "ready")
    assert document["rules_disabled"] == ["VAL-TST-001"]
    code = main(
        [
            "specs",
            "validate",
            "--source",
            source,
            "--repository",
            str(workspace),
            "--json",
        ]
        + ["--disable-rule", "VAL-TST-01"]
    )
    error = json.loads(capsys.readouterr().out)["error"]
    assert (code, error["kind"]) == (ExitCode.USAGE, "unknown_rule")


def test_missing_source_and_empty_source_are_errors_without_paths(workspace, capsys):
    code = main(
        ["specs", "import", "--source", str(workspace / "assente"), "--json"]
        + ["--repository", str(workspace)]
    )
    out = capsys.readouterr().out
    assert code == ExitCode.USAGE
    assert json.loads(out)["error"]["kind"] == "specification_source_invalid"
    assert str(workspace) not in out
    empty = workspace / "vuota"
    empty.mkdir()
    (empty / "foto.png").write_bytes(b"x")
    code = main(
        [
            "specs",
            "import",
            "--source",
            str(empty),
            "--json",
            "--repository",
            str(workspace),
        ]
    )
    error = json.loads(capsys.readouterr().out)["error"]
    assert code == ExitCode.SOURCE_DENIED
    assert (error["kind"], error["reason_code"]) == (
        "no_specifications_found",
        "unsupported_format",
    )


def test_source_is_required(workspace, capsys):
    assert main(["specs", "import", "--repository", str(workspace)]) == ExitCode.USAGE


# ── configurazione: locale di default ────────────────────────────────────────────────


def test_assist_is_off_by_default_and_the_project_file_cannot_turn_it_on(workspace):
    config, _ = ConfigurationManager().load(workspace)
    assert config.specs.assist is False
    assert config.specs.max_file_bytes == 2 * 1024 * 1024
    (workspace / ".monthasdevmind.toml").write_text(
        "[specs]\nassist = true\n", encoding="utf-8"
    )
    with pytest.raises(ConfigError) as error:
        ConfigurationManager().load(workspace)
    assert [(d.code, d.key) for d in error.value.diagnostics] == [
        ("key_not_allowed_in_project", "specs.assist")
    ]
    # una chiave non fidata della stessa sezione dal file di progetto invece passa
    (workspace / ".monthasdevmind.toml").write_text(
        "[specs]\nmax_files = 7\n", encoding="utf-8"
    )
    config, _ = ConfigurationManager().load(workspace)
    assert (config.specs.max_files, config.specs.assist) == (7, False)


class _CountingProvider:
    name = "finto"

    def __init__(self):
        self.calls = 0

    def complete(self, request):
        self.calls += 1
        raise AssertionError("il provider non va chiamato")


def _arguments(workspace: Path, *, assist: bool):
    from argparse import Namespace
    from dataclasses import replace

    config, _ = ConfigurationManager().load(workspace)
    config = replace(config, specs=replace(config.specs, assist=assist))
    return Namespace(
        action="validate",
        source=str(workspace / "docs"),
        full=False,
        disable_rule=[],
        glossary=[],
        json=True,
        app_config=config,
    )


def test_provider_is_ignored_unless_assist_is_enabled_in_configuration(
    workspace, capsys
):
    from monthasdevmind import cli

    provider = _CountingProvider()
    code = cli_specs.run_specs(
        _arguments(workspace, assist=False), cli, assist=provider
    )
    document = json.loads(capsys.readouterr().out)
    assert (code, provider.calls, document["assist_status"]) == (0, 0, "not_requested")


def test_assist_enabled_without_a_provider_is_declared_unavailable(workspace, capsys):
    from monthasdevmind import cli

    code = cli_specs.run_specs(_arguments(workspace, assist=True), cli)
    document = json.loads(capsys.readouterr().out)
    assert (code, document["assist_status"], document["status"]) == (
        0,
        "unavailable",
        "ready",
    )


def test_assist_enabled_with_a_provider_reaches_it(workspace, capsys):
    from monthasdevmind import cli
    from monthasdevmind.specs.assist import AssistResponse

    class Provider:
        name = "finto"
        calls = 0

        def complete(self, request):
            Provider.calls += 1
            key = (
                "requirements" if request.task == "extract_requirements" else "findings"
            )
            return AssistResponse(json.dumps({key: []}))

    code = cli_specs.run_specs(
        _arguments(workspace, assist=True), cli, assist=Provider()
    )
    document = json.loads(capsys.readouterr().out)
    assert Provider.calls >= 2
    assert (code, document["assist_status"]) == (0, "used")


def test_disabled_rules_come_from_configuration_too(workspace, capsys):
    (workspace / "docs" / "app.md").write_text(DIRTY, encoding="utf-8")
    (workspace / ".monthasdevmind.toml").write_text(
        '[specs]\ndisabled_rules = "VAL-TST-001, VAL-UND-001"\n', encoding="utf-8"
    )
    code, out = _run(
        capsys, workspace, "validate", "--source", str(workspace / "docs"), "--json"
    )
    document = json.loads(out)
    assert code == ExitCode.OK
    assert document["rules_disabled"] == ["VAL-TST-001", "VAL-UND-001"]


def test_config_explain_lists_the_specs_keys(workspace, capsys):
    assert main(["config", "explain", "--repository", str(workspace), "--json"]) == 0
    keys = {item["key"] for item in json.loads(capsys.readouterr().out)["values"]}
    assert {"specs.assist", "specs.max_files", "specs.disabled_rules"} <= keys


# ── sorgenti: niente rete, niente provider concreti ──────────────────────────────────


def test_specs_package_imports_no_network_client_and_no_model_sdk():
    base = Path(monthasdevmind.__file__).parent
    sources = sorted(
        path
        for package in ("specs", "design", "planning", "traceability", "acceptance")
        for path in (base / package).glob("*.py")
    )
    assert len(sources) == 18
    forbidden = (
        "socket",
        "urllib",
        "http.client",
        "requests",
        "subprocess",
        "openai",
        "anthropic",
        "ollama",
    )
    for path in [*sources, Path(cli_specs.__file__)]:
        text = path.read_text(encoding="utf-8")
        imports = [
            line for line in text.split("\n") if line.startswith(("import ", "from "))
        ]
        assert not [
            line for line in imports if any(name in line for name in forbidden)
        ], path.name
