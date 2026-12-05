"""Real voice tests on this PC, against the running assistant (port 8765): Groq Whisper STT, Salima's understanding,
and the speech-to-speech chain (STT -> /assistant/chat -> TTS). Speech is generated with Microsoft neural voices
(edge-tts, several Tunisian and Maghreb accents), then changed for real: speed, background noise, pauses.
Nothing is simulated: every transcript and reply below comes from the live services. Writes voice_tests/results.json."""
import asyncio
import io
import json
import re
import sys
import time
import unicodedata
import uuid
import wave
from pathlib import Path

import av
import edge_tts
import httpx
import numpy as np

ROOT = Path(__file__).resolve().parent / "voice_tests"
AUDIO = ROOT / "audio"
AUDIO.mkdir(parents=True, exist_ok=True)
API = "http://127.0.0.1:8765"
SR = 16000
RNG = np.random.default_rng(7)

V = {"hedi": "ar-TN-HediNeural", "reem": "ar-TN-ReemNeural", "dz": "ar-DZ-IsmaelNeural", "ma": "ar-MA-MounaNeural",
     "ly": "ar-LY-OmarNeural", "sa": "ar-SA-HamedNeural", "fr": "fr-FR-DeniseNeural", "frm": "fr-FR-HenriNeural",
     "be": "fr-BE-CharlineNeural", "en": "en-US-JennyNeural", "gb": "en-GB-RyanNeural"}

# id: (text, keys [each a list of accepted forms], expected route)
P = {
    "D1": ("نحب تأمين صحة", [["تأمين", "تامين", "تأمين", "assurance"], ["صحة", "صحه", "الصحة", "sante"]], "cat_ok"),
    "D2": ("شنوة فما من عروض؟", [["شنوة", "شنوه", "شنو", "شنية"], ["عروض", "العروض"]], "ask_cat"),
    "D3": ("قداش نجم ناخو كريدي؟", [["قداش", "قداه", "قدّاش", "قدش"], ["كريدي", "كريديت", "credit", "قرض"]], "credit_out"),
    "D4": ("ما عنديش برشا فلوس", [["عنديش", "عندش"], ["برشا", "برشه"], ["فلوس"]], "budget"),
    "D5": ("شنوة تنصحني؟", [["تنصحني", "تنصحنى", "تنصح"]], "ask_cat"),
    "D6": ("نحب حاجة على قد البودجي متاعي", [["حاجة", "حاجه"], ["قد"], ["البودجي", "بودجي", "البودجيت", "budget", "الميزانية"]], "budget"),
    "D7": ("نحب نأمن الكرهبة متاعي", [["نأمن", "نامن", "نآمن", "نأمّن", "تأمين"], ["الكرهبة", "الكرهبه", "كرهبة", "كرهبتي"]], "cat_ok"),
    "D8": ("أنا فلاحة في القيروان ودخلي بالموسم", [["فلاحة", "فلاحه", "فلاّحة"], ["القيروان"], ["موسم", "بالموسم", "الموسم"]], "understood"),
    "D9": ("عسلامة سليمة", [["عسلامة", "عسلامه", "السلامة", "سلامة", "عالسلامة", "السلام"]], "greet"),
    "D10": ("يعيشك برشا", [["يعيشك", "يعيشيك"]], "thanks"),
    "D11": ("نحب نحمي داري من الحريق", [["نحمي", "نحمى"], ["داري", "الدار", "دار"], ["الحريق", "حريق", "الحرايق"]], "cat_ok"),
    "D12": ("عندي حانوت صغير في صفاقس ونحب نأمنو", [["حانوت", "حانوتة"], ["صفاقس"]], "understood"),
    "M1": ("نحب assurance santé في سوسة", [["assurance", "اسورانس", "أسورانس", "تأمين"], ["sante", "santé", "صونتي", "سانتي", "صحة"], ["سوسة", "سوسه", "sousse"]], "cat_ok"),
    "M2": ("عندي voiture ونحب assurance tous risques", [["voiture", "فواتير", "فواتور", "فوتور", "كرهبة"], ["assurance", "اسورانس", "أسورانس", "تأمين"]], "cat_ok"),
    "M3": ("I want تأمين صحة للعايلة", [["want", "وانت"], ["تأمين", "تامين"], ["صحة", "صحه"]], "cat_ok"),
    "M4": ("Bonjour سليمة، نحب نعرف شنوة الميكرو تأمين", [["bonjour", "بونجور"], ["الميكرو", "ميكرو", "micro"], ["تأمين", "تامين"]], "understood"),
    "F1": ("Je cherche une assurance santé à Kairouan.", [["assurance"], ["sante", "santé"], ["kairouan"]], "cat_ok"),
    "F2": ("Quelle assurance pour ma voiture ?", [["assurance"], ["voiture"]], "cat_ok"),
    "F3": ("J'ai un petit budget.", [["petit"], ["budget"]], "budget"),
    "F4": ("Bonjour Salima.", [["bonjour"]], "greet"),
    "F5": ("Que me conseillez-vous ?", [["conseillez", "conseiller", "conseille"]], "ask_cat"),
    "F6": ("Je veux assurer ma maison à Sfax.", [["assurer"], ["maison"], ["sfax"]], "cat_ok"),
    "E1": ("I need health insurance in Sousse.", [["health"], ["insurance"], ["sousse", "susa", "souss"]], "cat_ok"),
    "E2": ("What do you recommend?", [["recommend"]], "ask_cat"),
    "E3": ("I have a small budget.", [["small"], ["budget"]], "budget"),
    "E4": ("Hello Salima.", [["hello"]], "greet"),
    "E5": ("Can I insure my car?", [["insure", "insurance"], ["car"]], "cat_ok"),
    "A1": ("أريد تأمينا صحيا في القيروان", [["أريد", "اريد"], ["تأمينا", "تأمين", "تامينا"], ["صحيا", "صحي"], ["القيروان"]], "cat_ok"),
    "A2": ("ما هي العروض المتوفرة؟", [["العروض", "عروض"], ["المتوفرة", "المتوفره", "متوفرة"]], "ask_cat"),
    "A3": ("السلام عليكم", [["السلام"], ["عليكم"]], "greet"),
    "W1": ("عسلامة", [["عسلامة", "عسلامه", "السلامة", "سلامة", "عالسلامة"]], "greet"),
    "W2": ("Merci.", [["merci"]], "thanks"),
}
BABBLE = [("Il fait beau aujourd'hui, on va au marché après le travail.", "fr"), ("وين ماشي الليلة؟ نمشيو للقهوة مع الجماعة", "hedi"),
          ("The bus is late again, I will call you later.", "en")]


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub("[إأآ]", "ا", s).replace("ة", "ه").replace("ى", "ي").replace("ـ", "")
    return s


