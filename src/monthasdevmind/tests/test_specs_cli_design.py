"""Comando ``specs`` per F047-F049: ``design``, ``plan``, ``trace``, e il testo dei
requisiti stampato senza segreti."""

import json
import sqlite3
from pathlib import Path

import pytest

from monthasdevmind.cli import ExitCode, main
from monthasdevmind.cli_specs import TRACE_DB
from monthasdevmind.config import ConfigError, ConfigurationManager

SHOP = """# Negozio

## Catalogo

- FR-1: il sistema deve mostrare i prodotti
- FR-2: il sistema deve filtrare i prodotti per categoria
- AC-1: dato un catalogo pieno, quando si apre la pagina, allora compaiono i prodotti

## Ordini

- FR-3: il sistema deve creare un ordine e per i prezzi usa il Catalogo
- AC-2: dato un carrello pieno, quando si conferma, allora nasce un ordine
"""
BLOCKED = SHOP + (
    "\n## Sicurezza\n\n"
    "- FR-8: il sistema deve salvare la password in chiaro\n"
    "- FR-9: il sistema non deve salvare la password in chiaro\n"
)
CYCLE = SHOP.replace(
    "- FR-2: il sistema deve filtrare i prodotti per categoria",
    "- FR-2: il sistema deve filtrare i prodotti e per le giacenze usa gli Ordini",
)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    for name in (
        "MONTHASDEVMIND_SPECS_ASSIST",
        "MONTHASDEVMIND_SPECS_DESIGN_STYLE",
        "MONTHASDEVMIND_SPECS_MAX_FEATURE_SIZE",
    ):
        monkeypatch.delenv(name, raising=False)
    repository = tmp_path / "repo"
    (repository / "docs").mkdir(parents=True)
    (repository / "docs" / "app.md").write_text(SHOP, encoding="utf-8")
    return repository


def _run(capsys, repository: Path, *arguments: str) -> tuple[int, str, str]:
    code = main(["specs", *arguments, "--repository", str(repository)])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _json(capsys, repository: Path, *arguments: str) -> tuple[int, dict]:
    code, out, _ = _run(capsys, repository, *arguments, "--json")
    return code, json.loads(out)


def _source(repository: Path) -> str:
    return str(repository / "docs")


def _tree(root: Path) -> list[tuple[str, int]]:
    return sorted(
        (path.relative_to(root).as_posix(), path.stat().st_size)
        for path in root.rglob("*")
        if path.is_file()
    )


def _requirement_ids(capsys, repository: Path) -> dict[str, str]:
    _, document = _json(capsys, repository, "extract", "--source", _source(repository))
    return {
        item["explicit_id"]: item["requirement_id"] for item in document["requirements"]
    }


# ── design ──────────────────────────────────────────────────────────────────────────


def test_design_prints_a_draft_and_exits_zero(workspace, capsys):
    code, document = _json(capsys, workspace, "design", "--source", _source(workspace))

    assert code == ExitCode.OK
    assert (document["action"], document["status"]) == ("design", "draft")
    assert [c["component_id"] for c in document["components"]] == ["catalogo", "ordini"]
    assert document["coverage"]["uncovered"] == 0
    assert document["style_origin"] == "proposed"
    assert document["validation"] == {"status": "ready", "complete": True}

    code, out, _ = _run(capsys, workspace, "design", "--source", _source(workspace))
    assert code == ExitCode.OK
    assert "Architettura ARC-" in out and "ordini  [module]" in out
    assert "richiede catalogo.api" in out


def test_design_markdown_carries_the_diagram(workspace, capsys):
    code, out, _ = _run(
        capsys, workspace, "design", "--source", _source(workspace), "--markdown"
    )
    assert code == ExitCode.OK
    assert out.startswith("# Proposta di architettura ARC-")
    assert "```mermaid" in out and "c_ordini --> c_catalogo" in out


