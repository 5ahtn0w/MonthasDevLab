"""F041 — server locale: solo loopback, soli GET, niente HTML dai dati, avvio e arresto."""

import http.client
import json
import socket
from datetime import UTC, datetime

import pytest

from monthasdevmind.dashboard.server import DashboardServerError, LocalDashboardServer
from monthasdevmind.dashboard.service import DashboardService, DashboardSources
from monthasdevmind.tests.test_dashboard_service import XSS, rec

NOW = datetime(2026, 12, 22, 19, 30, tzinfo=UTC)


class _View:
    def __init__(self, n, title):
        self.stream_id, self.status = f"rh-{n}", "open"
        self.recommendation = rec(n, title=title)
        self.updated_at, self.regression = NOW, False


def make_service(tmp_path, calls=None, views=None):
    def listed():
        if calls is not None:
            calls.append("views")
        return [_View(1, XSS), _View(2, "seconda"), _View(3, "terza")]

    return DashboardService(
        tmp_path,
        DashboardSources(
            status=lambda: {"indexed": False},
            views=views or listed,
            trend=lambda: {
                "total": 0,
                "by_status": {},
                "by_category_status": [],
                "created_per_day": {},
                "regressions": 0,
            },
            quality=lambda: (_ for _ in ()).throw(OSError("x")),
            errors=lambda: [
                {"at": "t", "level": "ERROR", "message": "</script><img src=x>"}
            ],
        ),
        clock=lambda: NOW,
    )


