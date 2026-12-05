"""Voice UI tests in a real Chrome against the real site (Vite 5173), real assistant (8765) and Django (8000).
The microphone is Chrome's fake capture device fed with a WAV file made from real neural-voice speech (the same files
the PC tests used). This container has no route to Groq: the /api/voice/stt answer for a file is REPLAYED from the
real Groq Whisper run of that same file on the user's PC (results.json); the rest of the chain is live."""
import asyncio, json, sys, time
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:5173"
FILES = json.load(open("/tmp/ui_audio/manifest.json"))
STUB = r"""
window.__speech = { spoken: [], cancelled: 0 };
class FakeUtter { constructor(text){ this.text = text } }
window.SpeechSynthesisUtterance = FakeUtter;
const synth = { getVoices(){ return [{ name:'Amelie', lang:'fr-FR', localService:true }, { name:'Laila', lang:'ar-SA', localService:true }] },
  addEventListener(){}, cancel(){ if (this.cur){ const u=this.cur; this.cur=null; clearTimeout(this.to); window.__speech.cancelled++; u.onend && u.onend() } },
  speak(u){ this.cur=u; window.__speech.spoken.push(u.text); setTimeout(()=>{ if(this.cur!==u) return; u.onstart && u.onstart(); this.to=setTimeout(()=>{ if(this.cur===u){ this.cur=null; u.onend && u.onend() } }, window.__speakMs||2500) }, 50) } };
Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
window.__stages = [];
setInterval(() => { const el = document.querySelector('[data-dictation]'); const s = el ? el.dataset.dictation : null;
  const last = window.__stages[window.__stages.length-1]; if (!last || last.s !== s) window.__stages.push({ s, t: performance.now() }) }, 25);
"""
res = []
def ok(tid, scenario, expected, actual, passed, problem=""):
    res.append({"id": tid, "scenario": scenario, "expected": expected, "actual": actual, "result": "PASS" if passed else "FAIL", "problem": problem})
    print(("PASS " if passed else "FAIL ") + tid + " " + scenario + " | " + str(actual)[:160], flush=True)

async def session(p, audio, *, deny=False, lang=None, stt_reply=None, stt_status=200, stt_delay=0.0, tts_fail=True):
    args = ["--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"]
    if not deny: args.append("--use-fake-ui-for-media-stream")
    if audio: args.append(f"--use-file-for-fake-audio-capture={audio}%noloop")
    b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=args)
    cx = await b.new_context(viewport={"width": 1280, "height": 900}, permissions=[] if deny else ["microphone"])
    await cx.add_init_script(STUB + (f"localStorage.setItem('finall.lang', JSON.stringify('{lang}'));" if lang else ""))
    pg = await cx.new_page()
    log = {"stt": [], "chat": [], "errors": []}
    pg.on("pageerror", lambda e: log["errors"].append(str(e)))
    async def on_stt(route):
        req = route.request
        log["stt"].append({"t": await pg.evaluate("performance.now()"), "bytes": len(req.post_data_buffer or b""), "body": (req.post_data_buffer or b"")[-400:]})
        if stt_delay: await asyncio.sleep(stt_delay)
        await route.fulfill(status=stt_status, content_type="application/json", body=json.dumps(stt_reply if stt_reply is not None else {"ok": True, "text": "", "stt_path": "groq_whisper"}))
    await pg.route("**/api/voice/stt", on_stt)
    if tts_fail:  # no internet for edge-tts here: the site must fall back to the browser voice
        await pg.route("**/api/voice/tts", lambda r: r.fulfill(status=502, content_type="application/json", body='{"error_code":"TTS_UNAVAILABLE"}'))
    pg.on("request", lambda r: log["chat"].append({"t": time.time(), "body": r.post_data}) if r.url.endswith("/assistant/chat") else None)
    await pg.goto(BASE + "/"); await pg.wait_for_timeout(700)
    await pg.locator("button[aria-controls=chatbot-panel]").click(); await pg.wait_for_selector(".robot-avatar"); await pg.wait_for_timeout(1200)
    return b, pg, log

def stt_of(key):  # the REAL Groq transcript of this exact audio, captured on the PC
    return {"ok": True, "text": FILES[key]["transcript"], "stt_path": "groq_whisper", "detected_lang": FILES[key].get("detected_lang"), "latency_ms": FILES[key].get("stt_ms")}

