"""Measure the real model step on Groq, per reply style. Spends a few thousand free-tier tokens; not a test.

    Set-Location 'D:\\Hackathon\\Hackathon 3 FinAll'
    .\\.venv\\Scripts\\python.exe -m assistant.measure_groq            # 2 rounds
    .\\.venv\\Scripts\\python.exe -m assistant.measure_groq --rounds 3

Plays the same three requests (a notion, a credit, an insurance) in fr, en, Derja in Arabic script and Arabizi
through the real pipeline, then prints, per style, how many replies the validator accepted and why the others
were rejected (each rejection's detail is logged as it happens). Write the result in STATE.md. If a style keeps
failing, take it out of MODEL_STYLES in .env (it then always gets the template): a measured result, not a defect.
The validator is never loosened to make a style pass.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time

from assistant import pipeline
from assistant.metrics import METRICS
from assistant.pipeline import ChatRequest
from assistant.settings import settings

PROBES = {
    "fr": ["Qu'est-ce qu'un microcrédit ?", "Je voudrais un crédit de 3000 DT",
           "Je suis artisan, je cherche une assurance santé"],
    "en": ["What is a microcredit?", "I need a loan of 3000 dinars", "I am an artisan looking for health insurance"],
    "ar": ["شنوة هو الكريدي؟", "نحب كريدي 3000 دينار", "أنا حرفي نحب تأمين صحة"],
    "arabizi": ["chnowa el kridi?", "n7eb kridi 3000 dinar", "ana 7rayfi n7eb ta2min sa77a"],
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--pause", type=float, default=2.0, help="seconds between calls (free-tier tokens per minute)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="  %(levelname)s %(name)s: %(message)s")

    settings.force_provider = ""  # this run is about the model; .env may say template
    if not pipeline.chain():
        print("Groq is not configured: fill GROQ_API_KEYS (or GROQ_API_KEY) and GROQ_MODEL in .env first.")
        return 2
    print(f"model {settings.groq_model}, timeout {settings.model_timeout_seconds}s, styles {sorted(settings.model_style_set)}")
    by_style: dict[str, list[str]] = {s: [] for s in PROBES}
    for r in range(args.rounds):
        for style, messages in PROBES.items():
            for m in messages:
                t0 = time.monotonic()
                resp = pipeline.safe_turn(ChatRequest(message=m))
                by_style[style].append(resp.provider)
                print(f"[{style:7}] {resp.provider:8} {int((time.monotonic() - t0) * 1000):5} ms  {m}")
                if resp.provider != "template":
                    print("          " + resp.reply_text.splitlines()[0][:160])
                time.sleep(args.pause)
    snap = METRICS.snapshot()
    print()
    for style, providers in by_style.items():
        model = sum(1 for p in providers if p != "template")
        reasons = {k: v for k, v in snap["by_style"].get(style, {}).items() if k != "accepted"}
        print(f"{style:8} model wrote {model}/{len(providers)}   rejections: {reasons or 'none'}")
    print(METRICS.summary_line())
    return 0


if __name__ == "__main__":
    sys.exit(main())
