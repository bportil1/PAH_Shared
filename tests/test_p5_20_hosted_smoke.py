"""Bounded, loopback-only HTTP acceptance harness tests (no real PAH)."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from p5_20_hosted_smoke import inspect_manifest, validate_url, main, MANUAL_GATES
import pytest


def manifest(url, **extra):
    return {"schema": "pah.p5-20-hosted-smoke@1", "checks": [{"id": "pah", "url": url, **extra}]}


@pytest.mark.parametrize("url", [
    "http://example.com:8000/", "http://localhost:8000/", "https://127.0.0.1:8000/",
    "http://127.0.0.2:8000/", "http://127.0.0.1/", "http://user@127.0.0.1:8080/",
    "http://127.0.0.1:8080/../secret", "http://127.0.0.1:8080/#fragment",
    "http://[::ffff:127.0.0.1]:8080/",
])
def test_disallows_non_loopback_and_unsafe_urls(url):
    with pytest.raises(ValueError): validate_url(url)


def test_manifest_validation_never_claims_browser_success():
    r = inspect_manifest(manifest("http://127.0.0.1:12345/"))
    assert r["status"] == "CONFIG_VALIDATED_NOT_PROBED"
    assert len(r["browser_gates"]) == len(MANUAL_GATES)
    assert all(x == "UNVERIFIED" for x in r["browser_gates"].values())
    assert r["legacy_retirement_authorized"] is False


def test_bad_and_duplicate_ids_fail():
    m = manifest("http://127.0.0.1:12345/")
    m["checks"].append(dict(m["checks"][0]))
    assert inspect_manifest(m)["status"] == "FAIL"
    assert inspect_manifest({"schema": m["schema"], "checks": []})["status"] == "FAIL"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        paths = {"/ok": (200, "text/html", b"good"),
                 "/redirect": (302, "text/html", b""),
                 "/many": (200, "text/html", b"a" * (262144 + 1)),
                 "/badtype": (200, "text/plain", b"ok")}
        status, mime, data = paths.get(self.path, (404, "text/plain", b"not found"))
        self.send_response(status)
        self.send_header("Content-Type", mime)
        if status == 302: self.send_header("Location", "http://example.com/")
        self.end_headers()
        try: self.wfile.write(data)
        except BrokenPipeError: pass

    def log_message(self, *args): pass


@pytest.fixture
def local_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try: yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=3)


def test_http_pass_is_not_browser_pass(local_server):
    report = inspect_manifest(manifest(local_server + "/ok", content_type="text/html"), probe=True)
    assert report["status"] == "HTTP_PASS_BROWSER_UNVERIFIED"
    assert report["hosted_browser_acceptance"] == "UNVERIFIED"


@pytest.mark.parametrize("path", ["/redirect", "/many", "/badtype", "/missing"])
def test_http_fail_closed(local_server, path):
    assert inspect_manifest(manifest(local_server + path, content_type="text/html"), probe=True)["status"] == "FAIL"


def test_unavailable_server_is_unverified():
    r = inspect_manifest(manifest("http://127.0.0.1:1/"), probe=True)
    assert r["status"] == "INCOMPLETE_OR_UNVERIFIED"


def test_cli_manifest_only(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest("http://127.0.0.1:7777/")))
    assert main(["--manifest", str(path)]) == 0
    assert main(["--manifest", str(path), "--probe"]) == 1