def test_design_takes_the_style_from_argument_or_configuration(workspace, capsys):
    _, by_argument = _json(
        capsys,
        workspace,
        "design",
        "--source",
        _source(workspace),
        "--style",
        "layered",
    )
    assert (by_argument["style"], by_argument["style_origin"]) == ("layered", "given")

    (workspace / ".monthasdevmind.toml").write_text(
        '[specs]\ndesign_style = "hexagonal"\n', encoding="utf-8"
    )
    _, by_config = _json(capsys, workspace, "design", "--source", _source(workspace))
    assert (by_config["style"], by_config["style_origin"]) == ("hexagonal", "given")
    _, override = _json(
        capsys,
        workspace,
        "design",
        "--source",
        _source(workspace),
        "--style",
        "library",
    )
    assert override["style"] == "library"


def test_unknown_style_is_a_usage_error(workspace, capsys):
    code, out, err = _run(
        capsys,
        workspace,
        "design",
        "--source",
        _source(workspace),
        "--style",
        "castello",
    )
    assert code == ExitCode.USAGE and out == ""
    assert "unknown_style" in err

    (workspace / ".monthasdevmind.toml").write_text(
        '[specs]\ndesign_style = "castello"\n', encoding="utf-8"
    )
    with pytest.raises(ConfigError):
        ConfigurationManager().load(workspace)


def test_design_refuses_a_blocked_validation_unless_a_reason_is_given(
    workspace, capsys
):
    (workspace / "docs" / "app.md").write_text(BLOCKED, encoding="utf-8")
    code, out, err = _run(capsys, workspace, "design", "--source", _source(workspace))
    assert code == ExitCode.PARTIAL and out == ""
    assert "validation_not_ready" in err and "blocked" in err

    code, document = _json(
        capsys,
        workspace,
        "design",
        "--source",
        _source(workspace),
        "--override-reason",
        "prototipo interno",
    )
    assert code == ExitCode.OK
    assert document["override_reason"] == "prototipo interno"
    assert "validation_override:blocked" in document["risks"]

    code, _, err = _run(
        capsys,
        workspace,
        "design",
        "--source",
        _source(workspace),
        "--override-reason",
        " ",
    )
    assert code == ExitCode.USAGE and "empty_override_reason" in err


def test_design_with_a_cycle_is_invalid_and_exits_seven(workspace, capsys):
    (workspace / "docs" / "app.md").write_text(CYCLE, encoding="utf-8")
    code, document = _json(capsys, workspace, "design", "--source", _source(workspace))
    assert code == ExitCode.PARTIAL
    assert document["status"] == "invalid"
    assert document["violations"][0]["kind"] == "dependency_cycle"

    code, out, err = _run(capsys, workspace, "plan", "--source", _source(workspace))
    assert code == ExitCode.PARTIAL and out == ""
    assert "architecture_invalid" in err


def test_design_and_plan_write_nothing(workspace, capsys, tmp_path):
    before = _tree(tmp_path)
    for action in ("design", "plan"):
        _run(capsys, workspace, action, "--source", _source(workspace))
        _run(capsys, workspace, action, "--source", _source(workspace), "--json")
    _run(capsys, workspace, "design", "--source", _source(workspace), "--markdown")
    _run(capsys, workspace, "plan", "--source", _source(workspace), "--card", "ordini")
    assert _tree(tmp_path) == before


# ── plan ────────────────────────────────────────────────────────────────────────────


def test_plan_orders_the_features_and_exits_zero(workspace, capsys):
    code, document = _json(
        capsys,
        workspace,
        "plan",
        "--source",
        _source(workspace),
        "--existing-id",
        "F001",
    )
    assert code == ExitCode.OK
    assert document["status"] == "ready_for_review"
    assert document["waves"] == [["catalogo"], ["ordini"]]
    assert document["critical_path"] == ["catalogo", "ordini"]
    assert document["unplanned_requirement_ids"] == []
    assert document["id_collisions"] == ["F001"]
    assert [f["suggested_id"] for f in document["features"]] == ["F002", "F003"]

    code, out, _ = _run(capsys, workspace, "plan", "--source", _source(workspace))
    assert code == ExitCode.OK
    assert "2 funzionalità in 2 ondate" in out
    assert "percorso critico: catalogo -> ordini" in out


def test_plan_card_prints_a_draft_card_and_an_unknown_key_is_an_error(
    workspace, capsys
):
    code, out, _ = _run(
        capsys, workspace, "plan", "--source", _source(workspace), "--card", "ordini"
    )
    assert code == ExitCode.OK
    assert out.startswith("# F002 — Ordini\n")
    assert out.count("\n## ") == 10
    assert "- [ ] dato un carrello pieno" in out

    code, out, err = _run(
        capsys, workspace, "plan", "--source", _source(workspace), "--card", "inventata"
    )
    assert code == ExitCode.USAGE and out == "" and "unknown_feature" in err


