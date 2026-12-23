"""F041 — server locale della dashboard: soli GET, solo loopback, sola libreria standard.

Espone l'istantanea come JSON e i file statici dell'interfaccia. Scelte di sicurezza:

- ascolta solo su un indirizzo di loopback; un altro indirizzo è rifiutato alla costruzione;
- accetta solo ``GET``: ogni altro metodo riceve 405, nessuna azione modifica qualcosa;
- controlla l'intestazione ``Host`` (un sito esterno non può farsi passare per locale);
- il JSON esce come ``application/json`` con ``nosniff`` e con ``<``, ``>``, ``&`` scritti
  come sequenze ``\\u…``: un testo letto dalla repository non può diventare markup;
- i file statici escono solo dalla cartella dell'interfaccia, con tipi fissi e una CSP che
  vieta ogni risorsa esterna e ogni script in linea.
"""

from __future__ import annotations

import errno
import json
import os
import socket
import sqlite3
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from monthasdevmind.dashboard.service import DashboardRequestError, DashboardService

__all__ = [
    "LOOPBACK_HOSTS",
    "STATIC_DIR",
    "DashboardServerError",
    "LocalDashboardServer",
]

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
STATIC_DIR = Path(__file__).parent / "static"
_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}
_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'"
)
_MAX_STATIC_BYTES = 5_000_000
_FILTERS = {
    "/api/snapshot": (),
    "/api/recommendations": ("cursor", "limit", "status", "category"),
    "/api/errors": ("cursor", "limit"),
    "/api/proposal": ("id",),
    "/api/recommendation": ("id",),
}


class DashboardServerError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


def _encode(document: Any) -> bytes:
    text = json.dumps(document, ensure_ascii=False, sort_keys=False)
    text = text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return text.encode("utf-8")


