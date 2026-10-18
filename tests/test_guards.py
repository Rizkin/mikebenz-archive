"""Download guardrails: admission control (D-009), Gate B, format (D-011)."""

import shutil
from collections import namedtuple

import pytest

from src.archive import guards
from src.archive.auth_handoff import AuthAdapter, write_cookie_jar
from src.archive import ytdlp

real_check_admission = guards.check_admission  # conftest patches the module attr
Usage = namedtuple("Usage", "total used free")
GB = 1024**3


@pytest.fixture
def synthetic_cookies():
    return [{"name": "sess", "value": "FAKE_VALUE", "domain": ".x.com", "path": "/",
             "expires": 2000000000, "secure": True, "httpOnly": True}]


def test_admission_refuses_below_floor(monkeypatch, tmp_path):
    monkeypatch.setattr(shutil, "disk_usage", lambda p: Usage(1000 * GB, 970 * GB, 30 * GB))
    with pytest.raises(guards.DownloadBlocked, match="floor"):
        real_check_admission(tmp_path)


def test_admission_refuses_below_fraction(monkeypatch, tmp_path):
    monkeypatch.setattr(shutil, "disk_usage", lambda p: Usage(1000 * GB, 900 * GB, 100 * GB))
    with pytest.raises(guards.DownloadBlocked, match="of drive"):
        real_check_admission(tmp_path)


def test_admission_allows_plenty(monkeypatch, tmp_path):
    monkeypatch.setattr(shutil, "disk_usage", lambda p: Usage(1000 * GB, 500 * GB, 500 * GB))
    real_check_admission(tmp_path / "not" / "yet" / "created")


def test_gate_b_requires_marker(tmp_path):
    with pytest.raises(guards.DownloadBlocked, match="Gate B"):
        guards.require_gate_b(tmp_path / "GATE_B_APPROVED")
    (tmp_path / "GATE_B_APPROVED").write_text("go")
    guards.require_gate_b(tmp_path / "GATE_B_APPROVED")


def test_batch_download_blocked_without_gate_b(monkeypatch, tmp_path, synthetic_cookies):
    monkeypatch.setattr(guards, "GATE_B_APPROVAL", tmp_path / "nope")
    jar = write_cookie_jar(synthetic_cookies, tmp_path / "jar.txt")
    result = AuthAdapter("a", jar_path=jar).download("https://x/y", tmp_path / "o.mp4", batch=True)
    assert result.ok is False and "Gate B" in result.detail


def test_download_passes_lowest_quality_selector(monkeypatch, tmp_path, synthetic_cookies):
    seen = {}

    def fake_run(args, **kw):
        seen["args"] = args
        return {"outcome": "success", "stdout_tail": "", "stderr_tail": "",
                "http_status": None, "engine_version": "t", "error_class": None}

    monkeypatch.setattr(ytdlp, "run_ytdlp", fake_run)
    jar = write_cookie_jar(synthetic_cookies, tmp_path / "jar.txt")
    AuthAdapter("a", jar_path=jar).download("https://x/y", tmp_path / "o.mp4")
    assert seen["args"][seen["args"].index("-f") + 1] == "wv*+wa/w"


def test_playback_check_never_returns_signed_urls(monkeypatch, tmp_path, synthetic_cookies):
    monkeypatch.setattr(ytdlp, "run_ytdlp", lambda args, **kw: {
        "outcome": "success", "stdout_tail": "https://cdn/v.m3u8?Signature=SECRETSIG\nhttps://cdn/a.m3u8",
        "stderr_tail": "", "http_status": None, "engine_version": "t", "error_class": None})
    jar = write_cookie_jar(synthetic_cookies, tmp_path / "jar.txt")
    r = AuthAdapter("a", jar_path=jar).playback_check("https://x/y")
    assert r.ok and "SECRETSIG" not in r.detail and "2 media URL" in r.detail


def test_refresh_fails_when_probe_with_new_jar_fails(monkeypatch, tmp_path, synthetic_cookies):
    class Ctx:
        def cookies(self):
            return synthetic_cookies

    monkeypatch.setattr(ytdlp, "run_ytdlp", lambda args, **kw: {
        "outcome": "failure", "stdout_tail": "", "stderr_tail": "HTTP Error 403",
        "http_status": 403, "engine_version": "t", "error_class": "http_error"})
    a = AuthAdapter("a", context=Ctx(), jar_path=tmp_path / "jar.txt")
    r = a.refresh_check("https://x/y")
    assert r.ok is False and r.http_status == 403


@pytest.mark.parametrize("url", [
    "https://d1.cloudfront.net/v.mp4?Policy=POLICYB64&Signature=SIGVAL&Key-Pair-Id=APKAFAKE",
    "https://akamai.example/v.m3u8?hdnts=exp=1~acl=/*~hmac=HMACVAL",
    "https://akamai.example/v.m3u8?hdnea=exp=1~hmac=HMACVAL",
])
def test_scrub_cloudfront_akamai(url):
    out = ytdlp.scrub(url)
    for secret in ("POLICYB64", "SIGVAL", "APKAFAKE", "HMACVAL", "exp=1"):
        assert secret not in out
