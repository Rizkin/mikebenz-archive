"""Provider jobs: run one unit of model work (a Chunk, a cluster) on one Provider and record the outcome.

Owns the whole lifecycle of a job row: claim -> (call the Provider, any number of times) -> ok | failed |
refused, or released when the Provider is rate-limited. Callers supply only the work: a function that
takes `call(prompt)` and returns (result_text, extra_columns).

Row states: claimed, ok, failed, refused. "refused" is a Provider safety refusal; it is stored as
status 'failed' with an error starting REFUSED_PREFIX, so no migration is needed. A Provider never
re-runs a job it already has a row for; another Provider may take over only when every existing row
is refused.
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable, Protocol

from . import db

REFUSED_PREFIX = "SAFETY_BLOCKED"
KIMI_REFUSAL = "Provider safety policy blocked the response"
SAFETY_REFUSAL_RE = re.compile(r"safety polic|content[ _]polic|content[ _]filter|unsafe or sensitive content|\[1301\]", re.I)
GLM_REFUSAL_RE = SAFETY_REFUSAL_RE          # kept for existing callers
RATE_LIMIT_RE = re.compile(r"\b429\b|rate.?limit|too many requests|quota|purchase extra usage|hit your .{0,12}limit", re.I)
FILE_INSTRUCTION = ("Read the file prompt.md in the current directory and carry out the task in it exactly. "
                    "Read only that one file; use no other tools.")


class ProviderRefused(Exception):
    """The Provider's safety policy blocked the reply."""


class ProviderRetryable(Exception):
    """Rate limit or quota: the job should go back in the queue, not be marked failed."""


class LostClaim(RuntimeError):
    """The job row vanished (stale-claim cleanup by another worker) before the result was recorded."""


class Outcome(str, Enum):
    OK = "ok"
    FAILED = "failed"
    REFUSED = "refused"
    RELEASED = "released"


class Provider(Protocol):
    name: str

    def call(self, prompt: str, *, timeout: int, via_file: bool) -> str: ...


@dataclass(frozen=True)
class CliProvider:
    """A subscription CLI wrapper. kimi prints plain text; glm prints a JSON envelope with a `result` field."""
    name: str
    wrapper: str
    json_reply: bool
    args: tuple[str, ...] = ()   # fixed leading arguments (model, output format)
    stdin: bool = False          # send the prompt on stdin: no argv limit, no file tool needed

    def call(self, prompt: str, *, timeout: int, via_file: bool) -> str:
        with tempfile.TemporaryDirectory(prefix=f"{self.name}_job_") as d:      # empty cwd: nothing to touch
            if self.stdin:
                p = subprocess.run([self.wrapper, *self.args], input=prompt, capture_output=True, text=True,
                                   timeout=timeout, cwd=d, errors="replace")
                return self._reply(p)
            if via_file:                                                       # prompt is past the argv limit
                (Path(d) / "prompt.md").write_text(prompt, encoding="utf-8")
                argv = [self.wrapper, FILE_INSTRUCTION]
            else:
                argv = [self.wrapper, prompt]
            p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, cwd=d, errors="replace")
        return self._reply(p)

    def _reply(self, p: subprocess.CompletedProcess) -> str:
        if not self.json_reply:
            if KIMI_REFUSAL in p.stdout:
                raise ProviderRefused(f"{self.name} refused mid-reply")
            if p.returncode != 0 and not p.stdout.strip():
                self._raise(f"{self.name} rc={p.returncode}: {p.stderr[-160:]}")
            return p.stdout
        try:
            out = json.loads(p.stdout)
        except ValueError:
            self._raise(f"{self.name} rc={p.returncode}: {(p.stderr or p.stdout)[-160:]}")
        if out.get("is_error") or not out.get("result"):
            self._raise(f"{self.name} error: {str(out.get('result') or out)[:160]}")
        return out["result"]

    def _raise(self, msg: str):
        if SAFETY_REFUSAL_RE.search(msg):
            raise ProviderRefused(msg)
        if RATE_LIMIT_RE.search(msg):
            raise ProviderRetryable(msg)
        raise RuntimeError(msg)