@pytest.fixture
def server(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text(
        "<!doctype html><title>d</title>", encoding="utf-8"
    )
    (static / "app.js").write_text("console.log(1)", encoding="utf-8")
    (static / "note.txt").write_text("tipo non servito", encoding="utf-8")
    (tmp_path / "segreto.html").write_text("fuori", encoding="utf-8")
    srv = LocalDashboardServer(make_service(tmp_path), port=0, static_dir=static)
    srv.start()
    yield srv
    srv.stop()


def call(srv, method, path, headers=None, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        conn.close()


def test_default_bind_is_loopback_and_other_addresses_are_refused(tmp_path, server):
    assert server.url == f"http://127.0.0.1:{server.port}/"
    assert server._server.server_address[0] == "127.0.0.1"
    for host in ("0.0.0.0", "", "192.168.1.10", "example.org"):
        with pytest.raises(DashboardServerError, match="non_local_bind_refused"):
            LocalDashboardServer(make_service(tmp_path), host=host)
    with pytest.raises(DashboardServerError, match="invalid_port"):
        LocalDashboardServer(make_service(tmp_path), port=70000)


def test_snapshot_endpoint_returns_the_contract_as_json(server):
    status, headers, body = call(server, "GET", "/api/snapshot")
    assert status == 200
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Cache-Control"] == "no-store"
    assert "default-src 'none'" in headers["Content-Security-Policy"]
    assert "unsafe-inline" not in headers["Content-Security-Policy"]
    doc = json.loads(body)
    assert doc["schema"] == "dashboard-snapshot/0"
    assert doc["sections"]["quality"]["state"] == "error"
    assert doc["sections"]["recommendations"]["page"]["total"] == 3


def test_repository_content_is_never_served_as_markup(server):
    for path in ("/api/snapshot", "/api/recommendations", "/api/errors"):
        status, headers, body = call(server, "GET", path)
        assert status == 200 and headers["Content-Type"].startswith("application/json")
        assert b"<" not in body and b">" not in body  # nessun tag possibile nel corpo
    _, _, body = call(server, "GET", "/api/recommendations")
    assert XSS in [
        r["title"] for r in json.loads(body)["data"]
    ]  # il testo arriva intatto
    _, _, body = call(server, "GET", "/api/errors")
    assert json.loads(body)["data"][0]["message"] == "</script><img src=x>"


@pytest.mark.parametrize(
    "method", ["POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]
)
@pytest.mark.parametrize(
    "path", ["/api/snapshot", "/api/recommendations", "/", "/app.js"]
)
def test_non_get_methods_are_refused_and_never_reach_the_service(
    tmp_path, method, path
):
    calls = []
    srv = LocalDashboardServer(
        make_service(tmp_path, calls), port=0, static_dir=tmp_path
    )
    srv.start()
    try:
        body = b'{"x": 1}' if method in ("POST", "PUT", "PATCH") else None
        status, headers, payload = call(srv, method, path, body=body)
    finally:
        srv.stop()
    assert status == 405 and headers["Allow"] == "GET" and calls == []
    if method != "HEAD":
        assert json.loads(payload) == {"error": "method_not_allowed"}


def test_pagination_and_filters_over_http(server):
    status, _, body = call(server, "GET", "/api/recommendations?limit=2")
    page = json.loads(body)
    assert (
        status == 200 and len(page["data"]) == 2 and page["page"]["next_cursor"] == "2"
    )
    _, _, body = call(server, "GET", "/api/recommendations?limit=2&cursor=2")
    last = json.loads(body)
    assert len(last["data"]) == 1 and last["page"]["next_cursor"] is None
    for query, code in (
        ("limit=500", "invalid_limit"),
        ("cursor=x", "invalid_cursor"),
        ("status=boh", "invalid_filter"),
        ("altro=1", "invalid_query"),
        ("limit=1&limit=2", "invalid_query"),
    ):
        status, _, body = call(server, "GET", f"/api/recommendations?{query}")
        assert (status, json.loads(body)) == (400, {"error": code})
    assert call(server, "GET", "/api/snapshot?limit=1")[0] == 400
    assert call(server, "GET", "/api/sconosciuto")[0] == 404


def test_recommendation_endpoint_serves_one_entry_as_json_text_only(server):
    status, headers, body = call(server, "GET", "/api/recommendation?id=rh-1")
    assert status == 200 and headers["Content-Type"].startswith("application/json")
    assert b"<" not in body and b">" not in body
    document = json.loads(body)
    assert document["schema"] == "dashboard-recommendation/0"
    assert document["stream_id"] == "rh-1" and document["title"] == XSS
    assert document["recommendation"]["proposed_solution"] == "p"
    for query, expected in (
        ("id=rh-9", (404, {"error": "not_found"})),
        ("id=..%2Fx", (400, {"error": "invalid_id"})),
        ("", (400, {"error": "invalid_id"})),
        ("id=rh-1&id=rh-2", (400, {"error": "invalid_query"})),
        ("id=rh-1&limit=1", (400, {"error": "invalid_query"})),
    ):
        path = "/api/recommendation" + (f"?{query}" if query else "")
        status, _, body = call(server, "GET", path)
        assert (status, json.loads(body)) == expected
    assert call(server, "POST", "/api/recommendation?id=rh-1")[0] == 405


def test_recommendation_endpoint_read_failure_is_a_500_not_a_404(tmp_path):
    def broken():
        raise OSError("disco")

    srv = LocalDashboardServer(
        make_service(tmp_path, views=broken), port=0, static_dir=tmp_path
    )
    srv.start()
    try:
        status, _, body = call(srv, "GET", "/api/recommendation?id=rh-1")
    finally:
        srv.stop()
    assert (status, json.loads(body)) == (500, {"error": "read_failed"})


def test_host_header_must_be_local(server):
    status, _, body = call(server, "GET", "/api/snapshot", {"Host": "evil.example"})
    assert (status, json.loads(body)) == (403, {"error": "host_not_allowed"})
    ok = {"Host": f"localhost:{server.port}"}
    assert call(server, "GET", "/api/snapshot", ok)[0] == 200


def test_static_files_only_from_the_interface_folder(server):
    status, headers, body = call(server, "GET", "/")
    assert status == 200 and headers["Content-Type"] == "text/html; charset=utf-8"
    assert body.startswith(b"<!doctype html>")
    status, headers, _ = call(server, "GET", "/app.js")
    assert status == 200 and headers["Content-Type"] == "text/javascript; charset=utf-8"
    for path in (
        "/../segreto.html",
        "/..%2fsegreto.html",
        "/%2e%2e/segreto.html",
        "/note.txt",
        "/manca.js",
        "/static/../../segreto.html",
    ):
        assert call(server, "GET", path)[0] == 404, path


def test_api_works_without_the_interface_installed(tmp_path):
    srv = LocalDashboardServer(
        make_service(tmp_path), port=0, static_dir=tmp_path / "assente"
    )
    srv.start()
    try:
        status, _, body = call(srv, "GET", "/")
        assert (status, json.loads(body)) == (404, {"error": "interface_not_installed"})
        assert call(srv, "GET", "/api/snapshot")[0] == 200
    finally:
        srv.stop()


def test_start_stop_frees_the_port_and_is_idempotent(tmp_path):
    srv = LocalDashboardServer(make_service(tmp_path), port=0, static_dir=tmp_path)
    srv.start()
    port = srv.port
    with pytest.raises(DashboardServerError, match="already_started"):
        srv.start()
    assert call(srv, "GET", "/api/snapshot")[0] == 200
    srv.stop()
    srv.stop()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
    again = LocalDashboardServer(make_service(tmp_path), port=port, static_dir=tmp_path)
    again.start()  # la porta è di nuovo libera
    again.stop()


def test_port_in_use_is_a_clear_error(tmp_path):
    first = LocalDashboardServer(make_service(tmp_path), port=0, static_dir=tmp_path)
    first.start()
    try:
        second = LocalDashboardServer(
            make_service(tmp_path), port=first.port, static_dir=tmp_path
        )
        with pytest.raises(DashboardServerError) as caught:
            second.bind()
        assert caught.value.code == "port_in_use"
    finally:
        first.stop()


def test_proposal_endpoint_serves_the_diff_as_json_text_only(tmp_path):
    pending = "cp-1111111111111111"
    diff = f"diff --git a/x.py b/x.py\n+{XSS}\n"
    base = make_service(tmp_path)._sources
    service = DashboardService(
        tmp_path,
        DashboardSources(
            status=base.status,
            views=base.views,
            trend=base.trend,
            quality=base.quality,
            errors=base.errors,
            approvals=lambda: [
                {
                    "id": "ar-1",
                    "proposal_id": pending,
                    "action": "apply_working_tree",
                    "target": "feature/x",
                    "requested_at": NOW.isoformat(),
                    "expires_at": NOW.isoformat(),
                    "summary": {},
                }
            ],
            proposal=lambda proposal_id: (
                {"intent": "i", "diff": diff}
                if proposal_id == pending
                else (_ for _ in ()).throw(OSError("x"))
            ),
        ),
        clock=lambda: NOW,
    )
    srv = LocalDashboardServer(service, port=0, static_dir=tmp_path)
    srv.start()
    try:
        status, headers, body = call(srv, "GET", f"/api/proposal?id={pending}")
        assert status == 200 and headers["Content-Type"].startswith("application/json")
        assert b"<" not in body and json.loads(body)["diff"] == diff
        assert call(srv, "GET", "/api/proposal?id=cp-9999999999999999")[0] == 404
        for query in ("", "?id=x", f"?id={pending}&altro=1", "?id=../../etc"):
            status, _, body = call(srv, "GET", f"/api/proposal{query}")
            assert status == 400, query
        assert call(srv, "POST", f"/api/proposal?id={pending}", body=b"{}")[0] == 405
    finally:
        srv.stop()


def test_proposal_endpoint_without_autonomy_is_not_found(server):
    status, _, body = call(server, "GET", "/api/proposal?id=cp-1111111111111111")
    assert (status, json.loads(body)) == (404, {"error": "not_found"})
