"""Model-assisted ROUTING, only when the code cannot classify a message (or finds no fiche at all).

Classifying onto a closed list is the one case where a model beats code and invents nothing. The model receives the
visitor's message, the four product families and the id + titre of every notion and avantage. Nothing else: no
amounts, no offer details. Its output is constrained by a JSON schema whose fields are ALL enums over the real data:

    intent:    notion | avantage | besoin | hors_sujet | unclear
    notion_id: one of the real ids, or null
    categorie: credit | epargne | assurance | paiement, or null

and checked again in code (a provider may ignore the schema): an id not in the catalogue is rejected. The model
picks, the template speaks (user): it writes no text at all. A resolved id or family continues down the NORMAL
deterministic path (facts pack in code, reply rendered as usual); "unclear" with a family gets the template's
clarifying question for that family; "unclear" with nothing gets the template's last resort. The model never
produces an offer id, a figure, a source or a sentence.

One attempt, no retry. Budget: MODEL_TIMEOUT_SECONDS, or LOCAL_MODEL_TIMEOUT_SECONDS when the provider is the local
model (it needs ~10 s cold). A timeout, an error, an invalid or rejected output -> None, and the pipeline gives
today's template answer. MODEL_FALLBACK=false switches the step off. In secure mode the caller passes the local
layer only (or nothing): this step never reaches Groq or Claude there.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, ValidationError

from assistant.guard.validate import Rejected
from assistant.knowledge.store import Notion, load_notions
from assistant.metrics import METRICS
from assistant.providers.base import ProviderError
from assistant.providers.template import Style
from assistant.settings import settings

log = logging.getLogger("finall.fallback")

INTENTS = ("notion", "avantage", "besoin", "hors_sujet", "unclear")
CATEGORIES = {"credit": "crédit, microcrédit, prêt", "epargne": "épargne", "assurance": "assurance, micro-assurance",
              "paiement": "paiement, wallet, transfert d'argent"}

SYSTEM = """Tu es un aiguilleur pour un assistant d'inclusion financière en Tunisie. Tu ne réponds PAS au visiteur :
tu choisis où envoyer son message, uniquement parmi les choix fournis. Réponds avec l'objet JSON demandé, rien d'autre.

- "notion" : il veut comprendre une notion -> notion_id = l'id de la fiche notion correspondante.
- "avantage" : il demande ce qu'il y gagne, pourquoi, cash ou wallet -> notion_id = l'id de la fiche avantage.
- "besoin" : il cherche un produit -> categorie = la famille de produits.
- "hors_sujet" : rien à voir avec l'argent, l'assurance, le crédit, l'épargne ou les paiements.
- "unclear" : tu ne sais pas exactement -> categorie = la famille dont il parle si tu la reconnais, sinon null.

N'invente jamais d'id : null si aucune fiche ne correspond.
Le message peut être en derja (arabe ou arabizi), en français ou en anglais."""


class Routing(BaseModel):
    model_config = ConfigDict(extra="ignore")

    intent: Literal["notion", "avantage", "besoin", "hors_sujet", "unclear"]
    notion_id: Optional[str] = None
    categorie: Optional[Literal["credit", "epargne", "assurance", "paiement"]] = None


class Routed(BaseModel):
    """What the pipeline acts on, after the checks."""
    kind: Literal["notion", "avantage", "besoin", "hors_sujet", "unclear"]
    fiche: Optional[Notion] = None
    categorie: Optional[str] = None


def _nullable_enum(values: list[str]) -> dict:
    return {"anyOf": [{"type": "string", "enum": values}, {"type": "null"}]} if values else {"type": "null"}


def schema(ids: list[str]) -> dict:
    return {
        "type": "object", "additionalProperties": False,
        "required": ["intent", "notion_id", "categorie"],
        "properties": {
            "intent": {"type": "string", "enum": list(INTENTS)},
            "notion_id": _nullable_enum(ids),
            "categorie": _nullable_enum(list(CATEGORIES)),
        },
    }


def _catalogue(show: bool) -> list[Notion]:
    return [n for n in load_notions() if show or not n.fictif]


def build_prompt(message: str, fiches: list[Notion]) -> str:
    return json.dumps({
        "message": message,
        "categories": CATEGORIES,
        "fiches": [{"id": n.id, "titre": n.titre, "type": n.type} for n in fiches],
    }, ensure_ascii=False, separators=(",", ":"))


def _parse(text: str) -> Routing:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`").removeprefix("json").strip()
    return Routing.model_validate(json.loads(raw))


def route(message: str, style: Style, provider, *, show: bool) -> Optional[Routed]:
    """One routing attempt. None means: answer as today (the template)."""
    if provider is None:
        return None
    fiches = _catalogue(show)
    by_id = {n.id: n for n in fiches}
    METRICS.fallback_event("fired")
    t0 = time.monotonic()
    try:
        comp = provider.complete(SYSTEM, build_prompt(message, fiches), timeout=budget(provider),
                                 schema=schema(list(by_id)))
    except ProviderError as e:
        METRICS.fallback_event("failed")
        _record(provider, style, t0, 0, 0, f"fallback_{e.reason}")
        log.warning("routing fallback failed (%s): %s", provider.name, e)
        return None
    except Exception:
        METRICS.fallback_event("failed")
        log.exception("routing fallback crashed (%s)", getattr(provider, "name", provider))
        return None
    try:
        r = _parse(comp.text)
        out = _resolve(r, by_id)
    except (json.JSONDecodeError, ValidationError, TypeError, ValueError):
        METRICS.fallback_event("rejected_invalid_json")
        _record(provider, style, t0, comp.prompt_tokens, comp.completion_tokens, "fallback_invalid_json")
        return None
    except Rejected as e:
        METRICS.fallback_event(f"rejected_{e.reason}")
        _record(provider, style, t0, comp.prompt_tokens, comp.completion_tokens, f"fallback_{e.reason}")
        log.warning("routing fallback rejected (%s): %s", provider.name, e)
        return None
    outcome = ("unclear_family" if out.categorie else "unclear") if out.kind == "unclear" else "resolved"
    METRICS.fallback_event(outcome)
    _record(provider, style, t0, comp.prompt_tokens, comp.completion_tokens, f"fallback_{outcome}")
    return out


def budget(provider) -> float:
    """Any step whose provider is the local model gets the local budget (user)."""
    local = getattr(provider, "local", False)
    return settings.local_model_timeout_seconds if local else settings.model_timeout_seconds


def _resolve(r: Routing, by_id: dict[str, Notion]) -> Routed:
    if r.notion_id is not None and r.notion_id not in by_id:
        raise Rejected("bad_id", f"{r.notion_id} is not in the catalogue")
    fiche = by_id.get(r.notion_id) if r.notion_id else None
    if r.intent in ("notion", "avantage") and fiche is not None:
        return Routed(kind=fiche.type, fiche=fiche)  # the fiche's own type decides the path
    if r.intent == "besoin" and r.categorie:
        return Routed(kind="besoin", categorie=r.categorie)
    if r.intent == "hors_sujet":
        return Routed(kind="hors_sujet")
    return Routed(kind="unclear", categorie=r.categorie)  # the template asks, from the family if there is one


def _record(provider, style: str, t0: float, pt: int, ct: int, outcome: str) -> None:
    METRICS.call(provider=provider.name, model=getattr(provider, "model", ""), prompt_tokens=pt,
                 completion_tokens=ct, latency_ms=int((time.monotonic() - t0) * 1000), outcome=outcome, style=style)
