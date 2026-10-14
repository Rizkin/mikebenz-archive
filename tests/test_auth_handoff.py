"""Sanitization + jar + in-context-fetch tests. Synthetic fixtures only;
no external network (fetch tests use a loopback http.server)."""

import http.server
import json
import os
import re
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from src.archive.auth_handoff import (
    AuthAdapter,
    ContextFetcher,
    sanitize_for_log,
    write_cookie_jar,
)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def synthetic_cookies():
    return json.loads((FIXTURES / "cookies_synthetic.json").read_text("utf-8"))


ALL_VALUES = [
    "FAKE_SESSION_0123456789abcdef0123456789abcdef",
    "FAKE_TOKEN_fedcba9876543210fedcba9876543210",
    "FAKE_CSRF_0000000000000000000000000000",
    "FAKE_PREFS_lang_en",
]


# ------------------------------------------------------------- jar format

def test_jar_netscape_format(tmp_path, synthetic_cookies):
    jar = write_cookie_jar(synthetic_cookies, tmp_path / "jar.txt")
    lines = jar.read_text("utf-8").splitlines()
    assert lines[0] == "# Netscape HTTP Cookie File"

    rows = [l for l in lines if l.strip() and not l.startswith("#")]
    http_only_rows = [l for l in lines if l.startswith("#HttpOnly_")]
    assert len(rows) + len(http_only_rows) == len(synthetic_cookies)

    for line in rows + http_only_rows:
        body = line[len("#HttpOnly_"):] if line.startswith("#HttpOnly_") else line
        fields = body.split("\t")
        assert len(fields) == 7, f"Netscape line needs 7 fields: {line!r}"
        domain, flag, path, secure, expires, name, value = fields
        assert flag in ("TRUE", "FALSE")
        assert secure in ("TRUE", "FALSE")
        assert expires.isdigit()
    # subdomain flag: ".example.com" -> TRUE, "example.com" -> FALSE
    assert any(f.startswith(".example.com\tTRUE") for f in rows + http_only_rows)
    assert any(f.startswith("example.com\tFALSE") for f in rows + http_only_rows)
    # httpOnly cookies carry the #HttpOnly_ prefix
    assert len(http_only_rows) == 2
    # session cookie (expires=-1) is written as 0
    ct0 = [l for l in rows + http_only_rows if "\tct0\t" in l][0]
    assert ct0.split("\t")[4] == "0"


@pytest.mark.skipif(os.name != "nt", reason="owner-only ACL test is Windows-specific")
def test_jar_owner_only_permissions(tmp_path, synthetic_cookies):
    jar = write_cookie_jar(synthetic_cookies, tmp_path / "jar.txt")
    out = subprocess.run(["icacls", str(jar)], capture_output=True, text=True).stdout
    ace_lines = [
        l.strip() for l in out.splitlines()
        if l.strip() and not l.strip().startswith(("Successfully", "processing"))
    ]
    # exactly one ACE line (path + "user:(F)") and it belongs to the current user
    assert len(ace_lines) == 1, f"expected 1 ACE, got: {ace_lines}"
    assert os.environ["USERNAME"].lower() in ace_lines[0].lower()
    assert ":(F)" in ace_lines[0]


# ----------------------------------------------------------- sanitize_for_log

def test_sanitize_for_log_never_contains_values(synthetic_cookies):
    view = sanitize_for_log(synthetic_cookies)
    blob = json.dumps(view)
    for value in ALL_VALUES:
        assert value not in blob
    names = {c["name"] for c in view}
    assert names == {"SESSION", "auth_token", "ct0", "prefs"}
    by_name = {c["name"]: c for c in view}
    assert by_name["ct0"]["expiry_class"] == "session"
    assert by_name["SESSION"]["expiry_class"] == "persistent"
    assert by_name["SESSION"]["domain"] == ".example.com"


def test_export_cookies_returns_only_sanitized(tmp_path, synthetic_cookies):
    class FakeContext:
        def cookies(self):
            return synthetic_cookies

    adapter = AuthAdapter(mechanism="a", context=FakeContext(),
                          jar_path=tmp_path / "jar.txt")
    view = adapter.export_cookies()
    blob = json.dumps(view)
    for value in ALL_VALUES:
        assert value not in blob
    assert (tmp_path / "jar.txt").exists()


