import io
import json
import sqlite3

import pytest

from src.archive import db
from src.archive import provider_jobs as pj
from src.archive.provider_jobs import Outcome, ProviderRefused, ProviderRetryable

CANDIDATES = "SELECT id FROM scenario_clusters"


class Scripted:
    """Provider fake: each call pops the next scripted reply; an Exception instance is raised instead."""

    def __init__(self, name, *script):
        self.name, self.script, self.prompts = name, list(script), []

    def call(self, prompt, *, timeout, via_file):
        self.prompts.append(prompt)
        r = self.script.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture
def path(tmp_path):
    p = tmp_path / "m.sqlite3"
    db.init_db(p)
    db.write(p, lambda c: c.executemany(
        "INSERT INTO scenario_clusters (id, label, n_words, media_ids) VALUES (?,?,?,?)", [(1, "a", 1, "[]"), (2, "b", 1, "[]")]))
    return p


def row(path, key, provider):
    c = sqlite3.connect(path)
    try:
        return c.execute("SELECT status, error, result_yaml, n_calls FROM scenario_passes WHERE cluster_id=? AND provider=?",
                         (key, provider)).fetchone()
    finally:
        c.close()


def run(path, provider, key, work):
    return pj.run_job(path, pj.SCENARIO, provider, key, work, timeout=1)


def test_complete_job_is_recorded_ok_with_call_count(path):
    assert pj.claim(path, pj.SCENARIO, "kimi", CANDIDATES) == [1]
    fake = Scripted("kimi", "part one", "part two")
    out = run(path, fake, 1, lambda call: (call("a") + call("b"), {}))
    assert out is Outcome.OK
    assert row(path, 1, "kimi") == ("ok", None, "part onepart two", 2)


def test_work_failure_is_recorded_failed_and_never_rerun_by_same_provider(path):
    pj.claim(path, pj.SCENARIO, "kimi", CANDIDATES)

    def work(call):
        raise ValueError("truncated")
    assert run(path, Scripted("kimi"), 1, work) is Outcome.FAILED
    assert row(path, 1, "kimi")[:2] == ("failed", "ValueError: truncated")
    assert pj.claim(path, pj.SCENARIO, "kimi", CANDIDATES, limit=5) == [2]       # cluster 1 is not offered again
    assert pj.claim(path, pj.SCENARIO, "glm", CANDIDATES, limit=5) == []         # a plain failure blocks the other provider


def test_refusal_is_recorded_and_only_the_other_provider_may_take_over(path):
    pj.claim(path, pj.SCENARIO, "kimi", CANDIDATES)
    out = run(path, Scripted("kimi", ProviderRefused("refused mid-reply")), 1, lambda call: (call("p"), {}))
    assert out is Outcome.REFUSED
    status, err, _, calls = row(path, 1, "kimi")
    assert status == "failed" and err.startswith(pj.REFUSED_PREFIX) and calls == 1
    assert pj.refused(path, pj.SCENARIO) == [(1, "kimi")]
    assert pj.claim(path, pj.SCENARIO, "kimi", CANDIDATES, limit=5) == [2]       # same provider: never again
    assert pj.claim(path, pj.SCENARIO, "glm", CANDIDATES, limit=5) == [1]        # other provider: allowed once
    run(path, Scripted("glm", ProviderRefused("400 [1301]")), 1, lambda call: (call("p"), {}))
    assert pj.claim(path, pj.SCENARIO, "glm", CANDIDATES, limit=5) == []         # both refused: nobody retries


def test_rate_limit_releases_the_job_for_a_later_retry(path):
    pj.claim(path, pj.SCENARIO, "glm", CANDIDATES)
    out = run(path, Scripted("glm", ProviderRetryable("429")), 1, lambda call: (call("p"), {}))
    assert out is Outcome.RELEASED
    assert row(path, 1, "glm") is None
    assert pj.claim(path, pj.SCENARIO, "glm", CANDIDATES) == [1]


