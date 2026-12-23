"""F015 — grafo del codice."""

import json
import os

import pytest

from monthasdevmind.intelligence.dependencies import collect_python_facts
from monthasdevmind.intelligence.graph import (
    CodeGraph,
    GraphEdge,
    GraphNode,
    GraphStore,
    NodeKind,
)
from monthasdevmind.intelligence.symbols import extract_symbols
from monthasdevmind.private_fs import is_private

FILES = {
    "src/g/__init__.py": "",
    "src/g/a.py": "from g.b import uno\n\ndef usa():\n    return uno()\n",
    "src/g/b.py": "from g import c\n\ndef uno():\n    return c.due()\n",
    "src/g/c.py": "import g.b\n\ndef due():\n    return 2\n",
    "src/g/d.py": "import requests\nfrom g.manca import x\n",
}


def _updates(files):
    return {
        path: (
            str(hash(text)),
            extract_symbols(text, path).symbols,
            collect_python_facts(text, path),
        )
        for path, text in files.items()
    }


def _store(tmp_path, files, name="g.sqlite3"):
    store = GraphStore(tmp_path / name)
    store.apply(_updates(files), files)
    return store


def test_graph_nodes_have_stable_name_ids_and_every_edge_has_valid_nodes(tmp_path):
    graph = _store(tmp_path, FILES).load()
    ids = {node.id for node in graph.nodes()}
    assert {"module:g.a", "symbol:g.a.usa", "symbol:g.b.uno", "file:src/g/a.py"} <= ids
    for edge in graph.edges():
        assert edge.source in ids and edge.target in ids
    assert graph.node("external:requests").kind is NodeKind.EXTERNAL
    assert graph.node("unresolved:g.manca.x").kind is NodeKind.UNRESOLVED


def test_graph_calls_and_imports_are_typed_with_confidence_and_evidence(tmp_path):
    graph = _store(tmp_path, FILES).load()
    calls = [e for e in graph.edges() if e.kind == "calls"]
    assert ("symbol:g.a.usa", "symbol:g.b.uno") in {(e.source, e.target) for e in calls}
    usa = next(e for e in calls if e.source == "symbol:g.a.usa")
    assert (usa.confidence, usa.evidence_file, usa.evidence_line) == (
        "confirmed",
        "src/g/a.py",
        4,
    )


def test_graph_traversal_limits_truncate_with_a_flag_not_a_crash(tmp_path):
    graph = _store(tmp_path, FILES).load()
    full = graph.predecessors("symbol:g.c.due", max_depth=5)
    assert "symbol:g.a.usa" in full.depth and not full.truncated
    short = graph.predecessors("symbol:g.c.due", max_depth=1)
    assert "symbol:g.a.usa" not in short.depth and short.truncated
    tiny = graph.predecessors("symbol:g.c.due", max_nodes=2)
    assert len(tiny.nodes) == 2 and tiny.truncated
    with pytest.raises(KeyError):
        graph.successors("symbol:non.esiste")


def test_graph_shortest_paths_and_module_cycles(tmp_path):
    graph = _store(tmp_path, FILES).load()
    paths, truncated = graph.shortest_paths("symbol:g.a.usa", "symbol:g.c.due")
    assert (
        paths == [["symbol:g.a.usa", "symbol:g.b.uno", "symbol:g.c.due"]]
        and not truncated
    )
    assert graph.module_cycles() == [["module:g.b", "module:g.c"]]


def test_graph_incremental_updates_equal_a_rebuild_from_scratch(tmp_path):
    store = _store(tmp_path, FILES)
    changed = dict(FILES)
    changed["src/g/b.py"] = (
        "\n\nfrom g import c\n\ndef uno():\n    return c.due() + 1\n"  # spostato
    )
    del changed["src/g/d.py"]  # cancellato
    changed["src/g/e.py"] = "from g.a import usa\n"  # nuovo
    store.apply(
        {p: _updates(changed)[p] for p in ("src/g/b.py", "src/g/e.py")}, changed
    )
    rebuilt = _store(tmp_path, changed, "da-zero.sqlite3").load()
    incremental = store.load()
    assert json.dumps(incremental.to_json(), sort_keys=True) == json.dumps(
        rebuilt.to_json(), sort_keys=True
    )
    assert incremental.node("external:requests") is None


def test_graph_serialization_is_deterministic_and_snapshot_changes_with_content(
    tmp_path,
):
    first = _store(tmp_path, FILES).load()
    again = _store(tmp_path, dict(reversed(list(FILES.items()))), "bis.sqlite3").load()
    assert json.dumps(first.to_json()) == json.dumps(again.to_json())
    other = _store(
        tmp_path, {**FILES, "src/g/c.py": "def due():\n    return 3\n"}, "ter.sqlite3"
    ).load()
    assert other.snapshot_id != first.snapshot_id


def test_graph_store_file_is_private(tmp_path):
    store = _store(tmp_path, FILES)
    if os.name != "nt":
        assert is_private(store.path)


def test_graph_rejects_edges_with_missing_nodes():
    graph = CodeGraph("s")
    graph.upsert_nodes([GraphNode("module:a", NodeKind.MODULE, "a")])
    with pytest.raises(ValueError):
        graph.replace_edges(
            "module:a",
            [GraphEdge("module:a", "module:fantasma", "imports", "confirmed")],
        )