@dataclass(frozen=True)
class ProxyProvider:
    """A model served by the LiteLLM proxy (http://127.0.0.1:4000).

    The prompt travels in the JSON body, so `via_file` is irrelevant here. Uses the OpenAI-style
    /v1/chat/completions endpoint: it is the one the proxy serves every backend uniformly, and it
    returns plain text, so no response-shape translation is needed.

    max_tokens must cover a whole scenario register: finished passes in this archive run to 248k
    characters (~60k tokens), so a small cap would truncate every pass and the continuation
    mechanism would have to stitch them back together.
    """
    name: str
    model: str
    url: str = "http://127.0.0.1:4000/v1/chat/completions"
    max_tokens: int = 65536

    def call(self, prompt: str, *, timeout: int, via_file: bool) -> str:
        del via_file                       # the prompt is in the body; no argv limit applies
        key = os.environ.get("LITELLM_MASTER_KEY")
        if not key:
            raise RuntimeError("LITELLM_MASTER_KEY is unset; cannot call the LiteLLM proxy")
        body = json.dumps({
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            self.url, data=body, method="POST",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = response.read()
        except urllib.error.HTTPError as ex:
            detail = ex.read(65536).decode("utf-8", errors="replace")
            message = f"{self.name} HTTP {ex.code}: {detail[:500]}"
            if ex.code in (408, 409, 429) or ex.code >= 500:
                raise ProviderRetryable(message) from ex
            if SAFETY_REFUSAL_RE.search(detail):
                raise ProviderRefused(message) from ex
            if RATE_LIMIT_RE.search(detail):
                raise ProviderRetryable(message) from ex
            raise RuntimeError(message) from ex
        except (urllib.error.URLError, TimeoutError, socket.timeout) as ex:
            raise ProviderRetryable(f"{self.name} proxy transport error: {ex}") from ex
        try:
            result = json.loads(payload)
            choice = result["choices"][0]
            message = choice["message"]
            reply = message["content"]
        except (ValueError, TypeError, KeyError, IndexError) as ex:
            raise RuntimeError(f"{self.name} malformed proxy response: {payload[:300]!r}") from ex
        if message.get("refusal") or choice.get("finish_reason") == "content_filter":
            raise ProviderRefused(f"{self.name} refused the response")
        if not isinstance(reply, str) or not reply.strip():
            raise RuntimeError(f"{self.name} returned empty non-refusal content")
        # Only a SHORT non-YAML answer can be a whole-response policy refusal; a long reply that
        # merely quotes a policy inside an extracted section must not be misread as a refusal.
        if len(reply) < 1000 and not re.search(r"^meta:\s*$", reply, re.M) and SAFETY_REFUSAL_RE.search(reply):
            raise ProviderRefused(f"{self.name} refused: {reply[:300]}")
        return reply


# Model routing for extraction. The subscription CLIs (glm, kimi1, claude) are kept for the KG
# pipeline; scenario extraction uses the proxy models only. cc-sonnet is deliberately absent: it
# draws on the same pool the operator's own Claude Code session uses.
PROVIDERS = {"kimi": CliProvider("kimi", "kimi1", json_reply=False), "glm": CliProvider("glm", "glm", json_reply=True),
             # the operator's own Claude Code login; no tools, so it can only answer
             "sonnet": CliProvider("sonnet", "claude", json_reply=True, stdin=True,
                                   args=("-p", "--model", "claude-sonnet-5-5", "--output-format", "json", "--tools", "")),
             # proxy-routed models (LiteLLM at 127.0.0.1:4000)
             "gpt-sol": ProxyProvider("gpt-sol", "gpt-sol"),
             "gpt-luna": ProxyProvider("gpt-luna", "gpt-luna"),
             "cc-minimax": ProxyProvider("cc-minimax", "cc-minimax"),
             "go-kimi": ProxyProvider("go-kimi", "go-kimi")}


@dataclass(frozen=True)
class JobTable:
    table: str
    key: str                    # column naming the job (chunk_id, cluster_id)
    result: str                 # column holding the result text
    columns: tuple[str, ...]    # extra columns a job may fill (model, n_calls, tokens, ...)
    stale_min: int              # a claim not touched for this long is deleted by the next claim


KG = JobTable("kg_extractions", "chunk_id", "result_json",
              ("model", "input_tokens", "output_tokens", "cost_usd", "rel_dropped"), stale_min=20)
SCENARIO = JobTable("scenario_passes", "cluster_id", "result_yaml", ("model", "n_calls"), stale_min=180)

_NOW = "strftime('%Y-%m-%dT%H:%M:%fZ','now')"


def claim(db_path, t: JobTable, provider: str, candidates_sql: str, args: tuple = (), limit: int = 1,
          *, compare: bool = False, retry_failed: bool = False) -> list[int]:
    """Claim up to `limit` keys from `candidates_sql` (a query returning one `id` column, in priority order).

    compare=True ignores other Providers' rows (cross-Provider comparison runs). retry_failed=True lets this
    Provider take over a job the other Provider failed, not only one it refused; ok and claimed rows still block."""
    if compare:
        other = ""
    elif retry_failed:
        other = " OR p.status!='failed'"
    else:
        other = f" OR p.error IS NULL OR p.error NOT LIKE '{REFUSED_PREFIX}%'"

    def fn(c):
        c.execute(f"DELETE FROM {t.table} WHERE status='claimed' AND claimed_at < strftime('%Y-%m-%dT%H:%M:%fZ','now', ?)",
                  (f"-{t.stale_min} minutes",))
        keys = [r[0] for r in c.execute(
            f"SELECT cand.id FROM ({candidates_sql}) cand WHERE NOT EXISTS (SELECT 1 FROM {t.table} p "
            f"WHERE p.{t.key}=cand.id AND (p.provider=?{other})) ORDER BY cand.id LIMIT ?", (*args, provider, limit))]
        c.executemany(f"INSERT INTO {t.table} ({t.key}, provider, status) VALUES (?,?,'claimed')",
                      [(k, provider) for k in keys])
        return keys
    return db.write(db_path, fn)


def _touch(db_path, t: JobTable, provider: str, key: int) -> None:
    def fn(c):
        n = c.execute(f"UPDATE {t.table} SET claimed_at={_NOW} WHERE {t.key}=? AND provider=? AND status='claimed'",
                      (key, provider)).rowcount
        if n != 1:
            raise LostClaim(f"{t.table} {t.key}={key} provider={provider}: claim is gone")
    db.write(db_path, fn)


def _finish(db_path, t: JobTable, provider: str, key: int, status: str, latency: float, *,
            result: str | None = None, error: str | None = None, extra: dict | None = None) -> None:
    extra = extra or {}
    bad = set(extra) - set(t.columns)
    if bad:
        raise ValueError(f"{t.table} has no job column(s) {sorted(bad)}")
    sets = ", ".join([f"status=?, finished_at={_NOW}, latency_sec=?, error=?, {t.result}=?"] + [f"{k}=?" for k in extra])

    def fn(c):
        n = c.execute(f"UPDATE {t.table} SET {sets} WHERE {t.key}=? AND provider=? AND status='claimed'",
                      (status, latency, error, result, *extra.values(), key, provider)).rowcount
        if n != 1:
            raise LostClaim(f"{t.table} {t.key}={key} provider={provider}: result not recorded, claim is gone")
    db.write(db_path, fn)


def _release(db_path, t: JobTable, provider: str, key: int) -> None:
    db.write(db_path, lambda c: c.execute(
        f"DELETE FROM {t.table} WHERE {t.key}=? AND provider=? AND status='claimed'", (key, provider)))


def run_job(db_path, t: JobTable, provider: Provider, key: int,
            work: Callable[[Callable[..., str]], tuple[str, dict]], *, timeout: int) -> Outcome:
    """Run a claimed job. `work(call)` returns (result_text, extra_columns); `call(prompt, via_file=False)` is
    one Provider call that also keeps the claim alive. Raising ProviderRefused / ProviderRetryable from `work`
    (or from a call) records a refusal / releases the job; any other exception records a failure."""
    t0 = time.monotonic()
    calls = 0

    def call(prompt: str, *, via_file: bool = False) -> str:
        nonlocal calls
        _touch(db_path, t, provider.name, key)
        calls += 1
        return provider.call(prompt, timeout=timeout, via_file=via_file)

    def done(status: str, **kw) -> None:
        extra = dict(kw.pop("extra", None) or {})
        if "n_calls" in t.columns:
            extra["n_calls"] = calls
        _finish(db_path, t, provider.name, key, status, time.monotonic() - t0, extra=extra, **kw)

    try:
        result, extra = work(call)
    except LostClaim:
        raise
    except ProviderRetryable:
        _release(db_path, t, provider.name, key)
        return Outcome.RELEASED
    except ProviderRefused as ex:
        done("failed", error=f"{REFUSED_PREFIX}: {provider.name} refused; not retried on this provider. {ex}"[:300])
        return Outcome.REFUSED
    except Exception as ex:
        done("failed", error=f"{type(ex).__name__}: {ex}"[:300])
        return Outcome.FAILED
    done("ok", result=result, extra=extra)
    return Outcome.OK


def refused(db_path, t: JobTable) -> list[tuple[int, str]]:
    """(key, provider) of every job a Provider refused."""
    conn = db.connect(db_path)
    try:
        return list(conn.execute(f"SELECT {t.key}, provider FROM {t.table} WHERE error LIKE ? ORDER BY 1,2",
                                 (REFUSED_PREFIX + "%",)))
    finally:
        conn.close()