def test_stale_claim_is_swept_but_a_touched_claim_survives(path):
    pj.claim(path, pj.SCENARIO, "kimi", CANDIDATES)
    old = "2000-01-01T00:00:00.000Z"
    db.write(path, lambda c: c.execute("UPDATE scenario_passes SET claimed_at=?", (old,)))
    seen = []

    def work(call):
        call("p")                                    # a call refreshes the claim
        seen.append(pj.claim(path, pj.SCENARIO, "glm", CANDIDATES, limit=5))   # a concurrent claim sweeps stale rows
        return "x", {}
    assert run(path, Scripted("kimi", "r"), 1, work) is Outcome.OK
    assert seen == [[2]]                             # cluster 1 stayed claimed; glm only got cluster 2
    assert row(path, 1, "kimi")[0] == "ok"


def test_lost_claim_raises_instead_of_silently_recording_nothing(path):
    pj.claim(path, pj.SCENARIO, "kimi", CANDIDATES)

    def work(call):
        db.write(path, lambda c: c.execute("DELETE FROM scenario_passes"))     # swept by someone else mid-job
        return "x", {}
    with pytest.raises(pj.LostClaim):
        run(path, Scripted("kimi"), 1, work)


def test_unknown_extra_column_is_rejected(path):
    pj.claim(path, pj.SCENARIO, "kimi", CANDIDATES)
    with pytest.raises(ValueError):
        run(path, Scripted("kimi"), 1, lambda call: ("x", {"bogus": 1}))


def test_compare_mode_claims_a_key_another_provider_already_has(path):
    pj.claim(path, pj.SCENARIO, "kimi", CANDIDATES)
    assert pj.claim(path, pj.SCENARIO, "glm", CANDIDATES, limit=5, compare=True) == [1, 2]


def test_retry_failed_lets_the_other_provider_take_over_a_plain_failure(path):
    pj.claim(path, pj.SCENARIO, "kimi", CANDIDATES)

    def work(call):
        raise ValueError("truncated")
    run(path, Scripted("kimi"), 1, work)
    assert pj.claim(path, pj.SCENARIO, "glm", CANDIDATES, limit=5) == [2]
    assert pj.claim(path, pj.SCENARIO, "kimi", CANDIDATES, limit=5, retry_failed=True) == []   # own failure still blocks
    assert pj.claim(path, pj.SCENARIO, "glm", CANDIDATES, limit=5, retry_failed=True) == [1]
    assert pj.claim(path, pj.SCENARIO, "glm", CANDIDATES, limit=5, retry_failed=True) == []    # now claimed: blocks


def test_cli_provider_classifies_replies():
    kimi, glm = pj.PROVIDERS["kimi"], pj.PROVIDERS["glm"]

    class P:
        def __init__(self, out, err="", rc=0):
            self.stdout, self.stderr, self.returncode = out, err, rc
    assert kimi._reply(P("hello")) == "hello"
    with pytest.raises(ProviderRefused):
        kimi._reply(P("yaml...\nProvider safety policy blocked the response.\n"))
    assert kimi._reply(P("a reply that mentions content policy in its text")) == "a reply that mentions content policy in its text"
    assert glm._reply(P('{"result": "ok", "is_error": false}')) == "ok"
    with pytest.raises(ProviderRefused):
        glm._reply(P('{"is_error": true, "result": "API Error: 400 [1301] unsafe or sensitive content"}'))
    with pytest.raises(ProviderRetryable):
        glm._reply(P('{"is_error": true, "result": "API Error: 429 rate limit"}'))
    with pytest.raises(ProviderRetryable):
        kimi._reply(P("", "continue now, purchase extra usage or upgrade your plan: ...?tab=quota", rc=1))
    with pytest.raises(RuntimeError):
        glm._reply(P("not json", rc=1))


# --- proxy provider ---------------------------------------------------------------

class FakeHTTP:
    """Stands in for urllib's HTTPError: .read() gives the response body."""

    def __init__(self, code, body):
        self.code, self.body = code, body

    def read(self, *_a):
        return self.body.encode()

    def close(self):
        pass


