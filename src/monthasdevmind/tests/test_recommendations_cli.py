"""E06 — comando ``recommendations`` end-to-end su una repo costruita."""

import hashlib
import json
from pathlib import Path

import pytest

from monthasdevmind.cli import ExitCode, main
from monthasdevmind.private_fs import is_private, private_dir

BARE = (
    "def carica(path):\n"
    '    """Legge un file."""\n'
    "    try:\n"
    "        return open(path).read()\n"
    "    except:\n"
    "        return None\n"
)


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "__init__.py").write_text("")
    (repo / "pkg" / "core.py").write_text(
        '"""Modulo."""\n\n\ndef helper(x):\n    return x + 1\n\n\n'
        "def risky(s):\n    return eval(s)\n\n\n" + BARE
    )
    (repo / "pkg" / "use.py").write_text(
        'from pkg.core import helper\n\n\ndef run():\n    """Usa helper."""\n'
        "    return helper(1)\n"
    )
    (repo / ".env").write_text("TOKEN=segreto\n")
    return repo


def _tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def _cli(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr().out
    return code, (json.loads(out) if "--json" in argv and out.strip() else out)


@pytest.fixture
def indexed(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    repo, state = _repo(tmp_path), tmp_path / "state"
    private_dir(state)
    common = ["--repository", str(repo), "--state-dir", str(state), "--no-ruff"]
    code, _ = _cli(capsys, "recommendations", "generate", *common, "--json")
    # indice assente: errore, non «nessuna raccomandazione»
    assert code == ExitCode.CONFIGURATION
    assert (
        main(
            ["index", str(repo), "--no-embeddings", "--state-dir", str(state), "--json"]
        )
        == 0
    )
    capsys.readouterr()
    return repo, state, common


def test_cli_recommendations_generate_complete_read_only(indexed, capsys):
    repo, _, common = indexed
    before = _tree_hash(repo)
    code, doc = _cli(capsys, "recommendations", "generate", *common, "--json")
    assert _tree_hash(repo) == before
    assert code == ExitCode.OK and doc["complete"] is True
    by_rule = {r["rule_id"]: r for r in doc["recommendations"]}
    bare = by_rule["bare-except"]
    assert bare["target"] == "pkg/core.py::carica"
    assert bare["evidence"][0]["line"] == 16
    assert all(r["verification_steps"] for r in doc["recommendations"])
    again = _cli(capsys, "recommendations", "generate", *common, "--json")[1]
    # idempotente sullo stesso snapshot
    assert again["recommendations"] == doc["recommendations"]


def test_cli_recommendations_with_agents_adds_security_and_partial_without_target(
    indexed, capsys
):
    _, _, common = indexed
    code, _ = _cli(capsys, "recommendations", "generate", *common, "--agents", "--json")
    assert code == ExitCode.USAGE  # agenti spenti per impostazione
    code, doc = _cli(
        capsys,
        "recommendations",
        "generate",
        *common,
        "--agents",
        "--enable",
        "--target",
        "helper",
        "--json",
    )
    sec = [r for r in doc["recommendations"] if r["category"] == "security"]
    assert [r["target"] for r in sec] == ["pkg/core.py::risky"]
    code, doc = _cli(
        capsys, "recommendations", "generate", *common, "--agents", "--enable", "--json"
    )
    assert code == ExitCode.PARTIAL  # testing senza bersaglio: agenti incompleti
    assert "agents_incomplete" in [d["code"] for d in doc["diagnostics"]]


def test_cli_recommendations_stale_index_and_unknown_target(indexed, capsys):
    repo, _, common = indexed
    code, _ = _cli(
        capsys, "recommendations", "generate", *common, "--target", "nessuno", "--json"
    )
    assert code == ExitCode.USAGE
    (repo / "pkg" / "use.py").write_text("x = 2\n")
    code, _ = _cli(capsys, "recommendations", "generate", *common, "--json")
    assert code == ExitCode.SOURCE_CHANGED


def test_cli_recommendations_score_profiles_rank_same_set(indexed, capsys):
    _, _, common = indexed
    code, base = _cli(capsys, "recommendations", "score", *common, "--json")
    assert code == ExitCode.OK
    ranked = base["ranked"]
    assert [r["rank"] for r in ranked] == list(range(1, len(ranked) + 1))
    scores = [r["score"] for r in ranked]
    assert scores == sorted(scores, reverse=True)
    for r in ranked:
        total = sum(f["contribution"] for f in r["breakdown"]["factors"])
        assert (
            round(min(100, max(0, total - r["breakdown"]["penalty"])), 2) == r["score"]
        )
    code, quick = _cli(
        capsys, "recommendations", "score", *common, "--profile", "quick_wins", "--json"
    )
    assert quick["policy"]["profile"] == "quick_wins"
    assert {r["id"] for r in quick["ranked"]} == {r["id"] for r in ranked}


def test_cli_recommendations_history_record_list_transition_show(indexed, capsys):
    repo, state, common = indexed
    before = _tree_hash(repo)
    code, rec = _cli(capsys, "recommendations", "record", *common, "--json")
    assert code == ExitCode.OK and rec["counts"]["created"] >= 1
    code, again = _cli(capsys, "recommendations", "record", *common, "--json")
    assert again["counts"]["created"] == 0
    assert again["counts"]["unchanged"] == rec["counts"]["created"]
    code, page = _cli(capsys, "recommendations", "list", *common, "--json")
    assert page["total"] == rec["counts"]["created"]
    stream = next(v for v in page["items"] if v["rule_id"] == "bare-except")[
        "stream_id"
    ]
    args = ["--id", stream, "--json"]
    code, _ = _cli(
        capsys,
        "recommendations",
        "transition",
        *common,
        *args,
        "--event",
        "implemented",
        "--expected-version",
        "1",
    )
    assert code == ExitCode.USAGE  # open -> implemented senza accettazione
    code, _ = _cli(
        capsys,
        "recommendations",
        "transition",
        *common,
        *args,
        "--event",
        "accepted",
        "--expected-version",
        "7",
    )
    assert code == ExitCode.USAGE  # versione superata
    code, shown = _cli(
        capsys,
        "recommendations",
        "transition",
        *common,
        *args,
        "--event",
        "accepted",
        "--expected-version",
        "1",
        "--actor",
        "revisore",
    )
    assert (
        code == ExitCode.OK and shown["status"] == "accepted" and shown["version"] == 2
    )
    assert [e["type"] for e in shown["events"]] == ["created", "accepted"]
    assert shown["events"][1]["actor"] == "revisore"
    code, _ = _cli(capsys, "recommendations", "show", *common, "--id", "rh-x", "--json")
    assert code == ExitCode.USAGE
    code, trend = _cli(capsys, "recommendations", "trend", *common, "--json")
    assert trend["by_status"]["accepted"] == 1
    assert _tree_hash(repo) == before
    assert is_private(state / "recommendations.sqlite")


def test_cli_recommendations_feedback_summary_export_proposals(
    indexed, capsys, tmp_path
):
    repo, _, common = indexed
    _cli(capsys, "recommendations", "record", *common, "--json")
    page = _cli(capsys, "recommendations", "list", *common, "--json")[1]
    stream = page["items"][0]["stream_id"]
    fb = ["--id", stream, "--json"]
    code, _ = _cli(
        capsys, "recommendations", "feedback", *common, *fb, "--useful", "yes"
    )
    assert code == ExitCode.USAGE  # motivo obbligatorio
    code, first = _cli(
        capsys,
        "recommendations",
        "feedback",
        *common,
        *fb,
        "--useful",
        "no",
        "--reason",
        "inaccurate",
        "--comment",
        "token=abc123 da rivedere",
    )
    assert code == ExitCode.OK and first["revision"] == 1 and "comment" not in first
    code, second = _cli(
        capsys,
        "recommendations",
        "feedback",
        *common,
        *fb,
        "--useful",
        "yes",
        "--reason",
        "accurate",
        "--rating",
        "4",
    )
    assert second["revision"] == 2
    code, _ = _cli(
        capsys,
        "recommendations",
        "feedback",
        *common,
        "--id",
        "rh-assente",
        "--useful",
        "yes",
        "--reason",
        "accurate",
        "--json",
    )
    assert code == ExitCode.USAGE
    code, summary = _cli(
        capsys, "recommendations", "feedback-summary", *common, "--by", "rule", "--json"
    )
    assert summary["denominator"] == 1 and summary["superseded_revisions"] == 1
    out = tmp_path / "export.csv"
    code, exported = _cli(
        capsys,
        "recommendations",
        "feedback-export",
        *common,
        "--output",
        str(out),
        "--format",
        "csv",
        "--json",
    )
    assert exported["records"] == 2 and "abc123" not in out.read_text()
    code, _ = _cli(
        capsys,
        "recommendations",
        "feedback-export",
        *common,
        "--output",
        str(out),
        "--json",
    )
    assert code == ExitCode.USAGE  # mai sovrascritto
    code, props = _cli(
        capsys,
        "recommendations",
        "feedback-proposals",
        *common,
        "--min-samples",
        "1",
        "--json",
    )
    assert props["applied"] is False and props["proposals"][0]["applied"] is False
    assert not (repo / "export.csv").exists()


def test_symbol_at_never_names_the_module(tmp_path):
    # funzione alla riga 1 che finisce col file: a pari estensione vinceva il modulo
    # («m.py::m» invece di «m.py::calcola»); una riga a livello di modulo non ha simbolo
    from monthasdevmind.cli_recommendations import _symbol_at

    (tmp_path / "m.py").write_text(
        "def calcola(a, b):\n    return a + b\n", encoding="utf-8"
    )
    (tmp_path / "n.py").write_text(
        "X = 1\n\n\nclass C:\n    def run(self):\n        return X\n", encoding="utf-8"
    )
    at = _symbol_at(tmp_path)
    assert at("m.py", 1) == "calcola"
    assert at("m.py", 2) == "calcola"
    assert at("n.py", 1) is None
    assert at("n.py", 6) == "C.run"
