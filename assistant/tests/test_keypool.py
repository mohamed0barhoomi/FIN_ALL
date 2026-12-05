"""Groq key pool (ported from the AFI project): rotation, cooldowns, the reserved pitch key, the shared chat/STT pool,
the request budget, and the rule that a key value never leaves keypool.py.

Offline: the real openai SDK against an httpx2 MockTransport that answers per key, and a fake clock (no real sleep).
The keys below are fake; the point of the last tests is that even they never show up in a log or a status.
"""

import json
import logging

import httpx2
import pytest
from fastapi.testclient import TestClient
from openai import OpenAI

from assistant import generation, pipeline, voice
from assistant.api import app
from assistant.metrics import METRICS
from assistant.providers import keypool, status
from assistant.providers.base import ProviderError
from assistant.providers.keypool import KeyPool, KeysUnavailable, nature_limite
from assistant.providers.openai_compat import GroqPoolProvider, groq_provider
from assistant.settings import Settings, settings

REAL_HOST_RESOLVES = keypool._host_resolves  # captured at import, before conftest replaces it

KEYS = [f"gsk_FAKE_SECRET_{i}_do_not_print" for i in range(1, 6)]
AUDIO = b"\x1aE\xdf\xa3fake-webm"


class Clock:
    def __init__(self):
        self.t = 1_000_000.0
        self.slept = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


def _chat_ok(tokens=50, limit="6000"):
    return httpx2.Response(200, headers={"x-ratelimit-limit-tokens": limit}, json={
        "id": "x", "object": "chat.completion", "created": 0, "model": "m",
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": '{"reply_text":"ok"}'}}],
        "usage": {"prompt_tokens": tokens - 10, "completion_tokens": 10, "total_tokens": tokens}})


def _429_minute(after="7"):
    return httpx2.Response(429, headers={"retry-after": after}, json={"error": {
        "message": "Rate limit reached for model `m` on tokens per minute (TPM): Limit 6000, Used 5990"}})


def _429_day():
    return httpx2.Response(429, headers={"retry-after": "3000"}, json={"error": {
        "message": "Rate limit reached for model `m` on tokens per day (TPD): Limit 500000, Used 499990"}})


class Groq:
    """A stubbed Groq: `behaviour[index]` answers the requests made with key `index` (1-based)."""

    def __init__(self, keys):
        self.index_of = {k: i + 1 for i, k in enumerate(keys)}
        self.behaviour = {}
        self.calls = []  # key index per request

    def handler(self, request):
        key = request.headers["authorization"].removeprefix("Bearer ")
        i = self.index_of[key]
        self.calls.append(i)
        answer = self.behaviour.get(i, lambda req: _chat_ok())
        return answer(request)

    def factory(self, api_key, base_url):
        return OpenAI(api_key=api_key, base_url=base_url, max_retries=0,
                      http_client=httpx2.Client(transport=httpx2.MockTransport(self.handler)))


def make_pool(n=3, reserved=None, mode="test", wait_max=0.0):
    keys, clock = KEYS[:n], Clock()
    groq = Groq(keys)
    pool = KeyPool(keys, base_url="https://groq.invalid/openai/v1", reserved=reserved, mode=mode,
                   wait_max=wait_max, client_factory=groq.factory, clock=clock, sleep=clock.sleep)
    return pool, groq, clock


def chat(pool, timeout=8.0):
    return GroqPoolProvider(pool, "m").complete("sys", "{}", timeout=timeout)


# ------------------------------------------------------------------ nature_limite (copied logic)

