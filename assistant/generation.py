"""The model step of one turn: prompt -> provider -> parse -> validate -> reply, or None (the template answers).

Policy (agreed with the user, Phase 4):
- the prompt carries the minimum: the notions the code chose (their ONE summary in the visitor's script), or the
  products the PLATFORM recommended, in its order (name, company, category, reasons, to_verify, status, local
  agencies, the eligible / excluded counts). The model rephrases reasons and to_verify; it never sees a product the
  platform did not return, so it cannot invent an id, and it never re-orders them. Arabizi gets a style example;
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
from assistant.knowledge.store import Categorie, FactsPack, Need, Notion
from assistant.metrics import METRICS
from assistant.providers import template
from assistant.providers.base import ModelOutput, Provider, ProviderError
from assistant.providers.template import Reply, Style

log = logging.getLogger("finall.generation")

RETRYABLE = {"invalid_json", "transport"}
MIN_RETRY_SECONDS = 1.0  # no retry if less than this is left of the step's budget

_SUMMARY = {"fr": "resume_fr", "en": "resume_fr", "ar": "resume_derja_ar", "arabizi": "resume_arabizi"}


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


def _product_facts(rec: dict) -> dict:
    """One recommendation as the platform returned it, minus the score internals (the order already carries them)."""
    keys = ("product_id", "name", "company_name", "category_label", "reasons", "to_verify", "status", "local_agencies")
    out = {k: rec.get(k) for k in keys if rec.get(k) not in (None, [], "")}
    if rec.get("category") == "credit-life":
        # User rule: borrower's insurance only pays out against a loan; the frame states it first, the model too.
        out["precondition"] = "Ne sert que si le visiteur a un prêt ou en prend un : le dire en premier."
    return out


def _notion_facts(n: Notion, style: Style) -> dict:
    return {"id": n.id, "titre": n.titre, "resume": getattr(n, _SUMMARY[style])}


def _need_facts(need: Need) -> dict:
    return {k: v for k, v in need.model_dump().items() if v is not None}


_ARABIZI_EXAMPLE = template.T["hors_plateforme"]["arabizi"].format(famille="el kridi")


def build_prompt(pack: FactsPack, style: Style) -> tuple[str, list[dict], list[Notion], list[float]]:
    """(user prompt, products shown, notions shown, extra allowed numbers)."""
    extra: list[float] = []
    if pack.notions:
        products, notions = [], list(pack.notions)
        consigne = "Explique simplement la ou les notions, à partir du résumé seulement."
    else:
        products, notions = list(pack.products), []
        for k in ("eligible_count", "excluded_count"):
            if isinstance(pack.reco.get(k), (int, float)):
                extra.append(float(pack.reco[k]))
        for k in ("count", "total"):
            if isinstance((pack.micro_excluded or {}).get(k), (int, float)):
                extra.append(float(pack.micro_excluded[k]))
        consigne = ("Reformule pour le visiteur, dans la langue demandée, les raisons (reasons) puis les points à "
                    "vérifier (to_verify) de chaque produit, produit par produit, dans l'ordre donné. N'ajoute aucun "
                    "produit, aucun chiffre, aucune condition, aucun prix ; ne change pas l'ordre ; ne recopie pas les "
                    "liens.")
    facts: dict = {"langue_reponse": _langue(style, pack.lang), "consigne": consigne, "visiteur": _need_facts(pack.need)}
    if products:
        facts["produits"] = [_product_facts(r) for r in products]
    if notions:
        facts["notions"] = [_notion_facts(n, style) for n in notions]
    if style == "arabizi":
        facts["exemple_de_style"] = notions[0].resume_arabizi if notions else _ARABIZI_EXAMPLE
    return json.dumps(facts, ensure_ascii=False, separators=(",", ":")), products, notions, extra


def _parse(text: str) -> ModelOutput:
    raw = (text or "").strip()
    if raw.startswith("```"):  # tolerate a fenced block
        raw = raw.strip("`").removeprefix("json").strip()
    return ModelOutput.model_validate(json.loads(raw))


def generate(provider: Provider, pack: FactsPack, style: Style, *, timeout: float,
             categorie: Optional[Categorie] = None) -> Optional[Reply]:
    """A validated model reply, or None (counted with its reason) so the template answers."""
    user, products, notions, extra = build_prompt(pack, style)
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
                    validate(out, style=style, products=products, notions=notions, need=pack.need, extra_numbers=extra)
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
