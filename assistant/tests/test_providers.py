"""The provider chain: Ollama (local), Claude (prod), the order per mode, the local budget, /health layers.

All offline: every provider is a stub, the real SDKs only ever see a MockTransport, and the /health probes are
replaced (conftest makes any real probe fail the test).
"""

import json
import threading
import time

import httpx2
import pytest
from fastapi.testclient import TestClient

from assistant import pipeline, runtime
from assistant.api import app
from assistant.providers import claude as claude_mod
from assistant import generation
from assistant.providers import ollama as ollama_mod
from assistant.providers import openai_compat, status
from assistant.providers.base import Completion, ProviderError
from assistant.providers.local import PooledProvider
from assistant.settings import settings

CREDIT_FR = "Je cherche une assurance santé à Kairouan, je suis agricultrice, mes revenus sont saisonniers"  # -> pr-mae-sahtek (the platform stub)
GOOD = json.dumps({"reply_text": "Sahtek de M A E est une assurance santé ouverte aux particuliers, avec 2 agences à "
                                 "Kairouan. Le tarif n'est pas publié : demandez un devis à l'agence.",
                   "offer_ids": ["pr-mae-sahtek"], "notion_ids": []}, ensure_ascii=False)


class Stub:
    """A provider that records its calls and answers GOOD, raises, or sleeps first."""

    model = "stub-model"

    def __init__(self, name, reply=GOOD, sleep=0.0, local=False):
        self.name, self.reply, self.sleep = name, reply, sleep
        if local:
            self.local = True
        self.calls, self.threads = [], []

    def complete(self, system, user, timeout):
        self.calls.append(timeout)
        self.threads.append(threading.current_thread().name)
        if self.sleep:
            time.sleep(self.sleep)
        if isinstance(self.reply, Exception):
            raise self.reply
        return Completion(text=self.reply, prompt_tokens=10, completion_tokens=10)


@pytest.fixture
def stubs(monkeypatch):
    """Every layer configured, each one a recording stub (the chain constructs only what it names)."""
    made = {}

    def factory(name, **kw):
        def make():
            made.setdefault(name, Stub(name, **kw))
            return made[name]
        return make

    def install(**per_layer):
        for name, attr in (("claude", "claude_provider"), ("groq", "groq_provider"), ("ollama", "ollama_provider")):
            monkeypatch.setattr(pipeline, attr, factory(name, **per_layer.get(name, {})))
        return made

    monkeypatch.setattr(settings, "force_provider", "")
    monkeypatch.setattr(settings, "show_fictitious", True)
    return install


def post(client, message, **extra):
    r = client.post("/assistant/chat", json={"message": message, **extra})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ the chain order (SPEC "Router")

@pytest.mark.parametrize("secure_mode, req_secure, force, mode, expected", [
    (True, False, "", "test", ["ollama"]),
    (False, True, "", "prod", ["ollama"]),
    (True, False, "groq", "prod", ["ollama"]),       # secure beats FORCE_PROVIDER
    (True, False, "template", "test", ["ollama"]),
    (False, False, "groq", "prod", ["groq"]),
    (False, False, "local", "test", ["ollama"]),
    (False, False, "claude", "prod", ["claude"]),
    (False, False, "template", "prod", []),
    (False, False, "", "test", ["groq", "ollama"]),
    (False, False, "", "prod", ["claude", "groq", "ollama"]),
])
def test_chain_order_matches_the_table(stubs, monkeypatch, secure_mode, req_secure, force, mode, expected):
    stubs()
    monkeypatch.setattr(settings, "secure_mode", secure_mode)
    monkeypatch.setattr(settings, "force_provider", force)
    monkeypatch.setattr(settings, "llm_mode", mode)
    assert [p.name for p in pipeline.chain(secure=req_secure)] == expected


# ------------------------------------------------------------------ secure mode: local only

@pytest.mark.parametrize("how", ["setting", "request"])
def test_secure_mode_calls_ollama_and_never_groq(stubs, monkeypatch, how):
    made = stubs()
    monkeypatch.setattr(settings, "llm_mode", "prod")  # every cloud layer would be in the chain otherwise
    if how == "setting":
        monkeypatch.setattr(settings, "secure_mode", True)
    body = post(TestClient(app), CREDIT_FR, secure=(how == "request"))
    assert body["provider"] == "ollama" and body["offer_ids"] == ["pr-mae-sahtek"]
    assert set(made) == {"ollama"}  # Groq and Claude were not even constructed