def _proxy(monkeypatch, reply=None, http_error=None, payload=None):
    """A ProxyProvider whose urlopen is replaced; returns the provider and captures the request."""
    seen = {}

    def fake_urlopen(request, timeout=None):
        seen["body"] = json.loads(request.data.decode())
        seen["headers"] = request.headers
        if http_error:
            raise http_error
        body = payload if payload is not None else {"choices": [{"message": {"content": reply},
                                                                 "finish_reason": "stop"}]}
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr(pj.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("LITELLM_MASTER_KEY", "test-key")
    return pj.PROVIDERS["gpt-sol"], seen


def test_proxy_provider_posts_the_prompt_and_returns_the_text(monkeypatch):
    provider, seen = _proxy(monkeypatch, reply="meta:\n  extraction_complete: true\n")
    assert provider.call("the prompt", timeout=5, via_file=False) == "meta:\n  extraction_complete: true\n"
    assert seen["body"]["model"] == "gpt-sol"
    assert seen["body"]["messages"] == [{"role": "user", "content": "the prompt"}]
    assert seen["body"]["max_tokens"] == provider.max_tokens


def test_proxy_provider_sends_the_prompt_in_the_body_not_a_file(monkeypatch):
    provider, seen = _proxy(monkeypatch, reply="ok")
    provider.call("x" * 100000, timeout=5, via_file=True)      # via_file is irrelevant over HTTP
    assert len(seen["body"]["messages"][0]["content"]) == 100000


def test_proxy_provider_classifies_http_errors(monkeypatch):
    import urllib.error
    provider, _ = _proxy(monkeypatch, http_error=urllib.error.HTTPError(
        "u", 429, "Too Many Requests", {}, FakeHTTP(429, "rate limit exceeded")))
    with pytest.raises(ProviderRetryable):
        provider.call("p", timeout=5, via_file=False)

    provider, _ = _proxy(monkeypatch, http_error=urllib.error.HTTPError(
        "u", 500, "Server Error", {}, FakeHTTP(500, "internal error")))
    with pytest.raises(ProviderRetryable):
        provider.call("p", timeout=5, via_file=False)

    provider, _ = _proxy(monkeypatch, http_error=urllib.error.HTTPError(
        "u", 400, "Bad Request", {}, FakeHTTP(400, "[1301] unsafe or sensitive content")))
    with pytest.raises(ProviderRefused):
        provider.call("p", timeout=5, via_file=False)

    provider, _ = _proxy(monkeypatch, http_error=urllib.error.HTTPError(
        "u", 401, "Unauthorized", {}, FakeHTTP(401, "invalid api key")))
    with pytest.raises(RuntimeError):
        provider.call("p", timeout=5, via_file=False)


def test_proxy_provider_detects_a_refusal_and_an_empty_reply(monkeypatch):
    provider, _ = _proxy(monkeypatch, reply="Provider safety policy blocked the response.")
    with pytest.raises(ProviderRefused):
        provider.call("p", timeout=5, via_file=False)

    provider, _ = _proxy(monkeypatch, reply="")
    with pytest.raises(RuntimeError):
        provider.call("p", timeout=5, via_file=False)


def test_proxy_provider_does_not_mistake_a_long_yaml_reply_for_a_refusal(monkeypatch):
    """A section that merely quotes a policy must not be read as the model refusing."""
    reply = "meta:\n  extraction_complete: true\nnotes:\n  - 'the content policy was discussed'\n" + "x" * 2000
    provider, _ = _proxy(monkeypatch, reply=reply)
    assert provider.call("p", timeout=5, via_file=False) == reply


def test_proxy_provider_requires_the_api_key(monkeypatch):
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    with pytest.raises(RuntimeError, match="LITELLM_MASTER_KEY"):
        pj.PROVIDERS["gpt-sol"].call("p", timeout=5, via_file=False)
