"""F017 — analisi della qualità del codice."""

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from monthasdevmind.intelligence.dependencies import collect_facts
from monthasdevmind.intelligence.graph import build_graph
from monthasdevmind.intelligence.quality import (
    AstMetricsPlugin,
    CodeQualityAnalyzer,
    GraphRulesPlugin,
    RuffPlugin,
    severity_for_ruff,
)
from monthasdevmind.intelligence.symbols import extract_symbols

LONG = (
    "def lunga():\n"
    + "".join(f"    x{i} = {i}\n" for i in range(90))
    + "    return 0\n"
)
MANY = "def molti(a, b, c, d, e, f, g, h):\n    return a\n"
COMPLEX = (
    "def ramificata(x):\n"
    + "".join(f"    if x == {i}:\n        return {i}\n" for i in range(13))
    + "    return -1\n"
)
DEEP = (
    "def profonda(x):\n    if x:\n        for i in x:\n            while i:\n                with open(i) as f:\n"
    "                    if f:\n                        return 1\n    return 0\n"
)
BARE = "def nuda():\n    try:\n        return 1\n    except:\n        return 0\n"
CLEAN = "def pulita(x):\n    return x + 1\n\n\nclass C:\n    def m(self, a, b, c, d, e, f, g):\n        return a\n"

FILES = {
    "src/q/lunga.py": LONG,
    "src/q/molti.py": MANY,
    "src/q/compl.py": COMPLEX,
    "src/q/deep.py": DEEP,
    "src/q/nuda.py": BARE,
    "src/q/pulita.py": CLEAN,
    "src/q/rotto.py": "def rotto(:\n",
    "web/a.js": "export const x = 1;\n",
}


def _ast(files=FILES):
    return AstMetricsPlugin(lambda rel: files[rel])


def _rules(result):
    return sorted((f.file, f.rule_id) for f in result.findings)


def test_quality_ast_rules_on_fixtures_and_clean_code_passes():
    result = _ast().run(Path("/r"), sorted(FILES))
    assert _rules(result) == [
        ("src/q/compl.py", "MDM003"),
        ("src/q/deep.py", "MDM004"),
        ("src/q/lunga.py", "MDM001"),
        ("src/q/molti.py", "MDM002"),
        ("src/q/nuda.py", "MDM007"),
        ("src/q/rotto.py", "MDM000"),
    ]
    assert result.reason == "non_python_files_not_measured=1"
    evidence = {f.rule_id: f.evidence for f in result.findings}
    assert (
        evidence["MDM001"] == "lines=92>80" and evidence["MDM002"] == "parameters=8>7"
    )
    assert all(
        "x0 = 0" not in f.evidence + f.message for f in result.findings
    )  # niente contenuto


class _Done(SimpleNamespace):
    pass


def _ruff(
    stdout=b"[]", returncode=0, exc=None, which="/usr/bin/ruff", calls=None, **kwargs
):
    def runner(argv, **opts):
        if calls is not None:
            calls.append((argv, opts))
        if exc:
            raise exc
        return _Done(returncode=returncode, stdout=stdout, stderr=b"")

    return RuffPlugin(which=lambda name: which, runner=runner, **kwargs)


def _item(root, file, code, row, col=1, fix=None):
    return {
        "filename": str(root / file),
        "code": code,
        "message": f"m {code}",
        "location": {"row": row, "column": col},
        "fix": fix,
    }


def test_quality_ruff_success_findings_and_safe_invocation(tmp_path):
    calls = []
    out = json.dumps(
        [
            _item(tmp_path, "src/q/nuda.py", "E722", 4, 5, {"applicability": "safe"}),
            _item(tmp_path, "src/q/molti.py", "F401", 1),
            _item(Path("/altrove"), "x.py", "F401", 1),
            {
                "filename": str(tmp_path / "src/q/rotto.py"),
                "code": None,
                "message": "SyntaxError",
                "location": {"row": 1, "column": 10},
                "fix": None,
            },
        ]
    ).encode()
    result = _ruff(out, returncode=1, calls=calls).run(
        tmp_path, ["src/q/nuda.py", "src/q/molti.py", "web/a.js"]
    )
    assert result.status == "ok"
    assert [
        (f.file, f.rule_id, f.severity, f.fixable) for f in sorted(result.findings)
    ] == [
        ("src/q/molti.py", "ruff:F401", "error", False),
        ("src/q/nuda.py", "ruff:E722", "warning", True),
        ("src/q/rotto.py", "ruff:syntax-error", "error", False),
    ]
    argv, opts = calls[0]
    assert argv[1:7] == [
        "check",
        "--output-format",
        "json",
        "--no-fix",
        "--no-cache",
        "--quiet",
    ]
    assert argv[argv.index("--") + 1 :] == [
        "src/q/nuda.py",
        "src/q/molti.py",
    ]  # solo Python, dopo --
    assert opts["shell"] is False and opts["cwd"] == str(tmp_path) and opts["timeout"]
    assert set(opts["env"]) == {"PATH", "HOME", "LANG"}


def test_quality_ruff_timeout_bad_exit_invalid_json_are_isolated_failures(tmp_path):
    files = ["src/q/a.py"]
    assert (
        _ruff(exc=subprocess.TimeoutExpired("ruff", 1)).run(tmp_path, files).reason
        == "timeout"
    )
    assert _ruff(returncode=2).run(tmp_path, files).reason == "exit_2"
    for bad in (b"non json", b'{"a": 1}', b'[{"filename": "x"}]'):
        result = _ruff(bad).run(tmp_path, files)
        assert (result.status, result.reason) == ("failed", "invalid_output")
    report = CodeQualityAnalyzer([_ast(), _ruff(b"rotto")]).analyze(
        tmp_path, sorted(FILES)
    )
    assert not report.complete
    tools = {t["name"]: t for t in report.to_json()["tools"]}
    assert (
        tools["ruff"]["status"] == "failed"
        and tools["ast"]["status"] == "ok"
        and tools["ast"]["findings"] == 6
    )