def keys_ok(text: str, keys) -> tuple[bool, list]:
    t = fold(text)
    missing = [k[0] for k in keys if not any(fold(a) in t for a in k)]
    return not missing, missing


ROUTE_MARK = {
    "ask_cat": ["t7eb t7mi", "تحب تحمي", "voulez-vous proteger", "want to protect"],
    "ask_gov": ["wileya", "ولاية", "gouvernorat", "governorate"],
    "ask_act": ["khedmtek", "خدمتك", "votre travail", "your work", "what do you do", "votre activite", "quel est votre"],
    "budget": ["budget", "البودجي"],
    "greet": ["ahla", "أهلا", "bonjour", "hello", "مرحبا"],
    "thanks": ["far7a", "فرحة", "plaisir", "welcome"],
    "credit_out": ["kridi", "الكريدي", "credit", "crédit", "قرض", "القروض"],
}
UNKNOWN = ["ma fhemtekch", "ما فهمتكش", "pas bien compris", "didn't understand", "did not understand", "kharej ekhtisasi",
           "خارج اختصاص", "sort de mon domaine", "outside my scope"]


def route_ok(route: str, reply: dict) -> bool:
    txt = fold(reply.get("reply_text", ""))
    has = lambda k: any(fold(m) in txt for m in ROUTE_MARK[k])  # noqa: E731
    unknown = any(fold(m) in txt for m in UNKNOWN)
    if route == "cat_ok":
        return not unknown and (bool(reply.get("products")) or has("ask_gov") or has("ask_act") or "dakhl" in txt or "دخل" in txt or "argent rentre" in txt or "money comes" in txt)
    if route == "understood":
        return not unknown and not has("credit_out")
    if route == "budget":
        return has("budget") and ("micro" in txt or "ميكرو" in txt)
    if route == "credit_out":
        return has("credit_out") and not unknown
    if route in ("greet", "thanks"):
        return has(route) and not unknown
    return has(route) and not unknown


async def tts(text: str, voice: str, rate: str, path: Path):
    if not path.exists():
        await edge_tts.Communicate(text, voice, rate=rate).save(str(path))