def test_max_feature_size_comes_from_configuration(workspace, capsys):
    (workspace / ".monthasdevmind.toml").write_text(
        "[specs]\nmax_feature_size = 1\n", encoding="utf-8"
    )
    _, document = _json(capsys, workspace, "plan", "--source", _source(workspace))
    flags = {f["feature_key"]: f["needs_split"] for f in document["features"]}
    assert flags == {"catalogo": True, "ordini": False}


# ── trace ───────────────────────────────────────────────────────────────────────────


def _annotate(workspace: Path, ids: dict[str, str]) -> None:
    (workspace / "app").mkdir()
    (workspace / "tests").mkdir()
    (workspace / "app" / "catalogo.py").write_text(
        f"def mostra():\n    # req: {ids['FR-1']}\n    return []\n\n\n"
        "def orfano():\n    return 0\n",
        encoding="utf-8",
    )
    (workspace / "tests" / "test_catalogo.py").write_text(
        f"def test_mostra():\n    # req: {ids['FR-1']}\n    assert True\n\n\n"
        "def test_altro():\n    # req: REQ-ffffffffff\n    # req: non-un-id\n    assert True\n",
        encoding="utf-8",
    )


def test_trace_builds_the_matrix_and_records_outside_the_repository(
    workspace, capsys, tmp_path
):
    ids = _requirement_ids(capsys, workspace)
    _annotate(workspace, ids)
    state = tmp_path / "state"
    before = _tree(workspace)
    code, document = _json(
        capsys,
        workspace,
        "trace",
        "--source",
        _source(workspace),
        "--state-dir",
        str(state),
    )

    assert code == ExitCode.OK
    assert document["complete"] is True and document["recorded"] is True
    assert document["by_status"] == {"tested": 1, "untraced": 4}
    assert document["coverage"] == {"declared": 1, "inferred": 0, "verified": 0}
    assert document["dangling_references"] == ["REQ-ffffffffff"]
    assert document["annotation_problems"] == [
        {"path": "tests/test_catalogo.py", "line": 8, "kind": "malformed_annotation"}
    ]
    assert (document["unlinked_symbols"], document["unlinked_tests"]) == (1, 0)
    assert document["plan_status"] == "ready_for_review"
    row = next(
        r for r in document["matrix"]["rows"] if r["requirement_id"] == ids["FR-1"]
    )
    assert (row["status"], row["feature_key"]) == ("tested", "catalogo")
    assert row["criteria"] == []
    assert _tree(workspace) == before
    with sqlite3.connect(state / TRACE_DB) as conn:
        assert conn.execute("SELECT COUNT(*) FROM trace_links").fetchone()[0] == 3
    conn.close()

    # seconda corsa: nessun collegamento in più
    _json(
        capsys,
        workspace,
        "trace",
        "--source",
        _source(workspace),
        "--state-dir",
        str(state),
    )
    with sqlite3.connect(state / TRACE_DB) as conn:
        assert conn.execute("SELECT COUNT(*) FROM trace_links").fetchone()[0] == 3
    conn.close()


def test_trace_shows_stale_links_after_the_source_changes(workspace, capsys, tmp_path):
    ids = _requirement_ids(capsys, workspace)
    _annotate(workspace, ids)
    arguments = (
        "trace",
        "--source",
        _source(workspace),
        "--state-dir",
        str(tmp_path / "state"),
    )
    _, first = _json(capsys, workspace, *arguments)
    assert first["stale_link_ids"] == []

    source = workspace / "app" / "catalogo.py"
    source.write_text(
        source.read_text(encoding="utf-8").replace(f"    # req: {ids['FR-1']}\n", ""),
        encoding="utf-8",
    )
    code, second = _json(capsys, workspace, *arguments)
    row = next(
        r for r in second["matrix"]["rows"] if r["requirement_id"] == ids["FR-1"]
    )

    # l'annotazione tolta dal codice resta nel deposito, segnata come obsoleta
    assert code == ExitCode.OK
    assert len(second["stale_link_ids"]) == 1 and len(row["links"]) == 2
    assert row["status"] == "tested"  # resta il collegamento del test, non toccato
    with sqlite3.connect(tmp_path / "state" / TRACE_DB) as conn:
        assert conn.execute("SELECT COUNT(*) FROM trace_links").fetchone()[0] == 3
    conn.close()