# ------------------------------------------------- mechanism c: fetch to disk

PAYLOAD = bytes(range(256)) * 40  # 10240 bytes, binary-safe


class _RangeHandler(http.server.BaseHTTPRequestHandler):
    payload = PAYLOAD
    seen_ranges: list[str] = []

    def do_GET(self):
        data = type(self).payload
        rng = self.headers.get("Range")
        if rng:
            m = re.fullmatch(r"bytes=(\d+)-(\d*)", rng.strip())
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else len(data) - 1
            end = min(end, len(data) - 1)
            type(self).seen_ranges.append(f"{start}-{end}")
            if start >= len(data):
                self.send_response(416)
                self.end_headers()
                return
            chunk = data[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
            self.send_header("Content-Length", str(len(chunk)))
            self.end_headers()
            self.wfile.write(chunk)
        else:
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    def log_message(self, *args):
        pass


class _FakeResponse:
    def __init__(self, status, body, headers):
        self.status = status
        self._body = body
        self.headers = headers

    def body(self):
        return self._body


class _FakeRequestCtx:
    """APIRequestContext-compatible shim over urllib, loopback only."""

    def get(self, url, headers=None, timeout=None):
        req = urllib.request.Request(url, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=timeout or 10) as r:
                return _FakeResponse(r.status, r.read(), dict(r.headers))
        except urllib.error.HTTPError as e:
            return _FakeResponse(e.code, e.read(), dict(e.headers))


@pytest.fixture
def local_server():
    _RangeHandler.seen_ranges = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _RangeHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/video.mp4"
    server.shutdown()
    thread.join(timeout=5)


def test_fetch_writes_part_then_renames(local_server, tmp_path):
    dest = tmp_path / "clip.mp4"
    part = Path(str(dest) + ".part")
    fetcher = ContextFetcher(_FakeRequestCtx(), chunk_size=1024)

    result = fetcher.fetch(local_server, dest)

    assert result.status == "complete"
    assert result.bytes_written == len(PAYLOAD)
    assert dest.read_bytes() == PAYLOAD
    assert not part.exists(), ".part must be renamed away on completion"
    # chunked: with 1024-byte chunks over 10240 bytes we need many Range GETs
    assert len(_RangeHandler.seen_ranges) >= 10


def test_fetch_resumes_from_existing_part(local_server, tmp_path):
    dest = tmp_path / "clip.mp4"
    part = Path(str(dest) + ".part")
    prefix_len = 3000
    part.write_bytes(PAYLOAD[:prefix_len])

    fetcher = ContextFetcher(_FakeRequestCtx(), chunk_size=2048)
    result = fetcher.fetch(local_server, dest)

    assert result.resumed_from == prefix_len
    assert dest.read_bytes() == PAYLOAD
    first_range = _RangeHandler.seen_ranges[0]
    assert first_range.startswith(f"{prefix_len}-")


def test_adapter_download_mechanism_c(local_server, tmp_path):
    class FakeContext:
        request = _FakeRequestCtx()

    adapter = AuthAdapter(mechanism="c", context=FakeContext(), chunk_size=4096)
    dest = tmp_path / "out.bin"
    result = adapter.download(local_server, dest)
    assert result.ok is True
    assert result.check == "download" and result.mechanism == "c"
    assert dest.read_bytes() == PAYLOAD


def test_adapter_without_session_reports_requires_live(tmp_path):
    adapter = AuthAdapter(mechanism="a", jar_path=tmp_path / "missing.jar")
    for check in (adapter.playback_check, adapter.metadata_check):
        result = check("https://example.com/video/x")
        assert result.ok is None
        assert "requires live session" in result.detail
    result = adapter.download("https://example.com/video/x", tmp_path / "o.bin")
    assert result.ok is None
    result = adapter.refresh_check("https://example.com/video/x")
    assert result.ok is None
