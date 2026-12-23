"""Client stdio senza SDK e senza rete."""

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from monthasdevmind.integrations import mcp
from monthasdevmind.knowledge.local_index import index_repository


def rpc(method, rid=None, **params):
    msg = {"jsonrpc": "2.0", "method": method, "params": params}
    if rid is not None:
        msg["id"] = rid
    return json.dumps(msg) + "\n"


def call(name="search", **args):
    return rpc("tools/call", 3, name=name, arguments=args)


def client(root, state, request, *options):
    messages = (
        rpc(
            "initialize",
            1,
            protocolVersion="2025-06-18",
            clientInfo={"name": "probe", "version": "1"},
            capabilities={},
        )
        + rpc("notifications/initialized")
        + rpc("tools/list", 2)
        + request
    )
    p = subprocess.run(
        [
            sys.executable,
            "-m",
            "monthasdevmind",
            "mcp",
            "--repository",
            str(root),
            "--state-dir",
            str(state),
            *options,
        ],
        input=messages,
        capture_output=True,
        text=True,
        timeout=45,
        check=True,
    )
    assert not p.stderr
    init, tools, *answers = map(json.loads, p.stdout.splitlines())
    assert init["result"]["serverInfo"]["name"] == "MonthasDevMind"
    assert init["result"]["protocolVersion"] == "2025-06-18"
    assert tools["id"] == 2
    return tools["result"]["tools"], answers


def check_repository(root, state, query):
    tools, answers = client(root, state, call(query=query, top_k=1, mode="lexical"))
    assert [t["name"] for t in tools] == [
        "search",
        "index_status",
        "repository_status",
        "symbols",
        "impact",
        "list_recommendations",
    ]
    assert all(t["annotations"]["readOnlyHint"] and t["outputSchema"] for t in tools)
    assert answers[0]["result"]["structuredContent"]["diagnostics"] == ["index_missing"]
    index_repository(root, state)
    _, answers = client(root, state, call(query=query, top_k=1, mode="lexical"))
    response = answers[0]["result"]
    data = response["structuredContent"]
    assert data == json.loads(response["content"][0]["text"])
    assert data["correlation_id"] == "3" and not response["isError"], data[
        "diagnostics"
    ]
    assert data["content"] == {"mode": "lexical", "count": 1}
    return data["evidence"][0]["path"]


def test_stdio_index_lifecycle(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    state = tmp_path / "state"
    source = root / "score.py"
    source.write_text("def fusion_score(): return 1\n")
    assert check_repository(root, state, "fusion_score") == "score.py"
    _, answers = client(root, state, call("index_status"))
    assert answers[0]["result"]["structuredContent"]["content"]["files"] == 1
    for mode in ["semantic", "hybrid"]:
        _, answers = client(root, state, call(query="fusion_score", mode=mode))
        assert answers[0]["result"]["structuredContent"]["diagnostics"] == [
            "index_not_semantic"
        ]
    source.write_text("def changed(): return 2\n")
    _, answers = client(root, state, call(query="fusion_score"))
    assert answers[0]["result"]["structuredContent"]["diagnostics"] == ["index_stale"]


def test_protocol_rejections_and_recovery(tmp_path):
    requests = (
        "bad\n"
        + "x" * (mcp.LIMIT + 1)
        + "\n"
        + call("index")
        + call(query="a", path="../")
        + call(query="a", top_k=True)
        + call("index_status")
        + rpc("ping", 4)
    )
    tools, answers = client(
        tmp_path,
        tmp_path.parent / (tmp_path.name + "-state"),
        requests,
        "--tools",
        "search",
    )
    assert len(tools) == 1
    assert [a["error"]["code"] for a in answers[:-1]] == [
        -32700,
        -32001,
        -32602,
        -32602,
        -32602,
        -32602,
    ]
    assert answers[-1]["result"] == {}


def test_cancel_timeout_and_capacity(tmp_path, monkeypatch):
    replies = []
    monkeypatch.setattr(mcp, "send", lambda rid, res: replies.append((rid, res)))

    class Process:
        returncode = None

        async def communicate(self, data):
            await asyncio.Event().wait()

        def kill(self):
            self.returncode = -9

        async def wait(self):
            return self.returncode

    created = []

    async def spawn(*args, **kwargs):
        created.append(Process())
        return created[-1]

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)

    async def scenario():
        server = mcp.MCPServer(tmp_path, tmp_path)
        server.phase = "ready"
        for i in range(3):
            server.receive(json.loads(rpc("tools/call", i, name="index_status")))
        await asyncio.sleep(0)
        for i in range(2):
            server.receive(json.loads(rpc("notifications/cancelled", requestId=i)))
        await asyncio.gather(*server.pending.values(), return_exceptions=True)
        assert replies == [(2, mcp.failure(-32003, "busy"))]
        server.timeout = 0
        await server.call(5, "index_status", {})
        assert replies[-1][1]["result"]["structuredContent"]["diagnostics"] == [
            "timeout"
        ]
        assert all(p.returncode == -9 for p in created)

    asyncio.run(scenario())


