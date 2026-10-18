"""Sanitized yt-dlp runner.

Invokes the venv's yt-dlp, captures output, and scrubs anything that
looks like a cookie, signature, or token BEFORE anything is logged or
returned. Returns a plain dict shaped for `download_attempts` rows:
engine, engine_version, outcome, http_status, bytes_downloaded,
error_class.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
VENV_YTDLP = PROJECT_ROOT / ".venv" / "Scripts" / "yt-dlp.exe"
VENV_YTDLP_POSIX = PROJECT_ROOT / ".venv" / "bin" / "yt-dlp"

REDACTED = "<redacted>"

# Order matters: cookie headers first (they contain name=value pairs that
# the generic patterns below would only partially catch).
_SECRET_PATTERNS = [
    re.compile(r"(?im)^(set-cookie\s*:\s*).*$"),
    re.compile(r"(?i)(cookie[s]?\s*:\s*)([^\r\n]+)"),
    # query/header style secrets: sig=, signature=, token=, session=, etc.
    re.compile(
        r"(?i)\b(sig|signature|token|session|sessionid|auth|auth_token|"
        r"access_token|bearer|api[-_]?key|secret|ct0|kdt|twid|"
        r"personalization_id|guest_id|sapisid|ssid|hsid|sid|"
        # CloudFront signed URLs / Akamai tokens / generic HMAC
        r"policy|key-pair-id|hdnts|hdnea|hmac|__token__)(=|%3D)([^\s&\"']+)"
    ),
    re.compile(r"(?im)^(authorization\s*:\s*).*$"),
]


def scrub(text: str | None, secrets: tuple[str, ...] | list[str] = ()) -> str:
    """Remove credential-shaped content and any explicit secret values."""
    if not text:
        return ""
    out = text
    for secret in secrets:
        if secret:
            out = out.replace(secret, REDACTED)
    for pattern in _SECRET_PATTERNS:
        if pattern.pattern.startswith("(?im)^(set-cookie") or pattern.pattern.startswith(
            "(?im)^(authorization"
        ):
            out = pattern.sub(lambda m: m.group(1) + REDACTED, out)
        elif "cookie" in pattern.pattern:
            out = pattern.sub(lambda m: m.group(1) + REDACTED, out)
        else:
            out = pattern.sub(lambda m: m.group(1) + m.group(2) + REDACTED, out)
    return out


def scrub_args(args: list[str], secrets: tuple[str, ...] | list[str] = ()) -> list[str]:
    """Scrub argv for logging. Cookie file paths are safe; values are not."""
    return [scrub(a, secrets) for a in args]


_ERROR_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"Could not copy \w+ cookie database|Failed to decrypt|"
                r"decrypting cookies|App-Bound", re.I), "cookie_db_error"),
    (re.compile(r"HTTP Error (\d{3})", re.I), "http_error"),
    (re.compile(r"Private video|Sign in if you", re.I), "private_video"),
    (re.compile(r"[Ll]ogin required|Sign in to confirm|--cookies", re.I), "login_required"),
    (re.compile(r"Video unavailable|This video is not available", re.I), "unavailable"),
    (re.compile(r"Too Many Requests|429|rate.?limit", re.I), "rate_limited"),
    (re.compile(r"Unsupported URL", re.I), "unsupported_url"),
    (re.compile(r"urlopen error|timed out|Connection (?:refused|reset)|"
                r"Name or service not known|getaddrinfo", re.I), "network"),
    (re.compile(r"ExtractorError|Unable to extract", re.I), "extractor_error"),
]


def classify_error(stderr: str) -> tuple[str | None, int | None]:
    """Map yt-dlp stderr to (error_class, http_status) for download_attempts."""
    if not stderr:
        return None, None
    http_status = None
    m = re.search(r"HTTP Error (\d{3})", stderr)
    if m:
        http_status = int(m.group(1))
    for pattern, error_class in _ERROR_RULES:
        if pattern.search(stderr):
            return error_class, http_status
    return "unknown", http_status


def _binary() -> str:
    for candidate in (VENV_YTDLP, VENV_YTDLP_POSIX):
        if candidate.exists():
            return str(candidate)
    found = shutil.which("yt-dlp")
    if found:
        return found
    raise FileNotFoundError("yt-dlp not found in venv or on PATH")


_engine_version_cache: str | None = None


def engine_version() -> str:
    global _engine_version_cache
    if _engine_version_cache is None:
        proc = subprocess.run(
            [_binary(), "--version"], capture_output=True, text=True, timeout=60
        )
        _engine_version_cache = proc.stdout.strip() or "unknown"
    return _engine_version_cache


def run_ytdlp(
    args: list[str],
    secrets: tuple[str, ...] | list[str] = (),
    timeout: int = 600,
) -> dict:
    """Run yt-dlp and return a sanitized attempt dict for download_attempts.

    Never raises for yt-dlp failures; only for local problems (timeout,
    missing binary). Nothing returned contains cookie/signature material.
    """
    cmd = [_binary()] + args
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout,
        )
        stdout, stderr, rc = proc.stdout, proc.stderr, proc.returncode
        outcome = "success" if rc == 0 else "failure"
        error_class, http_status = classify_error(stderr)
    except subprocess.TimeoutExpired:
        stdout, stderr, rc = "", f"timeout after {timeout}s", None
        outcome, error_class, http_status = "failure", "timeout", None

    return {
        "engine": "yt-dlp",
        "engine_version": engine_version(),
        "command": scrub_args(args, secrets),
        "outcome": outcome,
        "returncode": rc,
        "http_status": http_status,
        "bytes_downloaded": None,  # filled in by the caller from file stats
        "error_class": error_class,
        "stdout_tail": scrub(stdout, secrets)[-2000:],
        "stderr_tail": scrub(stderr, secrets)[-2000:],
    }
