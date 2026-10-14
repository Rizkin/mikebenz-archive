"""Sanitization tests for the yt-dlp runner. Synthetic secrets only;
invocations used here (--version, a bad flag) never touch the network."""

import json

from src.archive import ytdlp

FAKE_SESSION = "FAKE_SESSION_0123456789abcdef0123456789abcdef"
FAKE_TOKEN = "FAKE_TOKEN_fedcba9876543210fedcba9876543210"
FAKE_SIG = "FAKE_SIG_999888777"


def test_scrub_cookie_header():
    text = f"debug: Cookie: SESSION={FAKE_SESSION}; ct0=FAKE_CSRF_0000000000000000000000000000\r\n"
    out = ytdlp.scrub(text)
    for value in (FAKE_SESSION, "FAKE_CSRF_0000000000000000000000000000"):
        assert value not in out
    assert "<redacted>" in out


def test_scrub_url_query_secrets():
    text = f"https://cdn.example.com/v.mp4?sig={FAKE_SIG}&token={FAKE_TOKEN}&tag=keepme"
    out = ytdlp.scrub(text)
    assert FAKE_SIG not in out
    assert FAKE_TOKEN not in out
    assert "tag=keepme" in out  # non-secret params survive


def test_scrub_explicit_secrets():
    text = f"download with value {FAKE_SESSION} embedded"
    out = ytdlp.scrub(text, secrets=[FAKE_SESSION])
    assert FAKE_SESSION not in out


def test_classify_http_error():
    assert ytdlp.classify_error("ERROR: HTTP Error 403: Forbidden") == ("http_error", 403)
    assert ytdlp.classify_error("ERROR: unable to download video data: HTTP Error 404") == ("http_error", 404)


def test_classify_private_and_login():
    cls, status = ytdlp.classify_error(
        "ERROR: Private video. Sign in if you've been granted access to this video")
    assert cls == "private_video" and status is None
    cls, _ = ytdlp.classify_error("ERROR: Login required; use --cookies")
    assert cls == "login_required"


def test_classify_rate_limit_and_unavailable():
    assert ytdlp.classify_error("ERROR: HTTP Error 429: Too Many Requests") == ("http_error", 429)
    assert ytdlp.classify_error("ERROR: Video unavailable") == ("unavailable", None)


def test_classify_cookie_db_error():
    cls, status = ytdlp.classify_error(
        "ERROR: Could not copy Chrome cookie database. See https://github.com/yt-dlp/yt-dlp/issues/7271")
    assert cls == "cookie_db_error" and status is None


def test_run_ytdlp_version_success():
    result = ytdlp.run_ytdlp(["--version"])
    assert result["outcome"] == "success"
    assert result["engine"] == "yt-dlp"
    assert result["engine_version"].count(".") == 2
    assert result["error_class"] is None


def test_run_ytdlp_failure_shape_and_scrub():
    result = ytdlp.run_ytdlp(
        ["--definitely-not-an-option", f"--add-header", f"Cookie:SESSION={FAKE_SESSION}"],
        secrets=[FAKE_SESSION],
    )
    assert result["outcome"] == "failure"
    assert result["error_class"] is not None
    blob = json.dumps(result)
    assert FAKE_SESSION not in blob
    # dict carries everything a download_attempts row needs
    for key in ("engine", "engine_version", "outcome", "http_status",
                "bytes_downloaded", "error_class"):
        assert key in result