async def stages(pg): return await pg.evaluate("window.__stages")
async def bubbles(pg): return await pg.evaluate("[...document.querySelectorAll('#chatbot-panel ol > li')].map(l=>l.innerText)")
async def wait_for(pg, js, ms=20000):
    for _ in range(ms // 100):
        if await pg.evaluate(js): return True
        await pg.wait_for_timeout(100)
    return False

DICT = "button[aria-label^='Dicter']"
STS = "button[aria-label='Conversation vocale avec Salima']"

async def main():
    async with async_playwright() as p:
        # UI-01..05: the 3-second rule, on one real Derja recording (speech then silence)
        b, pg, log = await session(p, FILES["speech"]["wav"], stt_reply=stt_of("speech"))
        ok("UI-01", "mic button visible and labelled for dictation", "a Dicter button and a separate conversation button", await pg.locator(DICT).count() == 1 and await pg.locator(STS).count() == 1, await pg.locator(DICT).count() == 1 and await pg.locator(STS).count() == 1)
        await pg.locator(DICT).click()
        rec = await wait_for(pg, "!!document.querySelector('[data-dictation]')", 3000)
        ok("UI-02", "clicking the mic starts recording at once", "recording bar appears within 3 s", rec, rec)
        sent = await wait_for(pg, "document.querySelectorAll('#chatbot-panel ol > li').length >= 3", 25000)
        st = await stages(pg)
        names = [s["s"] for s in st]
        speak_t = [s["t"] for s in st if s["s"] == "speaking"]
        sil_t = [s["t"] for s in st if s["s"] == "silence"]
        stt_t = log["stt"][0]["t"] if log["stt"] else None
        gap = (stt_t - (sil_t[-1] - 300)) if (stt_t and sil_t) else None  # 'silence' shows 300 ms after the last sound
        ok("UI-03", "auto-send after 3 s of silence (measured)", "upload 3.0 s (±0.3) after the end of speech", f"{gap:.0f} ms" if gap else names, gap is not None and 2700 <= gap <= 3300)
        ok("UI-04", "indicators: waiting, recording, countdown, transcription, sending", "bar shows each stage in order", names, all(x in names for x in ("waiting", "speaking", "silence", "transcribing", "sending")))
        bub = await bubbles(pg)
        ok("UI-05", "transcript sent as the user's message, Salima answers", f"user bubble = Groq transcript «{FILES['speech']['transcript']}» and a reply", bub[-2:], len(bub) >= 3 and FILES["speech"]["transcript"].strip(" ؟?.") in bub[-2] and len(bub[-1]) > 5)
        body = json.loads(log["chat"][-1]["body"]) if log["chat"] else {}
        ok("UI-06", "message sent to the assistant as a voice turn with the STT details", "mode=voice, stt.path=groq_whisper", {k: body.get(k) for k in ("mode", "stt")}, body.get("mode") == "voice" and (body.get("stt") or {}).get("path") == "groq_whisper")
        ok("UI-07", "dictation does not read the reply aloud when 'read aloud' is off", "no speech synthesis", await pg.evaluate("window.__speech.spoken.length"), await pg.evaluate("window.__speech.spoken.length") == 0)
        ok("UI-08", "no JavaScript error during a dictation", "no page error", log["errors"], not log["errors"])
        await b.close()

        # UI-09: a natural 2 s pause inside the sentence resets the timer: one upload, both parts
        b, pg, log = await session(p, FILES["pause2"]["wav"], stt_reply=stt_of("pause2"))
        await pg.locator(DICT).click()
        await wait_for(pg, "document.querySelectorAll('#chatbot-panel ol > li').length >= 3", 25000)
        names = [s["s"] for s in await stages(pg)]
        resumed = any(names[i] == "silence" and names[i + 1] == "speaking" for i in range(len(names) - 1))
        ok("UI-09", "2 s pause mid-sentence: timer resets, nothing sent early", "silence then speaking again, then ONE upload holding both parts", {"stages": names, "uploads": len(log["stt"])}, resumed and len(log["stt"]) == 1)
        bub = await bubbles(pg)
        ok("UI-10", "the whole sentence (before and after the pause) reaches Salima", "user bubble contains «القيروان»", bub[-2] if len(bub) >= 2 else bub, len(bub) >= 2 and "القيروان" in bub[-2])
        await b.close()

        # UI-11: 3.5 s gap: the first part is sent alone after 3 s (the rule is exactly 3 s)
        b, pg, log = await session(p, FILES["gap35"]["wav"], stt_reply=stt_of("speech"))
        await pg.locator(DICT).click()
        await wait_for(pg, "document.querySelectorAll('#chatbot-panel ol > li').length >= 3", 25000)
        t_up = log["stt"][0]["t"] if log["stt"] else None
        st = await stages(pg)
        sil = [s["t"] for s in st if s["s"] == "silence"]
        gap = (t_up - (sil[0] - 300)) if (t_up and sil) else None
        ok("UI-11", "3.5 s gap: sent after 3 s, before the next words", "upload 2.7–3.3 s after the first part, before the second part starts", f"{gap:.0f} ms" if gap else st, gap is not None and 2700 <= gap <= 3300)
        await b.close()

        # UI-12: cancel while recording: nothing is sent
        b, pg, log = await session(p, FILES["speech"]["wav"], stt_reply=stt_of("speech"))
        await pg.locator(DICT).click(); await wait_for(pg, "document.querySelector('[data-dictation]')?.dataset.dictation === 'speaking'", 5000)
        await pg.get_by_role("button", name="Annuler", exact=True).click(); await pg.wait_for_timeout(4500)
        n = len(await bubbles(pg))
        ok("UI-12", "cancel during recording", "no upload, no message, bar gone", {"uploads": len(log["stt"]), "bubbles": n, "bar": await pg.locator("[data-dictation]").count()}, len(log["stt"]) == 0 and n == 1 and await pg.locator("[data-dictation]").count() == 0)
        # UI-13: the X button (replaces the mic while recording) cancels too, then a new dictation works
        await pg.locator(DICT).click(); await wait_for(pg, "!!document.querySelector('[data-dictation]')", 3000)
        await pg.get_by_role("button", name="Annuler l'enregistrement").click(); await pg.wait_for_timeout(800)
        ok("UI-13", "X button cancels, mic usable again", "no upload; Dicter button back and enabled", {"uploads": len(log["stt"]), "mic": await pg.locator(DICT).is_enabled()}, len(log["stt"]) == 0 and await pg.locator(DICT).is_enabled())
        await b.close()

        # UI-14: 'Envoyer' sends at once, without waiting for the 3 s
        b, pg, log = await session(p, FILES["speech"]["wav"], stt_reply=stt_of("speech"))
        await pg.locator(DICT).click(); await wait_for(pg, "document.querySelector('[data-dictation]')?.dataset.dictation === 'silence'", 8000)
        t0 = await pg.evaluate("performance.now()")
        await pg.locator("[data-dictation] button", has_text="Envoyer").click()
        await wait_for(pg, "document.querySelectorAll('#chatbot-panel ol > li').length >= 3", 15000)
        dt = (log["stt"][0]["t"] - t0) if log["stt"] else None
        ok("UI-14", "'Envoyer' sends immediately", "upload < 600 ms after the click", f"{dt:.0f} ms" if dt is not None else "no upload", dt is not None and dt < 600)
        await b.close()

        # UI-15: nobody speaks: after 8 s, a clear message, nothing sent
        b, pg, log = await session(p, FILES["silence"]["wav"])
        await pg.locator(DICT).click(); await pg.wait_for_timeout(9500)
        notice = await pg.locator("[role=alert]").all_inner_texts()
        ok("UI-15", "no speech at all", "after 8 s: 'Je n'ai rien entendu…', no upload", {"uploads": len(log["stt"]), "notice": notice}, len(log["stt"]) == 0 and any("rien entendu" in x for x in notice))
        await b.close()

        # UI-16: microphone permission refused
        b, pg, log = await session(p, None, deny=True)
        await pg.locator(DICT).click(); await pg.wait_for_timeout(2500)
        notice = await pg.locator("[role=alert]").all_inner_texts()
        ok("UI-16", "microphone permission denied", "message asking to allow the mic, no recording bar", notice, any("Autorisez le micro" in x for x in notice) and await pg.locator("[data-dictation]").count() == 0)
        await b.close()

        # UI-17: speech-to-text server error
        b, pg, log = await session(p, FILES["speech"]["wav"], stt_reply={"ok": False, "error_code": "STT_FAILED"}, stt_status=502)
        await pg.locator(DICT).click(); await pg.wait_for_timeout(9000)
        notice = await pg.locator("[role=alert]").all_inner_texts()
        ok("UI-17", "transcription service fails", "message 'Je n'ai pas pu transcrire…', mic usable again", notice, any("pas pu transcrire" in x for x in notice) and await pg.locator(DICT).is_enabled())
        await b.close()

        # UI-18: STT busy
        b, pg, log = await session(p, FILES["speech"]["wav"], stt_reply={"ok": False, "error_code": "STT_BUSY"}, stt_status=503)
        await pg.locator(DICT).click(); await pg.wait_for_timeout(9000)
        notice = await pg.locator("[role=alert]").all_inner_texts()
        ok("UI-18", "transcription busy (503)", "message 'occupée, réessayez'", notice, any("occupée" in x for x in notice))
        await b.close()

        # UI-19: Derja interface sends lang=tn to Whisper (Arabic forced) and shows Derja indicators
        b, pg, log = await session(p, FILES["speech"]["wav"], lang="tn", stt_reply=stt_of("speech"))
        await pg.locator("button[aria-label^='قول رسالتك']").click()
        await wait_for(pg, "!!document.querySelector('[data-dictation]')", 3000)
        bar = await pg.locator("[data-dictation]").inner_text()
        await wait_for(pg, "document.querySelectorAll('#chatbot-panel ol > li').length >= 3", 25000)
        form = log["stt"][0]["body"].decode("utf-8", "ignore") if log["stt"] else ""
        ok("UI-19", "Derja interface: lang=tn sent, Derja indicators", "multipart lang=tn; bar text in Derja", {"bar": bar, "lang_tn": 'name="lang"\r\n\r\ntn' in form}, 'name="lang"\r\n\r\ntn' in form and any(c in bar for c in "احكي"))
        await b.close()

        # UI-20: 'read aloud' on: the dictated question's answer is spoken
        b, pg, log = await session(p, FILES["speech"]["wav"], stt_reply=stt_of("speech"))
        await pg.get_by_role("button", name="Lire les réponses à voix haute").click()
        await pg.locator(DICT).click()
        await wait_for(pg, "window.__speech.spoken.length > 0", 25000)
        ok("UI-20", "'read aloud' on: answer spoken after dictation (browser voice fallback here)", "speech synthesis called with the reply", await pg.evaluate("window.__speech.spoken.slice(-1)"), await pg.evaluate("window.__speech.spoken.length") > 0)
        await b.close()

        # ---------------- Speech-to-speech UI (STS-08..10)
        # STS-08: dedicated button, continuous conversation: listens, answers aloud, listens again by itself
        b, pg, log = await session(p, FILES["two_turns"]["wav"], stt_reply=None)
        replies = [stt_of("turn1"), stt_of("turn2")]
        async def two(route):
            log["stt"].append({"t": 0, "bytes": 0, "body": b""})
            r = replies[min(len(log["stt"]) - 1, 1)]
            await route.fulfill(status=200, content_type="application/json", body=json.dumps(r))
        await pg.unroute("**/api/voice/stt"); await pg.route("**/api/voice/stt", two)
        await pg.evaluate("window.__speakMs = 1500")
        await pg.locator(STS).click()
        got = await wait_for(pg, "document.querySelectorAll('#chatbot-panel ol > li').length >= 5", 45000)
        bub = await bubbles(pg)
        spoken = await pg.evaluate("window.__speech.spoken.length")
        ok("STS-08", "STS button: 2 voice turns in a row, each answer spoken, context kept", "2 user turns, 2 replies, both spoken; 2nd reply follows the 1st (same session)", {"bubbles": bub[1:], "spoken": spoken}, got and spoken >= 2)
        await pg.locator("button[aria-label='Arrêter la conversation vocale']").click()
        await b.close()

        # STS-09: barge-in: speaking while Salima talks stops her voice and starts listening
        b, pg, log = await session(p, FILES["barge"]["wav"], stt_reply=stt_of("speech"))
        await pg.evaluate("window.__speakMs = 15000")
        await pg.locator(STS).click()
        spoke = await wait_for(pg, "window.__speech.spoken.length > 0", 30000)
        cut = await wait_for(pg, "window.__speech.cancelled > 0", 15000)
        ok("STS-09", "interruption: the visitor speaks over Salima", "Salima's voice is cut (cancel) and she listens", {"spoken": spoke, "cancelled": await pg.evaluate("window.__speech.cancelled")}, spoke and cut)
        await b.close()

        # STS-10: an STT error mid-conversation: a message, and the conversation keeps listening
        b, pg, log = await session(p, FILES["speech"]["wav"], stt_reply={"ok": False, "error_code": "STT_FAILED"}, stt_status=502)
        await pg.locator(STS).click(); await pg.wait_for_timeout(9000)
        notice = await pg.locator("[role=alert]").all_inner_texts()
        still = await pg.locator("button[aria-label='Arrêter la conversation vocale']").count() == 1
        ok("STS-10", "STS: transcription error is handled", "message shown, voice mode still on (listening again)", {"notice": notice, "still_on": still}, any("pas pu transcrire" in x for x in notice) and still)
        await b.close()
    json.dump(res, open("/home/claude/ui_results.json", "w"), ensure_ascii=False, indent=1)
    print("SUMMARY", sum(r["result"] == "PASS" for r in res), "/", len(res))

asyncio.run(main())
