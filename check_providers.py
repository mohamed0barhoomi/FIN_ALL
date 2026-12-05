r"""Live check of the three model layers + Groq Whisper. Never prints a key value.

    .\.venv\Scripts\python.exe check_providers.py            # ollama + groq (free)
    .\.venv\Scripts\python.exe check_providers.py --claude   # also Claude (COSTS a few cents)
    .\.venv\Scripts\python.exe check_providers.py --preflight  # is the setup sound? calls NO model
"""
import io
import struct
import sys
import time
import wave

OK, BAD, SKIP = "PASS", "FAIL", "skip"
rows = []


def row(layer, verdict, detail):
    rows.append((layer, verdict, detail))
    print(f"  {verdict:4}  {layer:<16} {detail}")


def say(title):
    print(f"\n--- {title}")


def silent_wav(seconds=1.0, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<h", 0) * int(rate * seconds))
    return buf.getvalue()


def try_provider(layer, provider, timeout):
    if provider is None:
        row(layer, SKIP, "not configured (no key or no model in .env)")
        return
    from assistant.providers.base import ProviderError
    t0 = time.perf_counter()
    try:
        c = provider.complete("Answer with one word only.", "Say: ok", timeout)
    except ProviderError as e:
        row(layer, BAD, f"{provider.model}: {e.reason} — {str(e)[:90]}")
        return
    except Exception as e:
        row(layer, BAD, f"{provider.model}: {type(e).__name__} — {str(e)[:90]}")
        return
    ms = (time.perf_counter() - t0) * 1000
    txt = (c.text or "").strip().replace("\n", " ")[:40]
    if not txt:
        row(layer, BAD, f"{provider.model}: empty reply in {ms:.0f} ms")
        return
    row(layer, OK, f"{provider.model}: {ms:.0f} ms, {c.prompt_tokens}+{c.completion_tokens} tok, {txt!r}")


# ------------------------------------------------------------------ --preflight: is this setup sound? (no model)

ASSISTANT_PORT = 8000  # where the backend listens today (frontend/vite.config.js); stage 5 moves it to 8765


def _port_state(port):
    """"free", "assistant" (our own backend answers /health there) or "other"."""
    import json
    import socket
    import urllib.request
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        if s.connect_ex(("127.0.0.1", port)) != 0:
            return "free"
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
            body = json.loads(r.read().decode("utf-8"))
        return "assistant" if isinstance(body, dict) and "finall_api" in body else "other"
    except Exception:
        return "other"


def preflight():
    """Everything the assistant needs, checked WITHOUT calling any model and without printing any secret."""
    from assistant.settings import PROJECT_ROOT, settings

    say("configuration (.env)")
    env = PROJECT_ROOT / ".env"
    row(".env", OK if env.is_file() else BAD, "present" if env.is_file() else
        "missing: copy .env.example to .env (the bot still runs on its template without it)")
    layers = []
    if settings.groq_key_count and settings.groq_model:
        layers.append(f"groq ({settings.groq_key_count} key(s))")
    if settings.ollama_model:
        layers.append("ollama")
    if settings.anthropic_api_key:
        layers.append("claude key set (used only when LLM_MODE=prod)")
    row("model layers", OK if layers else SKIP, ", ".join(layers) if layers else
        "none configured: every reply comes from the template (works, no model)")

    say("language data")
    from assistant import lexicons
    for name, r in lexicons.check().items():
        row(name, OK if r["status"] == "ok" else BAD,
            f"{r['entries']} entries at {r['path']}" if r["status"] == "ok" else f"{r['reason']} at {r['path']}")
    from assistant.knowledge.store import fiches_report
    rep = fiches_report()["notions"]
    row("notion fiches", BAD if rep["rejetees"] else OK,
        f"{rep['chargees']} loaded, {rep['rejetees']} rejected" + (
            ": " + ", ".join(f"{x['id']} ({x['reason'][:60]})" for x in rep["rejets"]) if rep["rejetees"] else ""))

    say("FinAll platform API")
    from assistant.finall import client
    r = client.get_reference_values()
    if r.ok and r.source == "live":
        row("platform", OK, f"answers at {settings.finall_api_base}")
    else:
        row("platform", BAD, f"not reachable at {settings.finall_api_base} ({(r.error or {}).get('message')}): "
                             "products come only from the offline copy below")
    snap = client.snapshot_info()
    for tool, label in (("recommend_segment", "offline products"), ("find_agencies", "offline agencies")):
        t = snap["per_tool"].get(tool, {})
        n = t.get("cache", 0) + t.get("seed", 0)
        detail = (f"cache {t.get('cache', 0)} (oldest {t.get('cache_oldest')}), "
                  f"seed {t.get('seed', 0)} (oldest {t.get('seed_oldest')})")
        row(label, OK if n else BAD, detail if n else
            "none: with the platform down there is nothing to show. Run `python capture_seed.py` next to the "
            "platform, then commit data/seed/")

    say("port")
    state = _port_state(ASSISTANT_PORT)
    row(f"port {ASSISTANT_PORT}", OK if state in ("free", "assistant") else BAD, {
        "free": "free for the assistant",
        "assistant": "the assistant is already running there",
        "other": "taken by another program (the platform's Django uses 8000 too): the assistant cannot start "
                 "there; stage 5 moves it to 8765"}[state])

    bad = [x for x in rows if x[1] == BAD]
    print(f"\n==== preflight: {len(bad)} failing, {sum(1 for x in rows if x[1] == OK)} passing, "
          f"{sum(1 for x in rows if x[1] == SKIP)} skipped (no model was called)")
    for layer, _, detail in bad:
        print(f"  FAIL {layer}: {detail}")
    return 1 if bad else 0


def main():
    if "--preflight" in sys.argv:
        return preflight()
    want_claude = "--claude" in sys.argv
    from assistant.settings import settings

    say("configuration")
    print(f"  LLM_MODE={settings.llm_mode}  SECURE_MODE={settings.secure_mode}  "
          f"FORCE_PROVIDER={settings.force_provider or '(none)'}  MODEL_STYLES={settings.model_styles}")
    print(f"  groq keys: {settings.groq_key_count}   GROQ_MODEL={settings.groq_model or '(empty)'}   "
          f"demo_index={settings.groq_demo_key_index or '(none)'}")
    print(f"  OLLAMA_BASE_URL={settings.ollama_base_url}   OLLAMA_MODEL={settings.ollama_model or '(empty)'}")
    print(f"  STT_PROVIDER={settings.stt_provider}   GROQ_STT_MODEL={settings.groq_stt_model}   "
          f"CLAUDE_MODEL={settings.claude_model}   anthropic key set: {bool(settings.anthropic_api_key)}")

    from assistant.pipeline import chain_names
    print(f"  chain now: {' -> '.join(chain_names())} -> template")
    print(f"  chain secure: {' -> '.join(chain_names(secure=True))} -> template")

    say("ollama (local fallback + secure mode)")
    from assistant.providers.ollama import ollama_provider
    try_provider("ollama", ollama_provider(), settings.local_model_timeout_seconds)

    say("groq chat")
    from assistant.providers.openai_compat import groq_provider
    try_provider("groq", groq_provider(), settings.model_timeout_seconds)

    say("groq whisper (speech to text)")
    keys = settings.groq_keys
    if not keys:
        row("groq-whisper", SKIP, "no key in .env")
    else:
        import httpx
        t0 = time.perf_counter()
        try:
            r = httpx.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {keys[0]}"},
                files={"file": ("probe.wav", silent_wav(), "audio/wav")},
                data={"model": settings.groq_stt_model, "language": "ar"},
                timeout=settings.stt_timeout_seconds,
            )
            ms = (time.perf_counter() - t0) * 1000
            if r.status_code == 200:
                row("groq-whisper", OK, f"{settings.groq_stt_model}: 200 in {ms:.0f} ms (silent clip)")
            else:
                row("groq-whisper", BAD, f"HTTP {r.status_code}: {r.text[:120]}")
        except Exception as e:
            row("groq-whisper", BAD, f"{type(e).__name__} — {str(e)[:100]}")

    say("claude")
    if not want_claude:
        row("claude", SKIP, "pass --claude to test it (spends paid tokens)")
    else:
        import assistant.settings as S
        try:
            forced = S.Settings(llm_mode="prod")
        except Exception as e:
            forced = None
            row("claude", BAD, f"could not load prod settings: {type(e).__name__} {e}")
        if forced is not None:
            if not forced.anthropic_api_key:
                row("claude", SKIP, "ANTHROPIC_API_KEY empty in .env")
            else:
                from assistant.providers.claude import _claude
                try_provider("claude", _claude(forced.anthropic_api_key, forced.claude_model),
                             forced.model_timeout_seconds)

    say("keypool state")
    try:
        from assistant.providers.keypool import health
        print(f"  {health()}")
    except Exception as e:
        print(f"  unavailable: {type(e).__name__} {e}")

    say("layers as /health reports them")
    try:
        from assistant.providers.status import layers
        print(f"  {layers()}")
    except Exception as e:
        print(f"  unavailable: {type(e).__name__} {e}")

    bad = [r for r in rows if r[1] == BAD]
    print(f"\n==== {len(bad)} failing, {sum(1 for r in rows if r[1]==OK)} passing, "
          f"{sum(1 for r in rows if r[1]==SKIP)} skipped")
    for layer, _, detail in bad:
        print(f"  FAIL {layer}: {detail}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