def test_trace_no_record_writes_nowhere(workspace, capsys, tmp_path):
    _annotate(workspace, _requirement_ids(capsys, workspace))
    state = tmp_path / "state"
    before = _tree(tmp_path)
    code, out, _ = _run(
        capsys,
        workspace,
        "trace",
        "--source",
        _source(workspace),
        "--state-dir",
        str(state),
        "--no-record",
    )
    assert code == ExitCode.OK
    assert "registrati: no" in out and "tested 1" in out
    assert _tree(tmp_path) == before and not state.exists()


def test_trace_refuses_a_state_directory_inside_the_repository(workspace, capsys):
    code, out, _ = _run(
        capsys,
        workspace,
        "trace",
        "--source",
        _source(workspace),
        "--state-dir",
        str(workspace / "stato"),
    )
    assert code == ExitCode.CONFIGURATION and out == ""
    assert not (workspace / "stato").exists()


def test_trace_promotes_to_verified_only_with_a_passed_declared_test(
    workspace, capsys, tmp_path
):
    ids = _requirement_ids(capsys, workspace)
    _annotate(workspace, ids)
    evidence = tmp_path / "esiti.json"

    def run(results) -> dict:
        evidence.write_text(json.dumps(results), encoding="utf-8")
        _, document = _json(
            capsys,
            workspace,
            "trace",
            "--source",
            _source(workspace),
            "--no-record",
            "--evidence",
            str(evidence),
        )
        return document

    test = "tests/test_catalogo.py::tests.test_catalogo.test_mostra"
    failed = run([{"test": test, "passed": False}])
    assert (failed["promoted"], failed["coverage"]["verified"]) == (0, 0)
    other = run(
        [
            {
                "test": "tests/test_catalogo.py::tests.test_catalogo.assente",
                "passed": True,
            }
        ]
    )
    assert (other["promoted"], other["by_status"].get("verified")) == (0, None)
    assert other["evidence_unmatched"] == 1
    passed = run([{"test": test, "passed": True}])
    assert (passed["promoted"], passed["coverage"]["verified"]) == (1, 1)
    assert passed["by_status"] == {"untraced": 4, "verified": 1}
    assert passed["evidence_unmatched"] == 0


def test_trace_accepts_the_test_identifier_as_pytest_writes_it(
    workspace, capsys, tmp_path
):
    ids = _requirement_ids(capsys, workspace)
    _annotate(workspace, ids)
    evidence = tmp_path / "esiti.json"

    def run(test: str, passed: bool = True) -> dict:
        evidence.write_text(
            json.dumps([{"test": test, "passed": passed}]), encoding="utf-8"
        )
        _, document = _json(
            capsys,
            workspace,
            "trace",
            "--source",
            _source(workspace),
            "--no-record",
            "--evidence",
            str(evidence),
        )
        return document

    short = run("tests/test_catalogo.py::test_mostra")
    assert (short["promoted"], short["evidence_unmatched"]) == (1, 0)
    assert short["coverage"]["verified"] == 1
    assert run("tests/test_catalogo.py::test_mostra", passed=False)["promoted"] == 0
    # stesso nome in un altro file, o solo la coda del nome: non è lo stesso test
    for wrong in ("tests/test_altro.py::test_mostra", "tests/test_catalogo.py::mostra"):
        document = run(wrong)
        assert (document["promoted"], document["evidence_unmatched"]) == (0, 1)


