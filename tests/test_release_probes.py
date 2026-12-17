import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest


@pytest.fixture
def probe(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from validate_release import validate

    return validate


def test_origin_restrictions(probe):
    for origin in ("http://host", "https://user:pass@host", "https://host/url", "file:///tmp/test"):
        with pytest.raises(ValueError):
            probe(origin)


def test_read_only_probes(probe):
    deps = dict(database=True, object_storage=True, workflow=True)
    routes = {
        "/api/v1/health/live": (200, {"status": "ok"}),
        "/api/v1/health/ready": (200, {"status": "ready", "dependencies": deps}),
        "/api/v1/datasets": (401, {"code": "UNAUTHENTICATED"}),
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            code, body = routes[self.path]
            self.send_response(code)
            self.send_header("Cache-Control", "no-store")
            if code == 302:
                self.send_header("Location", "/api/v1/health/live")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            origin = f"http://127.0.0.1:{server.server_port}"
            assert probe(origin)["ready"]
            routes["/api/v1/datasets"] = (200, {})
            with pytest.raises(ValueError, match="401"):
                probe(origin)
            deps["database"] = False
            with pytest.raises(ValueError, match="dependency"):
                probe(origin)
            routes["/api/v1/health/live"] = (302, {})
            with pytest.raises(ValueError, match="302"):
                probe(origin)
        finally:
            server.shutdown()
            thread.join()