def decode(path: Path) -> np.ndarray:
    c = av.open(str(path))
    rs = av.AudioResampler(format="flt", layout="mono", rate=SR)
    out = []
    for fr in c.decode(audio=0):
        for f in rs.resample(fr):
            out.append(f.to_ndarray().reshape(-1))
    c.close()
    return np.concatenate(out).astype(np.float32)


def wav_bytes(x: np.ndarray) -> bytes:
    x = np.clip(x, -1, 1)
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())
    return b.getvalue()


def at_snr(x: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    noise = np.resize(noise, x.shape)
    ps, pn = np.mean(x ** 2), np.mean(noise ** 2) + 1e-12
    return x + noise * np.sqrt(ps / (pn * 10 ** (snr_db / 10)))


def pad(x, a=0.5, b=0.5):
    return np.concatenate([np.zeros(int(a * SR), np.float32), x, np.zeros(int(b * SR), np.float32)])


async def clip(pid: str, vk: str, rate: str = "+0%") -> np.ndarray:
    p = AUDIO / f"{pid}_{vk}_{rate.replace('%', '').replace('+', 'p').replace('-', 'm')}.mp3"
    await tts(P[pid][0], V[vk], rate, p)
    return decode(p)


def stt(x: np.ndarray, lang: str) -> dict:
    t0 = time.perf_counter()
    r = httpx.post(API + "/api/voice/stt", files={"audio": ("q.wav", wav_bytes(x), "audio/wav")},
                   data={"lang": lang, "secure": "false"}, timeout=60)
    d = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"ok": False, "status": r.status_code}
    d["_ms"] = round((time.perf_counter() - t0) * 1000)
    d["_status"] = r.status_code
    return d


def chat(text: str, sid: str | None = None) -> dict:
    t0 = time.perf_counter()
    r = httpx.post(API + "/assistant/chat", json={"message": text, "session_id": sid, "lang": "auto", "mode": "voice"}, timeout=90)
    d = r.json()
    d["_ms"] = round((time.perf_counter() - t0) * 1000)
    return d


SPOKEN_MAX = 200
MORE = {"fr": "Je vous ai mis les détails à l'écran.", "en": "The details are on your screen.",
        "ar": "التفاصيل الكل قدّامك على الشاشة.", "arabizi": "El tafasil lkol 9oddemek 3al écran."}
SRC = re.compile(r"^\s*(Source\s*:|El masdar\s*:|المصدر\s*:)")


def clean_for_speech(t: str) -> str:
    t = "\n".join(l for l in (t or "").split("\n") if not SRC.match(l))
    t = re.sub(r"\[(exemple fictif|fictitious example|mithel wahmi|مثال وهمي)\]", "", t)
    t = re.sub(r"https?://\S+", "", t)
    return re.sub(r"\s+", " ", re.sub(r"[*_#`>|\[\]]", " ", t)).strip()


def spoken_version(text: str, lang: str, script: str) -> str:
    """The site's spokenVersion() (speech.js), same rules: long answers are read up to ~150 characters."""
    if len(clean_for_speech(text)) <= SPOKEN_MAX:
        return text
    out = ""
    for line in [l for l in text.split("\n") if l.strip() and not SRC.match(l)]:
        nxt = f"{out}\n{line}" if out else line
        if len(clean_for_speech(nxt)) > 150 and out:
            break
        out = nxt
        if len(clean_for_speech(out)) > 150:
            break
    cut = clean_for_speech(out)
    if len(cut) > 170:
        end = max(cut.rfind(". ", 0, 150), cut.rfind("? ", 0, 150), cut.rfind("؟ ", 0, 150), cut.rfind(": ", 0, 150))
        cut = cut[:end + 1] if end > 50 else cut[:150] + "…"
    key = "en" if lang == "en" else "fr" if lang == "fr" else "arabizi" if script == "arabizi" else "ar" if lang in ("tn", "ar") else "fr"
    return f"{cut} {MORE[key]}"


def speak(reply: dict) -> dict:
    t0 = time.perf_counter()
    spoken = spoken_version(reply["reply_text"], reply.get("lang") or "fr", reply.get("script") or "latin")
    r = httpx.post(API + "/api/voice/tts", json={"text": spoken[:4000], "lang": reply.get("lang") or "fr",
                                                 "script": reply.get("script"), "secure": False}, timeout=60)
    ms = round((time.perf_counter() - t0) * 1000)
    if r.status_code != 200 or "audio" not in r.headers.get("content-type", ""):
        return {"ok": False, "status": r.status_code, "ms": ms}
    tmp = AUDIO / "_reply.mp3"
    tmp.write_bytes(r.content)
    dur = len(decode(tmp)) / SR
    return {"ok": dur > 0.5, "status": 200, "ms": ms, "seconds": round(dur, 1), "bytes": len(r.content)}