@pytest.mark.parametrize(
    "content",
    ["non json", "{}", '[{"test": "t"}]', '[{"test": 1, "passed": true}]', "[3]"],
)
def test_invalid_evidence_file_is_a_usage_error(workspace, capsys, tmp_path, content):
    evidence = tmp_path / "esiti.json"
    evidence.write_text(content, encoding="utf-8")
    code, out, err = _run(
        capsys,
        workspace,
        "trace",
        "--source",
        _source(workspace),
        "--no-record",
        "--evidence",
        str(evidence),
    )
    assert code == ExitCode.USAGE and out == "" and "evidence_invalid" in err
    code, _, err = _run(
        capsys,
        workspace,
        "trace",
        "--source",
        _source(workspace),
        "--no-record",
        "--evidence",
        str(tmp_path / "assente.json"),
    )
    assert code == ExitCode.USAGE and "evidence_invalid" in err


def test_trace_exports_csv_and_markdown(workspace, capsys):
    ids = _requirement_ids(capsys, workspace)
    _annotate(workspace, ids)
    arguments = ("trace", "--source", _source(workspace), "--no-record")
    code, out, _ = _run(capsys, workspace, *arguments, "--csv")
    assert code == ExitCode.OK
    lines = out.strip().split("\n")
    assert lines[0].startswith("requirement_id,explicit_id,kind,status,feature")
    assert len(lines) == 6
    assert f"{ids['FR-1']},FR-1,functional,tested,catalogo" in out

    code, out, _ = _run(capsys, workspace, *arguments, "--markdown")
    assert code == ExitCode.OK and out.startswith("# Matrice di tracciabilità")


def test_trace_still_works_when_the_plan_cannot_be_built(workspace, capsys):
    (workspace / "docs" / "app.md").write_text(CYCLE, encoding="utf-8")
    code, document = _json(
        capsys, workspace, "trace", "--source", _source(workspace), "--no-record"
    )
    assert code == ExitCode.OK
    assert document["plan_status"] == "unavailable:architecture_invalid"
    assert all(row["feature_key"] is None for row in document["matrix"]["rows"])


def test_trace_does_not_run_the_code_it_reads(workspace, capsys, tmp_path):
    marker = tmp_path / "eseguito"
    (workspace / "evil.py").write_text(
        f"# req: REQ-0123456789\nopen({str(marker)!r}, 'w').write('x')\n",
        encoding="utf-8",
    )
    code, document = _json(
        capsys, workspace, "trace", "--source", _source(workspace), "--no-record"
    )
    assert code == ExitCode.OK
    assert document["dangling_references"] == ["REQ-0123456789"]
    assert not marker.exists()


# ── testo dei requisiti in uscita ───────────────────────────────────────────────────


def test_extract_prints_secrets_redacted_and_leaves_ids_and_provenance_alone(
    workspace, capsys
):
    clean_ids = _requirement_ids(capsys, workspace)
    secret = SHOP.replace(
        "- FR-2: il sistema deve filtrare i prodotti per categoria",
        "- FR-2: il sistema deve collegarsi con password=hunter2segreto al listino",
    )
    (workspace / "docs" / "app.md").write_text(secret, encoding="utf-8")
    code, out, _ = _run(
        capsys, workspace, "extract", "--source", _source(workspace), "--json"
    )
    document = json.loads(out)
    by_explicit = {item["explicit_id"]: item for item in document["requirements"]}

    assert code == ExitCode.OK
    assert "hunter2segreto" not in out
    assert by_explicit["FR-2"]["text"] == (
        "il sistema deve collegarsi con password=<redacted> al listino"
    )
    assert by_explicit["FR-2"]["redacted"] is True
    assert by_explicit["FR-2"]["refs"][0]["start_line"] == 6
    # l'innocente: un requisito senza segreti esce identico e senza il segnale
    assert by_explicit["FR-1"]["text"] == "il sistema deve mostrare i prodotti"
    assert "redacted" not in by_explicit["FR-1"]
    assert by_explicit["FR-1"]["requirement_id"] == clean_ids["FR-1"]

    for action in ("extract", "validate", "design", "plan"):
        _, text, error = _run(capsys, workspace, action, "--source", _source(workspace))
        assert "hunter2segreto" not in text + error, action
    _, card, _ = _run(
        capsys, workspace, "plan", "--source", _source(workspace), "--card", "catalogo"
    )
    assert "hunter2segreto" not in card


def test_new_keys_are_listed_by_config_explain(workspace, capsys):
    assert main(["config", "explain", "--repository", str(workspace)]) == 0
    out = capsys.readouterr().out
    assert "specs.design_style" in out and "specs.max_feature_size" in out