def test_secure_mode_with_real_factories_never_builds_a_cloud_provider(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "gsk_test_not_real")
    monkeypatch.setattr(settings, "groq_model", "some-model")
    monkeypatch.setattr(settings, "ollama_model", "qwen3:8b")
    monkeypatch.setattr(settings, "force_provider", "")
    assert [p.name for p in pipeline.chain()] == ["groq", "ollama"]
    assert [p.name for p in pipeline.chain(secure=True)] == ["ollama"]
    monkeypatch.setattr(settings, "secure_mode", True)
    assert [p.name for p in pipeline.chain()] == ["ollama"]


def test_ollama_is_none_without_a_model(monkeypatch):
    monkeypatch.setattr(settings, "ollama_model", "")
    assert ollama_mod.ollama_provider() is None
    monkeypatch.setattr(settings, "ollama_model", "qwen3:8b")
    p = ollama_mod.ollama_provider()
    assert (p.name, p.model, p.local) == ("ollama", "qwen3:8b", True)
    assert p.inner.base == "http://127.0.0.1:11434" and p.inner.keep_alive == "30m"
    assert p.inner.options["num_ctx"] == 2048 and p.inner.options["num_predict"] == 192


def test_a_stale_v1_base_url_still_reaches_the_native_api():
    assert ollama_mod.native_base("http://127.0.0.1:11434/v1") == "http://127.0.0.1:11434"
    assert ollama_mod.native_base("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"


# ------------------------------------------------------------------ Ollama native API (Dalila's five mechanisms)

def _ollama(model, handler):
    return ollama_mod.OllamaProvider("http://127.0.0.1:11434", model, num_ctx=2048, num_predict=192,
                                     keep_alive="30m", transport=httpx2.MockTransport(handler))


def _chat_reply(content, sent=None):
    def handler(request):
        if sent is not None:
            sent.append((request.url.path, json.loads(request.content)))
        return httpx2.Response(200, json={"model": "qwen3:8b", "message": {"role": "assistant", "content": content},
                                          "done": True, "prompt_eval_count": 600, "eval_count": 80})
    return handler


def test_ollama_native_chat_payload():
    sent = []
    c = _ollama("qwen3:8b", _chat_reply(GOOD, sent)).complete("SYS", "{}", timeout=5)
    path, body = sent[0]
    assert path == "/api/chat" and body["think"] is False and body["format"] == "json" and body["stream"] is False
    assert body["messages"][0]["content"] == "SYS\n/no_think" and body["messages"][1]["content"] == "{}"
    assert body["keep_alive"] == "30m" and body["options"]["num_ctx"] == 2048 and body["options"]["num_predict"] == 192
    assert "reasoning_effort" not in json.dumps(body)  # Ollama answers 400 to it
    assert (c.text, c.prompt_tokens, c.completion_tokens) == (GOOD, 600, 80)


def test_no_think_only_for_qwen3_and_never_in_the_shared_system_prompt():
    assert ollama_mod.apply_no_think_prompt("llama3", "SYS") == "SYS"
    assert ollama_mod.apply_no_think_prompt("qwen3:8b", "SYS\n/no_think") == "SYS\n/no_think"  # never twice
    _ollama("qwen3:8b", _chat_reply(GOOD)).complete(generation.system_prompt(), "{}", timeout=5)
    assert "/no_think" not in generation.system_prompt()  # what Groq gets stays byte-identical (prompt caching)


def test_thinking_only_build_goes_through_raw_generate_with_a_closed_block():
    sent = []

    def handler(request):
        sent.append((request.url.path, json.loads(request.content)))
        return httpx2.Response(200, json={"response": GOOD, "done": True, "eval_count": 70})
    c = _ollama("qwen3:4b", handler).complete("SYS", "{}", timeout=5)
    path, body = sent[0]
    assert path == "/api/generate" and body["raw"] is True
    assert body["prompt"].endswith("<|im_start|>assistant\n<think>\n\n</think>\n") and c.text == GOOD
    assert not ollama_mod.uses_raw_nothink_generate("qwen3:4b-instruct-2507")
    assert not ollama_mod.uses_raw_nothink_generate("qwen3:8b")


@pytest.mark.parametrize("raw, expected", [
    ("<think>the user wants a credit</think>" + GOOD, GOOD),
    ("the user wants a credit, so...</think>\n" + GOOD, GOOD),  # opening tag was in the template
    ("<think>\n\n</think>\n" + GOOD, GOOD),
    ("<think>let me think about the offers and", ""),  # opened, never closed: all reasoning
    ("Okay, the user wants me to present the offer.", ""),  # leaked without tags
    ("", ""),
])
def test_strip_thinking(raw, expected):
    assert ollama_mod.strip_thinking(raw) == expected


@pytest.mark.parametrize("http_status, reason", [(500, "transport"), (404, "http_error")])
def test_ollama_http_errors(http_status, reason):
    with pytest.raises(ProviderError) as e:
        _ollama("qwen3:8b", lambda r: httpx2.Response(http_status, json={"error": "x"})).complete("s", "{}", timeout=5)
    assert e.value.reason == reason


def test_ollama_down_is_a_transport_error():
    def handler(request):
        raise httpx2.ConnectError("refused", request=request)
    with pytest.raises(ProviderError) as e:
        _ollama("qwen3:8b", handler).complete("s", "{}", timeout=5)
    assert e.value.reason == "transport"


def test_a_think_block_is_stripped_before_the_validator(stubs, monkeypatch):
    sent = []
    p = _ollama("qwen3:8b", _chat_reply("<think>the user wants health insurance in Kairouan</think>\n" + GOOD, sent))
    monkeypatch.setattr(pipeline, "ollama_provider", lambda: PooledProvider(p))
    body = post(TestClient(app), CREDIT_FR, secure=True)
    assert body["provider"] == "ollama" and body["offer_ids"] == ["pr-mae-sahtek"] and "think" not in body["reply_text"]


def test_a_reply_that_is_only_chain_of_thought_falls_to_the_template(stubs, monkeypatch):
    sent = []
    p = _ollama("qwen3:8b", _chat_reply("<think>Okay, the user wants me to pick an offer. Let me", sent))
    monkeypatch.setattr(pipeline, "ollama_provider", lambda: PooledProvider(p))
    body = post(TestClient(app), CREDIT_FR, secure=True)
    assert body["provider"] == "template" and body["offer_ids"] == ["pr-mae-sahtek"]
    assert len(sent) == 1  # not retried: the same prompt would think again


# ------------------------------------------------------------------ Groq: reasoning_effort for gpt-oss only

@pytest.mark.parametrize("model, sent_effort", [("openai/gpt-oss-20b", "low"), ("qwen/qwen3-32b", None)])
def test_groq_reasoning_effort_only_for_gpt_oss(model, sent_effort):
    from openai import OpenAI
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx2.Response(200, json={
            "id": "x", "object": "chat.completion", "created": 0, "model": model,
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": GOOD}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
    p = openai_compat.OpenAICompatProvider("groq", "https://groq.invalid/openai/v1", "gsk_test_not_real", model)
    p._client = OpenAI(api_key="gsk_test_not_real", base_url="https://groq.invalid/openai/v1", max_retries=0,
                       http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
    p.complete("sys", "{}", timeout=5)
    assert seen[0].get("reasoning_effort") == sent_effort


# ------------------------------------------------------------------ fall-through and the local budget

def test_any_provider_error_moves_to_the_next_layer(stubs, monkeypatch):
    stubs(groq={"reply": ProviderError("all_keys_exhausted")})
    body = post(TestClient(app), CREDIT_FR)
    assert body["provider"] == "ollama"


def test_local_timeout_falls_to_the_template_with_a_200(stubs, monkeypatch):
    slow = Stub("ollama", sleep=1.0)
    monkeypatch.setattr(pipeline, "ollama_provider", lambda: PooledProvider(slow))
    monkeypatch.setattr(settings, "local_model_timeout_seconds", 0.3)
    t0 = time.monotonic()
    body = post(TestClient(app), CREDIT_FR, secure=True)
    assert body["provider"] == "template" and body["offer_ids"] == ["pr-mae-sahtek"]
    assert time.monotonic() - t0 < 1.5  # the turn did not wait for the model to finish
    assert slow.threads and slow.threads[0].startswith("dalila_chat")  # the call ran on runtime.CHAT_POOL
    time.sleep(0.8)  # let the stub's worker finish before the next test borrows the pool


def test_local_provider_error_falls_to_the_template(stubs, monkeypatch):
    stubs(ollama={"reply": ProviderError("timeout"), "local": True})
    body = post(TestClient(app), CREDIT_FR, secure=True)
    assert body["provider"] == "template" and body["offer_ids"] == ["pr-mae-sahtek"]


def test_cloud_gets_the_cloud_budget_and_local_what_remains(stubs, monkeypatch):
    made = stubs(groq={"reply": ProviderError("timeout")}, ollama={"local": True})
    monkeypatch.setattr(settings, "model_timeout_seconds", 8.0)
    monkeypatch.setattr(settings, "local_model_timeout_seconds", 45.0)
    post(TestClient(app), CREDIT_FR)
    assert made["groq"].calls[0] <= 8.0 and 40.0 < made["ollama"].calls[0] <= 45.0


def test_a_slow_local_turn_does_not_block_the_api(stubs, monkeypatch):
    slow = Stub("ollama", sleep=1.5)
    monkeypatch.setattr(pipeline, "ollama_provider", lambda: PooledProvider(slow))
    with TestClient(app) as client:  # one event loop shared by both requests
        t = threading.Thread(target=post, args=(client, CREDIT_FR), kwargs={"secure": True})
        t.start()
        time.sleep(0.3)
        t0 = time.monotonic()
        assert client.get("/catalogue").status_code == 200
        assert post(client, "aslema")["reply_text"]
        assert time.monotonic() - t0 < 1.0  # answered while the local model was still working
        t.join()
    assert slow.calls


def test_pooled_provider_runs_inline_outside_a_request():
    inner = Stub("ollama")
    assert PooledProvider(inner).complete("s", "{}", timeout=5).text == GOOD and inner.calls == [5]


# ------------------------------------------------------------------ Claude: prod only

def test_prod_puts_claude_first(monkeypatch):
    monkeypatch.setattr(claude_mod, "ClaudeProvider", lambda key, model: Stub("claude"))
    claude_mod._claude.cache_clear()
    monkeypatch.setattr(settings, "llm_mode", "prod")
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test-not-real")
    monkeypatch.setattr(settings, "groq_api_key", "gsk_test_not_real")
    monkeypatch.setattr(settings, "groq_model", "m")
    monkeypatch.setattr(settings, "ollama_model", "qwen3:8b")
    monkeypatch.setattr(settings, "force_provider", "")
    try:
        assert [p.name for p in pipeline.chain()] == ["claude", "groq", "ollama"]
    finally:
        claude_mod._claude.cache_clear()


def test_test_mode_never_constructs_claude(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("Claude constructed in test mode")
    monkeypatch.setattr(claude_mod, "ClaudeProvider", boom)
    claude_mod._claude.cache_clear()
    monkeypatch.setattr(settings, "llm_mode", "test")
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-leaked-into-settings")  # even then
    for force in ("", "claude"):
        monkeypatch.setattr(settings, "force_provider", force)
        assert "claude" not in [p.name for p in pipeline.chain()]
    assert claude_mod.claude_provider() is None


def test_claude_key_is_blanked_in_test_mode():
    from assistant.settings import Settings
    s = Settings(_env_file=None, llm_mode="test", anthropic_api_key="sk-ant-x")
    assert s.anthropic_api_key == ""


def _claude_with(handler):
    import anthropic  # the real SDK (slow import), driven offline
    p = claude_mod.ClaudeProvider.__new__(claude_mod.ClaudeProvider)
    p.model = "claude-test"
    p._client = anthropic.Anthropic(api_key="sk-ant-test-not-real", max_retries=0,
                                    http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
    return p


def test_claude_adapter_reads_text_and_usage_and_maps_errors():
    def handler(request):
        sent = json.loads(request.content)
        assert sent["model"] == "claude-test" and sent["system"] == "sys" and sent["messages"][0]["content"] == "{}"
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-test", "stop_reason": "end_turn",
            "content": [{"type": "text", "text": '{"reply_text":"ok"}'}],
            "usage": {"input_tokens": 11, "output_tokens": 7}})
    c = _claude_with(handler).complete("sys", "{}", timeout=5)
    assert (c.text, c.prompt_tokens, c.completion_tokens) == ('{"reply_text":"ok"}', 11, 7)
    for code, reason in ((429, "rate_limit"), (529, "transport"), (401, "http_error")):
        p = _claude_with(lambda r, code=code: httpx2.Response(code, json={"type": "error", "error": {"type": "x", "message": "x"}}))
        with pytest.raises(ProviderError) as e:
            p.complete("sys", "{}", timeout=5)
        assert e.value.reason == reason


# ------------------------------------------------------------------ /health tells the truth

def _models(*names):
    return json.dumps({"models": [{"name": n, "model": n} for n in names]}).encode()  # native GET /api/tags


def test_health_layers_live_when_reachable(monkeypatch):
    monkeypatch.setattr(settings, "force_provider", "")
    monkeypatch.setattr(settings, "ollama_model", "qwen3:8b")
    monkeypatch.setattr(settings, "groq_api_keys", "gsk_a,gsk_b")
    monkeypatch.setattr(settings, "groq_model", "m")
    monkeypatch.setattr(status, "http_probe", lambda url: (True, _models("qwen3:8b") if url.endswith("/api/tags") else None))
    h = TestClient(app).get("/health").json()
    L = h["layers"]
    assert L["template"] == {"configured": True, "live": True}
    assert L["ollama"]["live"] and L["ollama"]["model_pulled"] and L["ollama"]["timeout_seconds"] == 45.0
    assert L["groq"]["live"] and L["groq"]["key_count"] == 2 and [k["state"] for k in L["groq"]["keys"]["keys"]] == ["available"] * 2
    assert L["claude"] == {"configured": False, "model": None, "reachable": None, "used": True, "live": False}
    assert h["chain_rule"] == ["groq", "ollama", "template"] and h["providers"] == ["groq", "ollama", "template"]
    assert "gsk_a" not in json.dumps(h)


def test_health_says_the_truth_when_the_cable_is_pulled(monkeypatch):
    monkeypatch.setattr(settings, "ollama_model", "qwen3:8b")
    monkeypatch.setattr(settings, "groq_api_keys", "gsk_a")
    monkeypatch.setattr(settings, "groq_model", "m")
    monkeypatch.setattr(status, "http_probe", lambda url: (False, None) if "groq" in url else (True, _models("qwen3:8b")))
    L = TestClient(app).get("/health").json()["layers"]
    assert L["groq"]["configured"] and L["groq"]["reachable"] is False and not L["groq"]["live"]
    assert L["ollama"]["live"]  # the local layer does not need the cable


def test_health_ollama_up_but_model_not_pulled(monkeypatch):
    monkeypatch.setattr(settings, "ollama_model", "qwen3:8b")
    monkeypatch.setattr(status, "http_probe", lambda url: (True, _models()))
    L = TestClient(app).get("/health").json()["layers"]
    assert L["ollama"]["reachable"] and L["ollama"]["model_pulled"] is False and not L["ollama"]["live"]


def test_health_in_secure_mode_never_probes_the_cloud(monkeypatch):
    monkeypatch.setattr(settings, "secure_mode", True)
    monkeypatch.setattr(settings, "groq_api_keys", "gsk_a")
    monkeypatch.setattr(settings, "groq_model", "m")
    monkeypatch.setattr(settings, "ollama_model", "qwen3:8b")

    def probe(url):
        assert "groq" not in url and "anthropic" not in url
        return True, _models("qwen3:8b")
    monkeypatch.setattr(status, "http_probe", probe)
    h = TestClient(app).get("/health").json()
    assert h["layers"]["groq"]["live"] is False and h["layers"]["groq"]["used"] is False
    assert h["providers"] == ["ollama", "template"]
