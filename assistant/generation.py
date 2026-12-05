"""The model step of one turn: prompt -> provider -> parse -> validate -> reply, or None (the template answers).

Policy (agreed with the user, Phase 4):
- the prompt carries the minimum: only the fiches the code decided to show (at most 3), and per offer only
  id, nom, institution, categorie, the amount fields and the ONE summary in the visitor's script. No garanties,
  exclusions or pieces (no intent needs them yet). Arabizi gets the fiche's resume_arabizi as a style example;
- one retry, only for invalid JSON or a transport error (incl. a 5xx). A content-validation failure goes
  straight to the template: the same prompt would produce the same content. A 429 is a normal fallback,
  never retried. A timeout is not retried either: it has used the whole budget;
- settings.model_timeout_seconds bounds the whole step, the retry included;
- every call is counted and logged (metrics.py); every rejection is counted by reason.
"""

from __future__ import annotations

import json
import logging
import time
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import ValidationError

from assistant.guard.validate import Rejected, validate
from assistant.knowledge.store import Categorie, FactsPack, Need, Notion, Offre
from assistant.metrics import METRICS
from assistant.providers import template
from assistant.providers.base import ModelOutput, Provider, ProviderError
from assistant.providers.template import HINT_LABELS, Reply, Style

log = logging.getLogger("finall.generation")

MAX_PROMPT_OFFERS = 3
RETRYABLE = {"invalid_json", "transport"}
MIN_RETRY_SECONDS = 1.0  # no retry if less than this is left of the step's budget

_SUMMARY = {"fr": "resume_fr", "en": "resume_fr", "ar": "resume_derja_ar", "arabizi": "resume_arabizi"}
_AMOUNT_FIELDS = ("montant_min_dt", "montant_max_dt", "prime_dt_mois", "mensualite_min_dt",
                  "duree_min_mois", "duree_max_mois")


@lru_cache(maxsize=1)
def system_prompt() -> str:
    return (Path(__file__).parent / "prompts" / "system.md").read_text(encoding="utf-8")


def _langue(style: Style, lang: str) -> str:
    if style == "fr":
        return "français"
    if style == "en":
        return "English (the summaries are in French: write in English, do not copy French sentences)"
    if style == "arabizi":
        return "Tunisian Derja written in Latin letters and digits (Arabizi), like exemple_de_style"
    return "Tunisian Derja in Arabic script" if lang == "tn" else "simple Arabic in Arabic script"


def _offer_facts(o: Offre, style: Style) -> dict:
    d = {"id": o.id, "nom": o.nom, "institution": o.institution, "categorie": o.categorie}
    d.update({k: getattr(o, k) for k in _AMOUNT_FIELDS if getattr(o, k) is not None})
    d["resume"] = getattr(o, _SUMMARY[style])
    return d


def _notion_facts(n: Notion, style: Style) -> dict:
    return {"id": n.id, "titre": n.titre, "resume": getattr(n, _SUMMARY[style])}


def _need_facts(need: Need) -> dict:
    return {k: v for k, v in need.model_dump().items() if v is not None}


def build_prompt(pack: FactsPack, style: Style) -> tuple[str, list[Offre], list[Notion], list[float]]:
    """(user prompt, offers shown, notions shown, extra allowed numbers)."""
    extra: list[float] = []
    if pack.notions:
        offers, notions = [], list(pack.notions)
        consigne = "Explique simplement la ou les notions, à partir du résumé seulement."
    else:
        p = template.plan(pack)
        offers, notions = p.shown[:MAX_PROMPT_OFFERS], []
        if p.tie:
            extra.append(float(p.tie))
            hints = ", ".join(HINT_LABELS[style][h] for h in p.hints)
            consigne = (f"{p.tie} offres correspondent autant l'une que l'autre ; présente ces deux-là sans ordre de "
                        f"préférence, puis demande au visiteur : {hints}.")
        elif len(offers) == 2:
            consigne = "Présente ces deux offres et dis en une phrase pourquoi elles correspondent à ce que le visiteur a dit."
        else:
            consigne = "Présente cette offre et dis en une phrase pourquoi elle correspond à ce que le visiteur a dit."
    facts: dict = {"langue_reponse": _langue(style, pack.lang), "consigne": consigne, "visiteur": _need_facts(pack.need)}
    if offers:
        facts["offres"] = [_offer_facts(o, style) for o in offers]
    if notions:
        facts["notions"] = [_notion_facts(n, style) for n in notions]
    if style == "arabizi":
        first = (offers or notions)[0]
        facts["exemple_de_style"] = first.resume_arabizi
    return json.dumps(facts, ensure_ascii=False, separators=(",", ":")), offers, notions, extra


def _parse(text: str) -> ModelOutput:
    raw = (text or "").strip()
    if raw.startswith("```"):  # tolerate a fenced block
        raw = raw.strip("`").removeprefix("json").strip()
    return ModelOutput.model_validate(json.loads(raw))


def generate(provider: Provider, pack: FactsPack, style: Style, *, timeout: float,
             categorie: Optional[Categorie] = None) -> Optional[Reply]:
    """A validated model reply, or None (counted with its reason) so the template answers."""
    user, offers, notions, extra = build_prompt(pack, style)
    system = system_prompt()
    deadline = time.monotonic() + timeout
    attempt = 0
    while True:
        attempt += 1
        remaining = deadline - time.monotonic()
        t0 = time.monotonic()
        try:
            comp = provider.complete(system, user, timeout=remaining)
        except ProviderError as e:
            _record(provider, style, t0, 0, 0, e.reason)
            reason = e.reason
            log.warning("model call failed (%s): %s", provider.name, e)
        else:
            try:
                out = _parse(comp.text)
            except (json.JSONDecodeError, ValidationError, TypeError, ValueError) as e:
                _record(provider, style, t0, comp.prompt_tokens, comp.completion_tokens, "invalid_json", comp.key_index)
                reason = "invalid_json"
                log.warning("model reply is not the expected JSON (%s): %s", provider.name, str(e)[:200])
            else:
                _record(provider, style, t0, comp.prompt_tokens, comp.completion_tokens, "ok", comp.key_index)
                try:
                    validate(out, style=style, offers=offers, notions=notions, need=pack.need, extra_numbers=extra)
                except Rejected as r:
                    METRICS.reject(style, r.reason)  # content: never retried
                    log.warning("model reply rejected (%s, %s): %s", provider.name, style, r)
                    return None
                METRICS.accept(style)
                return template.compose(pack, style, out.reply_text, categorie)
        if reason in RETRYABLE and attempt == 1 and deadline - time.monotonic() >= MIN_RETRY_SECONDS:
            METRICS.retry()
            continue
        METRICS.reject(style, reason)
        return None


def _record(provider: Provider, style: str, t0: float, pt: int, ct: int, outcome: str,
            key: Optional[int] = None) -> None:
    METRICS.call(provider=provider.name, model=getattr(provider, "model", ""), prompt_tokens=pt,
                 completion_tokens=ct, latency_ms=int((time.monotonic() - t0) * 1000), outcome=outcome, style=style,
                 key=key)
