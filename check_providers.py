"""Live check of the three model layers + Groq Whisper. Never prints a key value.

    .\.venv\Scripts\python.exe check_providers.py            # ollama + groq (free)
    .\.venv\Scripts\python.exe check_providers.py --claude   # also Claude (COSTS a few cents)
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


def main():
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