async def main():
    babble = None
    for i, (t, vk) in enumerate(BABBLE):
        p = AUDIO / f"babble{i}.mp3"
        await tts(t, V[vk], "+0%", p)
        b = decode(p)
        babble = b if babble is None else np.resize(babble, max(len(babble), len(b))) + np.resize(b, max(len(babble), len(b)))
    babble = babble / (np.max(np.abs(babble)) + 1e-9)

    plan = []  # (test id, description, phrase id, builder, stt lang)
    n = 0
    def add(desc, pid, build, lang="auto"):
        nonlocal n
        n += 1
        plan.append((f"STT-{n:03d}", desc, pid, build, lang))

    for pid in [f"D{i}" for i in range(1, 13)]:
        add("Derja, Tunisian male voice (Hedi), clean, site in French (lang auto)", pid, lambda pid=pid: clip(pid, "hedi"))
    for pid in [f"D{i}" for i in range(1, 13)]:
        add("Derja, Tunisian female voice (Reem), clean, site in Derja (lang tn)", pid, lambda pid=pid: clip(pid, "reem"), "tn")
    for vk, label in (("dz", "Algerian"), ("ma", "Moroccan"), ("ly", "Libyan")):
        for pid in ("D1", "D2", "D4", "D7"):
            add(f"Derja text, {label} accent voice", pid, lambda pid=pid, vk=vk: clip(pid, vk))
    for pid, vk in (("D1", "hedi"), ("D4", "hedi"), ("D7", "reem"), ("F1", "fr")):
        add("slow speech (-30%)", pid, lambda pid=pid, vk=vk: clip(pid, vk, "-30%"))
        add("fast speech (+30%)", pid, lambda pid=pid, vk=vk: clip(pid, vk, "+30%"))
    for pid, vk in (("D1", "hedi"), ("D2", "reem"), ("D4", "hedi"), ("D7", "hedi"), ("F1", "fr"), ("E1", "en")):
        add("white noise, SNR 10 dB", pid, lambda pid=pid, vk=vk: _noise(clip(pid, vk), 10))
    for pid, vk in (("D1", "hedi"), ("D4", "reem"), ("D5", "hedi"), ("F3", "fr")):
        add("café babble (3 other voices), SNR 10 dB", pid, lambda pid=pid, vk=vk: _babble(clip(pid, vk), babble, 10))
    for pid, vk in (("D1", "hedi"), ("D7", "reem")):
        add("white noise, SNR 5 dB (loud)", pid, lambda pid=pid, vk=vk: _noise(clip(pid, vk), 5))
    for pid in ("M1", "M2", "M3", "M4"):
        add("mixed Derja + French/English", pid, lambda pid=pid: clip(pid, "hedi"))
    for pid, vk, label in (("F1", "fr", "French female"), ("F1", "frm", "French male"), ("F2", "be", "Belgian French"),
                           ("F3", "fr", "French"), ("F4", "fr", "French"), ("F5", "fr", "French"), ("F6", "frm", "French male")):
        add(label, pid, lambda pid=pid, vk=vk: clip(pid, vk))
    for pid, vk, label in (("E1", "en", "US English"), ("E1", "gb", "British English"), ("E2", "en", "English"),
                           ("E3", "en", "English"), ("E4", "en", "English"), ("E5", "gb", "British English")):
        add(label, pid, lambda pid=pid, vk=vk: clip(pid, vk))
    for pid in ("A1", "A2", "A3"):
        add("Modern Standard Arabic", pid, lambda pid=pid: clip(pid, "sa"))
    add("short recording, one word (Derja)", "W1", lambda: clip("W1", "reem"), "tn")
    add("short recording, one word (French)", "W2", lambda: clip("W2", "fr"))
    add("natural pause of 2 s inside the sentence", "D1", lambda: _pause())
    add("long recording (~20 s, three sentences)", "D1", lambda: _long())
    assert n == 80, n

    results = []
    for tid, desc, pid, build, lang in plan:
        x = pad(await build())
        s = stt(x, lang)
        text = s.get("text") or ""
        kok, missing = keys_ok(text, P[pid][1])
        reply = chat(text) if text else {"reply_text": "", "_ms": 0}
        rok = route_ok(P[pid][2], reply) if text else False
        results.append({"id": tid, "scenario": desc, "phrase": P[pid][0], "stt_lang": lang, "seconds": round(len(x) / SR, 1),
                        "expected": f"keywords {[k[0] for k in P[pid][1]]}; Salima: {P[pid][2]}",
                        "transcript": text, "stt_path": s.get("stt_path"), "detected_lang": s.get("detected_lang"),
                        "stt_ms": s.get("latency_ms") or s["_ms"], "missing_keywords": missing,
                        "salima_reply": reply.get("reply_text", "")[:220], "salima_lang": reply.get("lang"),
                        "salima_provider": reply.get("provider"), "route_ok": rok,
                        "result": "PASS" if (kok and rok) else "FAIL"})
        print(tid, results[-1]["result"], text[:70], "|", reply.get("reply_text", "")[:60].replace("\n", " "), flush=True)

    # ---------------- speech-to-speech chain: voice in -> STT -> Salima -> TTS -> audio out
    sts = []
    async def chain(tid, desc, steps, expect_lang):
        sid = str(uuid.uuid4())
        rows = []
        ok = True
        for pid, vk, lang, route in steps:
            x = pad(await clip(pid, vk))
            t0 = time.perf_counter()
            s = stt(x, lang)
            text = s.get("text") or ""
            reply = chat(text, sid) if text else {"reply_text": "", "_ms": 0}
            audio = speak(reply) if text else {"ok": False}
            total = round((time.perf_counter() - t0) * 1000)
            r_ok = bool(text) and route_ok(route, reply) and audio.get("ok") and reply.get("lang") in expect_lang
            ok = ok and r_ok
            rows.append({"said": P[pid][0], "transcript": text, "reply": reply.get("reply_text", "")[:200], "reply_lang": reply.get("lang"),
                         "provider": reply.get("provider"), "stt_ms": s["_ms"], "chat_ms": reply["_ms"], "tts_ms": audio.get("ms"),
                         "audio_seconds": audio.get("seconds"), "total_ms": total, "step_ok": r_ok})
        sts.append({"id": tid, "scenario": desc, "expected": f"reply language in {expect_lang}, right route, audio plays",
                    "turns": rows, "result": "PASS" if ok else "FAIL"})
        print(tid, sts[-1]["result"], [r["total_ms"] for r in rows], flush=True)

    await chain("STS-01", "Derja voice question (Tunisian male), spoken answer", [("D1", "hedi", "auto", "cat_ok")], ("tn",))
    await chain("STS-02", "French voice question, spoken answer in French", [("F1", "fr", "auto", "cat_ok")], ("fr",))
    await chain("STS-03", "English voice question, spoken answer in English", [("E1", "en", "auto", "cat_ok")], ("en",))
    await chain("STS-04", "Standard Arabic voice question, spoken answer in Arabic", [("A1", "sa", "auto", "cat_ok")], ("ar", "tn"))
    await chain("STS-05", "Derja limited budget (Tunisian female), spoken answer", [("D4", "reem", "tn", "budget")], ("tn",))
    await chain("STS-06", "Conversation continuity: 3 voice turns in one session",
                [("D2", "hedi", "auto", "ask_cat"), ("D1", "hedi", "auto", "cat_ok"), ("D8", "hedi", "auto", "understood")], ("tn",))
    await chain("STS-07", "Derja greeting then thanks (short turns)", [("D9", "reem", "tn", "greet"), ("D10", "reem", "tn", "thanks")], ("tn",))
    (ROOT / "results.json").write_text(json.dumps({"stt": results, "sts": sts, "voices": V}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("STT PASS", sum(r["result"] == "PASS" for r in results), "/", len(results), "| STS PASS", sum(r["result"] == "PASS" for r in sts), "/", len(sts))


async def _noise_async(coro, snr):
    x = await coro
    return at_snr(x, RNG.normal(0, 1, len(x)).astype(np.float32), snr)


def _noise(coro, snr):
    return _noise_async(coro, snr)


async def _babble_async(coro, babble, snr):
    x = await coro
    return at_snr(x, babble, snr)


def _babble(coro, babble, snr):
    return _babble_async(coro, babble, snr)


async def _pause():
    p = AUDIO / "pause_part2.mp3"
    await tts("في القيروان", V["hedi"], "+0%", p)
    return np.concatenate([await clip("D1", "hedi"), np.zeros(2 * SR, np.float32), decode(p)])


async def _long():
    parts = [await clip("D9", "hedi"), await clip("D8", "hedi"), await clip("D1", "hedi"), await clip("D4", "hedi")]
    gap = np.zeros(int(0.8 * SR), np.float32)
    out = []
    for p in parts:
        out += [p, gap]
    return np.concatenate(out)


if __name__ == "__main__":
    asyncio.run(main())