@pytest.mark.parametrize("headers, message, expected", [
    ({"retry-after": "7"}, "Rate limit reached on tokens per minute (TPM)", ("minute", 7.0)),
    ({"x-ratelimit-reset-tokens": "2m59.56s"}, "TPM", ("minute", 179.56)),
    ({}, "", ("minute", 10.0)),
    ({"retry-after": "3000"}, "Limit reached on tokens per day (TPD)", ("day", 3000.0)),
    ({}, "requests per day (RPD)", ("day", 3600.0)),
    ({"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "1h2m3s"}, "", ("day", 3723.0)),
])
def test_nature_limite(headers, message, expected):
    what, s = nature_limite(headers, message)
    assert (what, round(s, 2)) == expected


# ------------------------------------------------------------------ rotation

def test_minute_429_moves_to_next_key_and_first_key_comes_back_after_cooldown():
    pool, groq, clock = make_pool(3)
    groq.behaviour[1] = lambda req: _429_minute("7")
    c = chat(pool)
    assert c.text == '{"reply_text":"ok"}' and c.key_index == 2 and groq.calls == [1, 2]
    assert pool.status()["keys"][0]["state"] == "minute_limited"
    assert chat(pool).key_index == 2 and groq.calls[-1] == 2  # still cooling down: not retried
    clock.t += 8
    groq.behaviour[1] = lambda req: _chat_ok()
    assert pool.status()["keys"][0]["state"] == "available"
    assert chat(pool).key_index == 1


def test_day_429_sets_the_key_aside_and_it_is_not_retried():
    pool, groq, clock = make_pool(3)
    groq.behaviour[1] = lambda req: _429_day()
    assert chat(pool).key_index == 2
    groq.behaviour[1] = lambda req: _chat_ok()  # even if it would answer now
    for _ in range(3):
        assert chat(pool).key_index == 2
    assert groq.calls.count(1) == 1
    assert pool.status()["keys"][0]["state"] == "day_exhausted"


@pytest.mark.parametrize("status", [401, 403])
def test_auth_error_on_one_key_does_not_fail_the_request(status):
    pool, groq, clock = make_pool(2)
    groq.behaviour[1] = lambda req: httpx2.Response(status, json={"error": {"message": "Invalid API Key"}})
    assert chat(pool).key_index == 2
    k1 = pool.status()["keys"][0]
    assert k1["state"] == "minute_limited" and k1["available_in_s"] == 3600
    assert chat(pool).key_index == 2 and groq.calls.count(1) == 1


@pytest.mark.parametrize("failure", ["500", "503"])
def test_transient_failure_sets_the_key_aside_five_seconds(failure):
    pool, groq, clock = make_pool(2)
    groq.behaviour[1] = lambda req: httpx2.Response(int(failure), json={"error": {"message": "x"}})
    assert chat(pool).key_index == 2
    assert pool.status()["keys"][0]["available_in_s"] == 5


def test_other_4xx_is_not_rotated():
    pool, groq, clock = make_pool(3)
    groq.behaviour[1] = lambda req: httpx2.Response(400, json={"error": {"message": "bad model"}})
    with pytest.raises(ProviderError) as e:
        chat(pool)
    assert e.value.reason == "http_error" and groq.calls == [1]


def test_all_keys_limited_is_a_clean_signal():
    pool, groq, clock = make_pool(3)
    for i in (1, 2, 3):
        groq.behaviour[i] = lambda req: _429_minute("30")
    with pytest.raises(ProviderError) as e:
        chat(pool)
    assert e.value.reason == "all_keys_exhausted" and groq.calls == [1, 2, 3]


def test_waits_for_a_key_that_frees_up_soon_instead_of_falling_back():
    pool, groq, clock = make_pool(2, wait_max=20)
    for i in (1, 2):
        groq.behaviour[i] = lambda req: _429_minute("3")
    with pytest.raises(ProviderError):  # 3 s cooldown, but only 2 s of budget: no wait, clean fallback
        chat(pool, timeout=2.0)
    assert clock.slept == []
    for i in (1, 2):
        groq.behaviour[i] = lambda req: _chat_ok()
    clock.t += 0.5
    c = chat(pool, timeout=8.0)  # both still cooling (2.5 s left): wait, then key 1
    assert c.key_index == 1 and len(clock.slept) == 1 and 2 < clock.slept[0] < 3


def test_no_wait_beyond_groq_wait_max():
    pool, groq, clock = make_pool(1, wait_max=20)
    groq.behaviour[1] = lambda req: _429_minute("45")
    with pytest.raises(ProviderError) as e:
        chat(pool, timeout=60.0)
    assert e.value.reason == "all_keys_exhausted" and clock.slept == []


def test_proactive_tpm_check_skips_a_key_about_to_breach():
    pool, groq, clock = make_pool(2)
    groq.behaviour[1] = lambda req: _chat_ok(tokens=5900, limit="6000")
    assert chat(pool).key_index == 1  # learns TPM 6000, 5900 used this minute
    assert chat(pool).key_index == 2  # 5900 + the estimate (> MAX_COMPLETION_TOKENS = 160) would breach key 1's TPM
    clock.t += 61
    assert chat(pool).key_index == 1


def test_each_call_gets_the_remaining_budget_as_timeout():
    seen = []
    pool, groq, clock = make_pool(2)

    def op(client, remaining):
        seen.append((remaining.read, remaining.connect))
        clock.t += 3  # this attempt took 3 s, then a 5xx
        raise _server_error()
    with pytest.raises(KeysUnavailable) as e:
        pool.run(op, timeout=8.0)
    assert seen == [(8.0, 1.5), (5.0, 1.5)] and e.value.reason == "all_keys_exhausted"  # connect capped at 1.5 s
    with pytest.raises(KeysUnavailable) as e:
        pool.run(lambda c, r: None, timeout=0)
    assert e.value.reason == "timeout"


def _api_timeout():
    import openai
    return openai.APITimeoutError(request=httpx2.Request("POST", "https://groq.invalid"))


def _server_error():
    import openai
    req = httpx2.Request("POST", "https://groq.invalid")
    return openai.InternalServerError("x", response=httpx2.Response(503, request=req), body=None)


# ------------------------------------------------------------------ no network (user: cable out < 3 s)

@pytest.mark.parametrize("failure", ["connect_error", "connect_timeout"])
def test_no_network_fails_at_once_without_rotating_and_skips_the_next_calls(failure):
    pool, groq, clock = make_pool(3)

    def down(req):
        if failure == "connect_error":
            raise httpx2.ConnectError("no route", request=req)
        raise httpx2.ConnectTimeout("connect", request=req)
    for i in (1, 2, 3):
        groq.behaviour[i] = down
    with pytest.raises(ProviderError) as e:
        chat(pool)
    assert e.value.reason == "unreachable" and groq.calls == [1]  # one call, never key after key
    with pytest.raises(ProviderError):
        chat(pool)
    assert groq.calls == [1]  # skipped in 0 ms while the network is marked down
    assert pool.status()["unreachable_for_s"] == 15
    clock.t += 16
    for i in (1, 2, 3):
        groq.behaviour[i] = lambda req: _chat_ok()
    assert chat(pool).key_index == 1  # cable back: seen on the next call


def test_read_timeout_spends_the_budget_without_rotating():
    pool, groq, clock = make_pool(2)
    groq.behaviour[1] = lambda req: (_ for _ in ()).throw(httpx2.ReadTimeout("slow", request=req))
    with pytest.raises(ProviderError) as e:
        chat(pool)
    assert e.value.reason == "timeout" and groq.calls == [1] and not pool.status()["unreachable_for_s"]


def test_dns_failure_is_unreachable_without_any_call(monkeypatch):
    monkeypatch.setattr(keypool, "_host_resolves", lambda host, timeout: False)
    pool, groq, clock = make_pool(2)
    with pytest.raises(ProviderError) as e:
        chat(pool)
    assert e.value.reason == "unreachable" and groq.calls == []


def test_dns_lookup_is_bounded():
    """The real resolver (captured before conftest replaces it): a lookup that hangs is cut at the timeout."""
    import socket
    import time as _t
    from unittest import mock

    def hangs(*a, **k):
        _t.sleep(2)
        return []
    with mock.patch.object(socket, "getaddrinfo", hangs):
        t0 = _t.monotonic()
        assert REAL_HOST_RESOLVES("api.groq.com", 0.3) is False
        assert _t.monotonic() - t0 < 1.0
    with mock.patch.object(socket, "getaddrinfo", lambda *a, **k: []):
        assert REAL_HOST_RESOLVES("api.groq.com", 0.3) is True
    with mock.patch.object(socket, "getaddrinfo", mock.Mock(side_effect=socket.gaierror("no network"))):
        assert REAL_HOST_RESOLVES("api.groq.com", 0.3) is False


# ------------------------------------------------------------------ the reserved pitch key

def test_test_mode_keeps_the_pitch_key_until_every_other_key_is_day_exhausted():
    pool, groq, clock = make_pool(3, reserved=2, mode="test")
    for _ in range(4):
        assert chat(pool).key_index in (1, 3)
    assert 2 not in groq.calls and pool.status()["order"] == [1, 3]
    groq.behaviour[1] = lambda req: _429_minute("30")
    groq.behaviour[3] = lambda req: _429_day()
    with pytest.raises(ProviderError) as e:  # key 1 is only minute-limited: no pitch key, fall back
        chat(pool)
    assert e.value.reason == "all_keys_exhausted" and 2 not in groq.calls
    clock.t += 31
    groq.behaviour[1] = lambda req: _429_day()
    assert chat(pool).key_index == 2  # now every other key is out for the day
    assert pool.status()["order"] == [1, 3, 2]


def test_prod_mode_uses_the_pitch_key_first():
    pool, groq, clock = make_pool(3, reserved=2, mode="prod")
    assert chat(pool).key_index == 2 and pool.status()["order"] == [2, 1, 3]


@pytest.mark.parametrize("reserved", [0, 4, 99])
def test_out_of_range_pitch_key_is_ignored(reserved):
    pool, groq, clock = make_pool(3, reserved=reserved, mode="test")
    assert chat(pool).key_index == 1
    st = pool.status()
    assert st["reserved"] is None and st["order"] == [1, 2, 3] and st["reserved_invalid"] is True


# ------------------------------------------------------------------ settings

def test_settings_read_groq_api_keys_first_then_groq_api_key():
    s = Settings(_env_file=None, groq_api_keys=f" {KEYS[0]} , {KEYS[1]},,", groq_api_key=KEYS[2])
    assert s.groq_keys == KEYS[:2] and s.groq_key_count == 2
    s = Settings(_env_file=None, groq_api_keys="", groq_api_key=KEYS[2])
    assert s.groq_keys == [KEYS[2]] and s.groq_key_count == 1
    assert Settings(_env_file=None, groq_api_keys="", groq_api_key="").groq_key_count == 0
    assert Settings(_env_file=None, groq_demo_key_index="3").groq_demo_index == 3
    assert Settings(_env_file=None, groq_demo_key_index="").groq_demo_index is None
    assert Settings(_env_file=None, groq_demo_key_index="x").groq_demo_index is None


# ------------------------------------------------------------------ one pool for chat and STT

@pytest.fixture
def shared(monkeypatch):
    groq = Groq(KEYS[:3])
    monkeypatch.setattr(settings, "groq_api_keys", ",".join(KEYS[:3]))
    monkeypatch.setattr(settings, "groq_model", "m")
    monkeypatch.setattr(settings, "stt_provider", "groq_whisper")
    monkeypatch.setattr(status, "http_probe", lambda url: (True, None))  # /health probes Groq: answered offline
    monkeypatch.setattr(settings, "secure_mode", False)
    monkeypatch.setattr(keypool, "_make_client", groq.factory)
    keypool.reset_pool()
    return groq


def test_chat_and_stt_share_one_pool(shared, monkeypatch):
    monkeypatch.setattr(voice, "transcribe_local", lambda a, l: pytest.fail("local whisper must not run"))
    shared.behaviour[1] = lambda req: _429_day()
    p = groq_provider()
    assert p.pool is keypool.get_pool()
    assert p.complete("sys", "{}", timeout=8).key_index == 2
    shared.behaviour[2] = lambda req: httpx2.Response(200, json={"text": "نحب كريدي", "language": "arabic"})
    r = voice.transcribe(AUDIO, "tn")
    assert r["stt_path"] == "groq_whisper" and r["text"] == "نحب كريدي"
    assert shared.calls == [1, 2, 2]  # key 1, out for the day after the chat, is not tried by the STT
    assert {"key": 2, "provider": "groq-stt", "tokens": 0} in list(keypool.get_pool().journal)


def test_stt_all_keys_exhausted_falls_back_to_local(shared, monkeypatch):
    monkeypatch.setattr(voice, "transcribe_local", lambda a, l: ("نحب كريدي", l, 0.9))
    for i in (1, 2, 3):
        shared.behaviour[i] = lambda req: _429_day()
    r = voice.transcribe(AUDIO, "tn")
    assert r["stt_path"] == "faster_whisper" and r["fallback_reason"] == "all_keys_exhausted"


def test_secure_mode_never_touches_the_pool(shared, monkeypatch):
    monkeypatch.setattr(voice, "transcribe_local", lambda a, l: ("نحب كريدي", l, 0.9))
    monkeypatch.setattr(settings, "force_provider", "")
    monkeypatch.setattr(keypool, "get_pool", lambda: pytest.fail("pool touched in secure mode"))
    assert voice.transcribe(AUDIO, "tn", secure=True)["stt_path"] == "faster_whisper"
    assert pipeline.chain(secure=True) == []
    monkeypatch.setattr(settings, "secure_mode", True)
    assert pipeline.chain() == [] and voice.stt_path() == "faster_whisper"
    assert keypool.health() == {"count": 3, "used": False}
    assert shared.calls == []


class FakeLocal:
    name, model = "local", "fake-local"

    def __init__(self):
        self.calls = 0

    def complete(self, system, user, timeout):
        self.calls += 1
        raise ProviderError("transport", "local model down")


def test_all_keys_exhausted_moves_to_local_then_template_and_answers_200(shared, monkeypatch):
    """Phase 5's local provider does not exist yet: a fake one stands in its place in the chain."""
    for i in (1, 2, 3):
        shared.behaviour[i] = lambda req: _429_day()
    monkeypatch.setattr(settings, "force_provider", "")
    monkeypatch.setattr(settings, "show_fictitious", True)
    real_chain, local = pipeline.chain, FakeLocal()
    monkeypatch.setattr(pipeline, "chain", lambda secure=False: real_chain(secure) + [local])
    before = METRICS.snapshot()["rejected"]["all_keys_exhausted"]
    r = TestClient(app).post("/assistant/chat", json={"message": "Je cherche une assurance santé à Kairouan, je suis agricultrice, mes revenus sont saisonniers"})
    assert r.status_code == 200
    body = r.json()
    assert body["provider"] == "template" and body["offer_ids"] == ["pr-mae-sahtek"]
    assert shared.calls == [1, 2, 3] and local.calls >= 1
    assert METRICS.snapshot()["rejected"]["all_keys_exhausted"] == before + 1


def test_health_reports_keys_by_index(shared):
    shared.behaviour[1] = lambda req: _429_day()
    shared.behaviour[2] = lambda req: _429_minute("30")
    assert groq_provider().complete("sys", "{}", timeout=8).key_index == 3
    h = TestClient(app).get("/health").json()["groq_keys"]
    assert h["count"] == 3 and h["reserved"] is None
    assert [(k["index"], k["state"], k["ok_calls"]) for k in h["keys"]] == [
        (1, "day_exhausted", 0), (2, "minute_limited", 0), (3, "available", 1)]


# ------------------------------------------------------------------ a key value never leaves keypool.py

def test_no_key_value_in_logs_status_journal_health_or_usage_log(shared, monkeypatch, caplog, tmp_path):
    caplog.set_level(logging.DEBUG)  # everything, the SDK's and httpx's debug lines included
    monkeypatch.setattr(settings, "force_provider", "")
    monkeypatch.setattr(settings, "show_fictitious", True)
    monkeypatch.setattr(generation, "validate", lambda *a, **k: None)
    shared.behaviour[1] = lambda req: _429_day()
    shared.behaviour[2] = lambda req: httpx2.Response(401, json={"error": {"message": "Invalid API Key"}})
    shared.behaviour[3] = lambda req: _429_minute("5")
    client = TestClient(app)
    client.post("/assistant/chat", json={"message": "Je cherche une assurance santé à Kairouan, je suis agricultrice, mes revenus sont saisonniers"})
    shared.behaviour[3] = lambda req: httpx2.Response(200, json={"text": "x", "language": "arabic"})
    monkeypatch.setattr(voice, "transcribe_local", lambda a, l: ("x", l, 0.9))
    client.post("/api/voice/stt", files={"audio": ("q.webm", AUDIO, "audio/webm")}, data={"lang": "tn"})
    pool = keypool.get_pool()
    surfaces = {
        "logs": caplog.text,
        "repr(pool)": repr(pool) + repr(pool.keys) + str(pool.keys[0]),
        "status": json.dumps(pool.status()),
        "journal": json.dumps(list(pool.journal), default=str),
        "health": client.get("/health").text,
        "usage_log": settings.usage_log_file.read_text(encoding="utf-8") if settings.usage_log_file.exists() else "",
        "repr(settings)": repr(settings) + str(settings),
    }
    assert any(j.get("error") == "429 day" for j in pool.journal)  # the scenario really ran
    for name, text in surfaces.items():
        for k in KEYS:
            assert k not in text, f"a key value leaked into {name}"
            assert k[4:] not in text, f"part of a key value leaked into {name}"