class _Handler(BaseHTTPRequestHandler):
    server_version = "monthasdevmind-dashboard"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    # ── risposta ──

    def _send(
        self, status: int, body: bytes, content_type: str, **headers: str
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, document: Any, **headers: str) -> None:
        self._send(
            status, _encode(document), "application/json; charset=utf-8", **headers
        )

    def _error(self, status: int, code: str, **headers: str) -> None:
        self._json(status, {"error": code}, **headers)

    def log_message(self, format: str, *args: Any) -> None:
        """Nessuna riga di accesso su stderr: percorsi e query non finiscono nei log."""

    # ── metodi ──

    def _refuse(self) -> None:
        length = self.headers.get("Content-Length", "")
        if length.isdigit() and 0 < int(length) <= 65536:
            self.rfile.read(int(length))  # corpo scartato, connessione ancora valida
        else:
            self.close_connection = True
        self._error(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", Allow="GET")

    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_HEAD = _refuse
    do_TRACE = do_CONNECT = _refuse

    def do_GET(self) -> None:
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in self.server.allowed_hosts:  # type: ignore[attr-defined]
            self._error(HTTPStatus.FORBIDDEN, "host_not_allowed")
            return
        parts = urlsplit(self.path)
        if parts.path.startswith("/api/"):
            self._api(parts.path, parts.query)
        else:
            self._static(parts.path)

    # ── API ──

    def _api(self, path: str, query: str) -> None:
        allowed = _FILTERS.get(path)
        if allowed is None:
            self._error(HTTPStatus.NOT_FOUND, "not_found")
            return
        try:
            raw = parse_qs(query, keep_blank_values=True, strict_parsing=bool(query))
        except ValueError:
            self._error(HTTPStatus.BAD_REQUEST, "invalid_query")
            return
        if any(k not in allowed or len(v) != 1 for k, v in raw.items()):
            self._error(HTTPStatus.BAD_REQUEST, "invalid_query")
            return
        params = {k: v[0] for k, v in raw.items()}
        service: DashboardService = self.server.service  # type: ignore[attr-defined]
        try:
            if path == "/api/snapshot":
                document = service.snapshot().to_json()
            elif path == "/api/recommendations":
                document = service.recommendations(**params).to_json()
            elif path in ("/api/proposal", "/api/recommendation"):
                read = (
                    service.proposal
                    if path == "/api/proposal"
                    else service.recommendation
                )
                document = read(**params)
                if document is None:
                    self._error(HTTPStatus.NOT_FOUND, "not_found")
                    return
            else:
                document = service.errors(**params).to_json()
        except DashboardRequestError as error:
            self._error(HTTPStatus.BAD_REQUEST, error.code)
            return
        except (OSError, sqlite3.Error, LookupError, ValueError, RuntimeError):
            # solo le letture di una voce sola arrivano qui: le sezioni si proteggono da sole
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "read_failed")
            return
        self._json(HTTPStatus.OK, document)

    # ── file statici ──

    def _static(self, path: str) -> None:
        static: Path = self.server.static_dir  # type: ignore[attr-defined]
        relative = "index.html" if path in ("", "/") else path.lstrip("/")
        if "\\" in relative or "\x00" in relative or "%" in relative:
            self._error(HTTPStatus.NOT_FOUND, "not_found")
            return
        target = static / relative
        try:
            resolved = target.resolve(strict=True)
            inside = resolved.is_relative_to(static.resolve(strict=True))
        except OSError:
            code = (
                "interface_not_installed" if relative == "index.html" else "not_found"
            )
            self._error(HTTPStatus.NOT_FOUND, code)
            return
        content_type = _TYPES.get(resolved.suffix.lower())
        if not inside or not resolved.is_file() or content_type is None:
            self._error(HTTPStatus.NOT_FOUND, "not_found")
            return
        try:
            if resolved.stat().st_size > _MAX_STATIC_BYTES:
                self._error(HTTPStatus.NOT_FOUND, "not_found")
                return
            body = resolved.read_bytes()
        except OSError:
            self._error(HTTPStatus.NOT_FOUND, "not_found")
            return
        self._send(HTTPStatus.OK, body, content_type)


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # Su Windows SO_REUSEADDR lascia aprire la stessa porta a due processi: lì si chiede
    # l'uso esclusivo, così una porta occupata resta un errore chiaro.
    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class LocalDashboardServer:
    """Avvia e ferma il server. ``port=0`` chiede una porta libera al sistema."""

    def __init__(
        self,
        service: DashboardService,
        *,
        host: str = "127.0.0.1",
        port: int = 8741,
        static_dir: Path = STATIC_DIR,
    ) -> None:
        if host not in LOOPBACK_HOSTS:
            raise DashboardServerError("non_local_bind_refused", host)
        if not 0 <= port <= 65535:
            raise DashboardServerError("invalid_port", str(port))
        self._service = service
        self._host = "127.0.0.1" if host == "localhost" else host
        self._port = port
        self._static = Path(static_dir)
        self._server: _Server | None = None
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        return self._server.server_address[1] if self._server else self._port

    @property
    def url(self) -> str:
        host = f"[{self._host}]" if ":" in self._host else self._host
        return f"http://{host}:{self.port}/"

    def bind(self) -> str:
        """Occupa la porta senza ancora servire. Porta occupata → ``port_in_use``."""
        if self._server is not None:
            return self.url
        try:
            if ":" in self._host:

                class _Server6(_Server):
                    address_family = socket.AF_INET6

                server: _Server = _Server6((self._host, self._port), _Handler)
            else:
                server = _Server((self._host, self._port), _Handler)
        except OSError as error:
            in_use = (errno.EADDRINUSE, errno.EACCES if os.name == "nt" else None)
            if error.errno in in_use:
                raise DashboardServerError("port_in_use", str(self._port)) from error
            raise DashboardServerError("bind_failed", type(error).__name__) from error
        port = server.server_address[1]
        server.service = self._service  # type: ignore[attr-defined]
        server.static_dir = self._static  # type: ignore[attr-defined]
        server.allowed_hosts = frozenset(  # type: ignore[attr-defined]
            {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
        )
        self._server = server
        return self.url

    def start(self) -> str:
        """Avvia in un thread e restituisce l'indirizzo."""
        if self._thread is not None:
            raise DashboardServerError("already_started")
        self.bind()
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        self._thread.start()
        return self.url

    def serve_forever(self) -> None:
        """Serve nel thread corrente finché non arriva un'interruzione; poi libera la porta."""
        self.bind()
        try:
            self._server.serve_forever()
        finally:
            self.stop()

    def stop(self) -> None:
        """Ferma il server e libera la porta. Idempotente."""
        server, self._server = self._server, None
        thread, self._thread = self._thread, None
        if server is None:
            return
        if thread is not None:
            server.shutdown()
            thread.join(timeout=5)
        server.server_close()