def check_recommendations(root, state):
    tools, answers = client(root, state, call("list_recommendations", top_k=1))
    assert any(
        t["name"] == "list_recommendations" and t["annotations"]["readOnlyHint"]
        for t in tools
    )
    result = answers[0]["result"]
    assert not result["isError"], result
    body = result["structuredContent"]
    assert body == json.loads(result["content"][0]["text"])
    data = body["content"]
    assert len(data["ranked"]) == 1 and data["ranked_truncated"] == (data["total"] > 1)
    first = data["ranked"][0]
    assert first["rank"] == 1 and isinstance(first["score"], (float, int))
    assert first["recommendation"]["id"] == first["id"]
    assert (
        first["recommendation"]["evidence"]
        and body["evidence"][0]["recommendation_id"] == first["id"]
    )
    return data["total"], first["score"], first["recommendation"]["evidence"][0]["file"]


def missing_recommendations(root, state):
    _, answers = client(root, state, call("list_recommendations"))
    result = answers[0]["result"]
    assert result["isError"] and result["structuredContent"]["diagnostics"] == [
        "index_missing"
    ]


def test_recommendations(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    state = tmp_path / "state"
    src = root / "example.py"
    src.write_text(
        "def score(x):\n" + "".join(f"    if x=={i}: return {i}\n" for i in range(18))
    )
    missing_recommendations(root, state)
    from monthasdevmind.knowledge.local_index import graph_database, knowledge_database

    assert not knowledge_database(state, root).exists()
    assert not graph_database(state, root).exists()
    index_repository(root, state)
    assert check_recommendations(root, state)[2] == "example.py"
    for args in ({"top_k": True}, {"top_k": 0}, {"top_k": 51}, {"root": "."}):
        assert (
            client(root, state, call("list_recommendations", **args))[1][0]["error"][
                "code"
            ]
            == -32602
        )
    src.write_text("def score(x): return x\n")
    result = client(root, state, call("list_recommendations"))[1][0]["result"]
    assert result["isError"] and result["structuredContent"]["diagnostics"] == [
        "graph_stale"
    ]


def test_mcp_code(tmp_path):
    import sqlite3
    from contextlib import closing

    import pytest

    from monthasdevmind.intelligence.graph import GraphStore
    from monthasdevmind.knowledge.local_index import graph_database

    root = tmp_path / "repo"
    root.mkdir()
    state = tmp_path / "state"

    def invoke(name, **args):
        return client(root, state, call(name, **args))[1][0]["result"][
            "structuredContent"
        ]

    src = root / "a.py"
    src.write_text("def compute(): return 1\n")
    (root / "b.py").write_text(src.read_text())
    assert any(
        x["qualified_name"].split(".")[-1] == "compute"
        for x in invoke("symbols", file="a.py")["content"]["symbols"]
    )
    assert invoke("symbols", file="../a.py")["diagnostics"] == ["path_outside_root"]
    assert invoke("impact", target="compute")["diagnostics"] == ["index_missing"]
    index_repository(root, state)
    with (
        closing(
            GraphStore(graph_database(state, root), read_only=True)._connect()
        ) as conn,
        pytest.raises(sqlite3.OperationalError, match="readonly"),
    ):
        conn.execute("CREATE TABLE forbidden (id INTEGER)")
    assert invoke("impact", target="unknown")["diagnostics"] == ["target_not_found"]
    amb = invoke("impact", target="compute")
    assert (
        amb["diagnostics"] == ["target_ambiguous"]
        and len(amb["content"]["candidates"]) == 2
    )
    src.write_text("def updated(): pass\n")
    assert invoke("impact", target="compute")["diagnostics"] == ["graph_stale"]
    for params in ({"max_depth": True}, {"max_nodes": 10001}, {"root": "."}):
        assert not mcp.valid("impact", {"target": "compute", **params})


if __name__ == "__main__":
    with TemporaryDirectory() as d:
        missing_recommendations(Path.cwd(), Path(d) / "state")
        print("recommendations: index_missing")
        print(
            "index_missing → lexical:",
            check_repository(Path.cwd(), Path(d) / "state", "search_repository"),
        )
        print("recommendations:", check_recommendations(Path.cwd(), Path(d) / "state"))

        tools, answers = client(
            Path.cwd(),
            Path(d) / "state",
            call("impact", target="normalize_relative_path"),
        )
        print([t["name"] for t in tools])
        hits = [
            x["label"]
            for x in answers[0]["result"]["structuredContent"]["content"][
                "confirmed_impacts"
            ]
            if "_canonical_relative" in x["label"]
        ]
        assert hits
        print("confirmed:", hits)


def test_stdio_cancel_then_eof(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    _, answers = client(
        root,
        tmp_path / "state",
        call("repository_status")
        + rpc("notifications/cancelled", requestId=3)
        + rpc("ping", 4),
    )
    assert answers == [{"jsonrpc": "2.0", "id": 4, "result": {}}]
