"""Server MCP stdio. Un messaggio JSON-RPC per riga."""

import asyncio
import json
import sys
import time
from collections import deque
from pathlib import Path
from typing import Any

from .tools import NAMES, Json, describe, valid

LIMIT = 1024 * 1024
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


def add_parser(subparsers: Any) -> None:
    """Registra il comando senza aprire file o connessioni."""
    p = subparsers.add_parser("mcp", help="server MCP locale su stdio")
    p.add_argument("--repository", required=True)
    p.add_argument("--state-dir")
    p.add_argument("--tools", nargs="+", choices=NAMES)
    p.add_argument(
        "--timeout", type=int, choices=range(1, 301), metavar="SECONDS", default=30
    )


def failure(code: int, message: str) -> Json:
    return {"error": {"code": code, "message": message}}


def result(body: Json) -> Json:
    return {"result": body}


def tool_result(rid: str | int, data: Json) -> Json:
    error = data.get("error")
    body = {
        "schema_version": 1,
        "correlation_id": str(rid),
        "content": data.get("content", {}),
        "evidence": data.get("evidence", []),
        "diagnostics": [error] if error else data.get("diagnostics", []),
    }
    return result(
        {
            "isError": bool(error),
            "structuredContent": body,
            "content": [{"type": "text", "text": json.dumps(body, ensure_ascii=False)}],
        }
    )


def send(rid: str | int | None, response: Json) -> None:
    def encode(value: Json) -> bytes:
        return (
            json.dumps(
                {"jsonrpc": "2.0", "id": rid, **value},
                ensure_ascii=False,
                allow_nan=False,
            ).encode()
            + b"\n"
        )

    raw = encode(response)
    if len(raw) > LIMIT:
        raw = encode(failure(-32001, "payload_too_large"))
    sys.stdout.buffer.write(raw)
    sys.stdout.buffer.flush()


class MCPServer:
    """Una sessione con una sola radice, massimo due ricerche simultanee."""

    def __init__(
        self, root: Path, state: Path, tools: list[str] | None = None, timeout: int = 30
    ) -> None:
        self.root = root
        self.state = state
        self.names = [n for n in NAMES if tools is None or n in tools]
        self.timeout = timeout
        self.phase = "new"
        self.pending: dict[str | int, asyncio.Task[None]] = {}
        self.calls: deque[float] = deque()

    def run(self) -> int:
        """Servizio fino a EOF, completando prima le richieste accettate."""
        asyncio.run(self.serve())
        return 0

    async def serve(self) -> None:
        stream = sys.stdin.buffer
        while line := await asyncio.to_thread(stream.readline, LIMIT + 1):
            if len(line) > LIMIT:
                while line and not line.endswith(b"\n"):
                    line = await asyncio.to_thread(stream.readline, LIMIT + 1)
                send(None, failure(-32001, "payload_too_large"))
                continue
            try:
                msg = json.loads(line.decode())
                json.dumps(msg, allow_nan=False, ensure_ascii=False).encode()
            except (ValueError, RecursionError):
                send(None, failure(-32700, "Parse error"))
                continue
            self.receive(msg)
        if self.pending:
            await asyncio.wait(list(self.pending.values()))

    def receive(self, msg: Any) -> None:
        """Gestisce handshake, notifiche e limiti prima di avviare il processo."""
        if (
            not isinstance(msg, dict)
            or msg.get("jsonrpc") != "2.0"
            or not isinstance(msg.get("method"), str)
        ):
            return send(None, failure(-32600, "Invalid Request"))
        method = msg["method"]
        params = msg.get("params", {})
        if "id" not in msg:
            if method == "notifications/initialized" and self.phase == "init":
                self.phase = "ready"
            if method == "notifications/cancelled" and isinstance(params, dict):
                target = params.get("requestId")
                if type(target) in (int, str) and target in self.pending:
                    self.pending[target].cancel()
            return
        rid = msg["id"]
        if type(rid) not in (int, str) or rid in self.pending or len(str(rid)) > 256:
            return send(None, failure(-32600, "Invalid id"))
        if not isinstance(params, dict):
            return send(rid, failure(-32602, "Invalid params"))
        if method == "ping":
            return send(rid, result({}))
        if method == "initialize" and self.phase == "new":
            version = params.get("protocolVersion")
            if not isinstance(version, str):
                return send(rid, failure(-32602, "Invalid version"))
            self.phase = "init"
            return send(
                rid,
                result(
                    {
                        "protocolVersion": version
                        if version in VERSIONS
                        else VERSIONS[0],
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": "MonthasDevMind", "version": "0.1.0"},
                    }
                ),
            )
        if self.phase != "ready":
            return send(rid, failure(-32002, "Not initialized"))
        if method == "tools/list":
            return send(rid, result({"tools": [describe(n) for n in self.names]}))
        if method != "tools/call":
            return send(rid, failure(-32601, "Method not found"))
        name = params.get("name")
        args = params.get("arguments", {})
        if (
            name not in self.names
            or not isinstance(args, dict)
            or not valid(name, args)
        ):
            return send(rid, failure(-32602, "Invalid tool or arguments"))
        now = time.monotonic()
        while self.calls and now - self.calls[0] >= 60:
            self.calls.popleft()
        if len(self.pending) >= 2 or len(self.calls) >= 60:
            return send(rid, failure(-32003, "busy"))
        self.calls.append(now)
        job = asyncio.create_task(self.call(rid, name, args))
        self.pending[rid] = job
        job.add_done_callback(lambda _: self.pending.pop(rid, None))

    async def call(self, rid: str | int, name: str, args: Json) -> None:
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                __name__ + ".worker",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                request = json.dumps(
                    [str(self.root), str(self.state), name, args]
                ).encode()
                out, _ = await asyncio.wait_for(proc.communicate(request), self.timeout)
                data = (
                    json.loads(out)
                    if proc.returncode == 0
                    else {"error": "tool_failed"}
                )
            finally:
                if proc.returncode is None:
                    try:
                        proc.kill()
                    except ProcessLookupError:
                        pass
                    await proc.wait()
        except TimeoutError:
            data = {"error": "timeout"}
        except (OSError, ValueError):
            data = {"error": "tool_failed"}
        send(rid, tool_result(rid, data))