def test_quality_missing_tool_and_executable_inside_repository(tmp_path):
    assert _ruff(which=None).run(tmp_path, ["a.py"]).reason == "ruff_not_installed"
    inside = tmp_path / ".venv" / "bin" / "ruff"
    inside.parent.mkdir(parents=True)
    inside.write_text("#!/bin/sh\n")
    calls = []
    result = _ruff(which=str(inside), calls=calls).run(tmp_path, ["a.py"])
    assert (result.status, result.reason, calls) == (
        "unavailable",
        "executable_inside_repository",
        [],
    )
    report = CodeQualityAnalyzer([_ruff(which=None)]).analyze(tmp_path, ["a.py"])
    assert report.to_json()["unavailable"] == ["ruff"] and report.complete is False


def test_quality_huge_output_and_too_many_findings_are_bounded(tmp_path):
    assert (
        _ruff(b"[" + b" " * 2000 + b"]", max_output=1000).run(tmp_path, ["a.py"]).reason
        == "output_too_large"
    )
    many = json.dumps(
        [_item(tmp_path, "a.py", "E501", i) for i in range(1, 51)]
    ).encode()
    result = _ruff(many, max_findings=10).run(tmp_path, ["a.py"])
    assert len(result.findings) == 10 and result.truncated
    assert (
        CodeQualityAnalyzer([_ruff(many, max_findings=10)])
        .analyze(tmp_path, ["a.py"])
        .complete
        is False
    )


def test_quality_deduplication_and_severity_table(tmp_path):
    out = json.dumps([_item(tmp_path, "src/q/nuda.py", "E722", 4, 5)]).encode()
    report = CodeQualityAnalyzer([_ast(), _ruff(out)]).analyze(tmp_path, sorted(FILES))
    bare = [f for f in report.findings if f.file == "src/q/nuda.py"]
    assert [(f.rule_id, f.tool) for f in bare] == [("ruff:E722", "ruff")]
    assert report.deduplicated == 1
    assert [
        severity_for_ruff(c)
        for c in (
            "E999",
            "F401",
            "E501",
            "W291",
            "B006",
            "S101",
            "PLR0913",
            "I001",
            "UP035",
            None,
        )
    ] == [
        "error",
        "error",
        "warning",
        "warning",
        "warning",
        "warning",
        "warning",
        "info",
        "info",
        "error",
    ]
    severities = [f.severity for f in report.findings]
    assert severities == sorted(
        severities, key={"error": 0, "warning": 1, "info": 2}.get
    )


def test_quality_graph_rules_cycle_and_private_without_callers():
    files = {
        "src/g/__init__.py": "",
        "src/g/a.py": "import g.b\n\ndef _usata():\n    return 1\n\ndef pubblica():\n    return _usata()\n\ndef _morta():\n    return 2\n\ndef _in_tabella():\n    return 3\n\nTABELLA = {'x': _in_tabella}\n",
        "src/g/b.py": "import g.a\n",
    }
    graph = build_graph(
        [collect_facts(t, p) for p, t in files.items()],
        {p: extract_symbols(t, p).symbols for p, t in files.items()},
        "s",
    )
    assert "_in_tabella" in {
        f.message.split()[2]
        for f in GraphRulesPlugin(lambda: graph).run(Path("/r"), sorted(files)).findings
        if f.rule_id == "MDM006"
    }
    result = GraphRulesPlugin(lambda: graph, files.__getitem__).run(
        Path("/r"), sorted(files)
    )
    assert _rules(result) == [("src/g/a.py", "MDM005"), ("src/g/a.py", "MDM006")]
    dead = next(f for f in result.findings if f.rule_id == "MDM006")
    assert "_morta" in dead.message and dead.severity == "info"

    def missing():
        raise FileNotFoundError

    assert GraphRulesPlugin(missing).run(Path("/r"), []).status == "unavailable"


def test_quality_broken_plugin_does_not_falsify_the_others():
    class Rotto:
        name = "rotto"

        def run(self, root, files):
            raise RuntimeError("boom")

    report = CodeQualityAnalyzer([Rotto(), _ast()]).analyze(Path("/r"), sorted(FILES))
    data = report.to_json()
    assert {t["name"]: t["status"] for t in data["tools"]} == {
        "rotto": "failed",
        "ast": "ok",
    }
    assert data["counts"]["total"] == 6 and data["complete"] is False
    assert all(f["tool"] and f["rule_id"] for f in data["findings"])


@pytest.mark.parametrize("flag", [[], ["--no-ruff"]])
def test_quality_cli_end_to_end_on_a_small_repo(tmp_path, monkeypatch, capsys, flag):
    from monthasdevmind.cli import main

    root = tmp_path / "repo"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "nuda.py").write_text(BARE)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setattr(
        "monthasdevmind.intelligence.quality.shutil.which", lambda name: None
    )
    code = main(
        [
            "quality",
            "--repository",
            str(root),
            "--state-dir",
            str(tmp_path / "s"),
            "--json",
            *flag,
        ]
    )
    data = json.loads(capsys.readouterr().out)
    assert (
        code == 7 and data["complete"] is False
    )  # grafo assente (e ruff assente): parziale, mai «tutto bene»
    assert "graph" in data["unavailable"]
    assert [f["rule_id"] for f in data["findings"]] == ["MDM007"]
