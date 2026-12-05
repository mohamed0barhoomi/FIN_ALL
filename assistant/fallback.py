"""Model-assisted ROUTING, only when the code cannot classify a message (or finds no fiche at all).

Classifying onto a closed list is the one case where a model beats code and invents nothing. The model receives the
visitor's message, the four product families and the id + titre of every notion and avantage. Nothing else: no
amounts, no offer details. Its output is constrained by a JSON schema whose fields are enums over the real ids:

    intent:    notion | avantage | besoin | hors_sujet | unclear
    notion_id: one of the real ids, or null
    categorie: credit | epargne | assurance | paiement, or null
    question:  one short sentence in the visitor's language and script, or null

and checked again in code (a provider may ignore the schema): an id not in the catalogue is rejected, and so is a
`question` that fails the reply validator's checks (a number absent from the visitor's message, commitment or
pressure wording, a fiche id, the wrong script). The pipeline then continues down the NORMAL deterministic path
with the resolved id or family: the facts pack is built in code, the reply rendered as usual. The model never
produces an offer id, a figure or a source.

One attempt, no retry, inside MODEL_TIMEOUT_SECONDS. A timeout, an error, an invalid or rejected output -> None,
and the pipeline gives today's template answer. MODEL_FALLBACK=false switches the whole step off. In secure mode
the caller passes the local layer only (or nothing): this step never reaches Groq or Claude there.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, ValidationError

from assistant.guard.validate import (_COMMITMENT_RE, _PRESSURE_RE, Rejected, allowed_numbers, check_script,
                                      numbers_in)
from assistant.knowledge.store import Notion, load_notions
from assistant.metrics import METRICS
from assistant.providers.base import ProviderError
from assistant.providers.template import Style
from assistant.settings import settings

log = logging.getLogger("finall.fallback")

INTENTS = ("notion", "avantage", "besoin", "hors_sujet", "unclear")
CATEGORIES = {"credit": "crédit, microcrédit, prêt", "epargne": "épargne", "assurance": "assurance, micro-assurance",
              "paiement": "paiement, wallet, transfert d'argent"}
_FICHE_ID_RE = re.compile(r"\b(?:OFF|NOT|AVA)-\d+\b", re.I)
_LANGUE = {"fr": "français", "en": "English", "arabizi": "Tunisian Derja in Latin letters and digits (Arabizi)",
           "ar": "Tunisian Derja in Arabic script"}

SYSTEM = """Tu es un aiguilleur pour un assistant d'inclusion financière en Tunisie. Tu ne réponds PAS au visiteur :
tu choisis où envoyer son message, uniquement parmi les choix fournis. Réponds avec l'objet JSON demandé, rien d'autre.

- "notion" : il veut comprendre une notion -> notion_id = l'id de la fiche notion correspondante.
- "avantage" : il demande ce qu'il y gagne, pourquoi, cash ou wallet -> notion_id = l'id de la fiche avantage.
- "besoin" : il cherche un produit -> categorie = la famille de produits.
- "hors_sujet" : rien à voir avec l'argent, l'assurance, le crédit, l'épargne ou les paiements.
- "unclear" : tu ne sais pas -> question = UNE phrase courte, dans la langue indiquée (langue_question), qui lui
  demande ce qu'il cherche. Sans chiffre, sans promesse, sans nom d'offre ni d'institution.

N'invente jamais d'id : null si aucune fiche ne correspond. question = null sauf pour "unclear".
Le message peut être en derja (arabe ou arabizi), en français ou en anglais."""


class Routing(BaseModel):
    model_config = ConfigDict(extra="ignore")

    intent: Literal["notion", "avantage", "besoin", "hors_sujet", "unclear"]
    notion_id: Optional[str] = None
    categorie: Optional[Literal["credit", "epargne", "assurance", "paiement"]] = None
    question: Optional[str] = None


class Routed(BaseModel):
    """What the pipeline acts on, after the checks."""
    kind: Literal["notion", "avantage", "besoin", "hors_sujet", "unclear"]
    fiche: Optional[Notion] = None
    categorie: Optional[str] = None
    question: Optional[str] = None


def _nullable_enum(values: list[str]) -> dict:
    return {"anyOf": [{"type": "string", "enum": values}, {"type": "null"}]} if values else {"type": "null"}


def schema(ids: list[str]) -> dict:
    return {
        "type": "object", "additionalProperties": False,
        "required": ["intent", "notion_id", "categorie", "question"],
        "properties": {
            "intent": {"type": "string", "enum": list(INTENTS)},
            "notion_id": _nullable_enum(ids),
            "categorie": _nullable_enum(list(CATEGORIES)),
            "question": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        },
    }


def _catalogue(show: bool) -> list[Notion]:
    return [n for n in load_notions() if show or not n.fictif]


def build_prompt(message: str, style: Style, fiches: list[Notion]) -> str:
    return json.dumps({
        "message": message,
        "langue_question": _LANGUE[style],
        "categories": CATEGORIES,
        "fiches": [{"id": n.id, "titre": n.titre, "type": n.type} for n in fiches],
    }, ensure_ascii=False, separators=(",", ":"))


def check_question(question: str, message: str, style: Style) -> None:
    """The reply validator's checks, on the one sentence the model may write. Raises Rejected."""
    if _FICHE_ID_RE.search(question):
        raise Rejected("bad_id", "fiche id in question")
    m = _COMMITMENT_RE.search(question)
    if m:
        raise Rejected("commitment_wording", m.group(0))
    m = _PRESSURE_RE.search(question)
    if m:
        raise Rejected("pressure_wording", m.group(0))
    allowed = allowed_numbers([], None, extra=numbers_in(message))  # only what the visitor said, 0-10, the year
    unknown = [n for n in numbers_in(question) if n not in allowed]
    if unknown:
        raise Rejected("unknown_number", ", ".join(f"{n:g}" for n in unknown))
    check_script(question, style, [])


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
        comp = provider.complete(SYSTEM, build_prompt(message, style, fiches),
                                 timeout=settings.model_timeout_seconds, schema=schema(list(by_id)))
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
        out = _resolve(r, by_id, message, style)
    except (json.JSONDecodeError, ValidationError, TypeError, ValueError):
        METRICS.fallback_event("rejected_invalid_json")
        _record(provider, style, t0, comp.prompt_tokens, comp.completion_tokens, "fallback_invalid_json")
        return None
    except Rejected as e:
        METRICS.fallback_event(f"rejected_{e.reason}")
        _record(provider, style, t0, comp.prompt_tokens, comp.completion_tokens, f"fallback_{e.reason}")
        log.warning("routing fallback rejected (%s): %s", provider.name, e)
        return None
    outcome = ("unclear_question" if out.question else "unclear") if out.kind == "unclear" else "resolved"
    METRICS.fallback_event(outcome)
    _record(provider, style, t0, comp.prompt_tokens, comp.completion_tokens, f"fallback_{outcome}")
    return out


def _resolve(r: Routing, by_id: dict[str, Notion], message: str, style: Style) -> Routed:
    if r.notion_id is not None and r.notion_id not in by_id:
        raise Rejected("bad_id", f"{r.notion_id} is not in the catalogue")
    fiche = by_id.get(r.notion_id) if r.notion_id else None
    if r.intent in ("notion", "avantage") and fiche is not None:
        return Routed(kind=fiche.type, fiche=fiche)  # the fiche's own type decides the path
    if r.intent == "besoin" and r.categorie:
        return Routed(kind="besoin", categorie=r.categorie)
    if r.intent == "hors_sujet":
        return Routed(kind="hors_sujet")
    question = (r.question or "").strip() or None
    if question:
        check_question(question, message, style)
    return Routed(kind="unclear", question=question)


def _record(provider, style: str, t0: float, pt: int, ct: int, outcome: str) -> None:
    METRICS.call(provider=provider.name, model=getattr(provider, "model", ""), prompt_tokens=pt,
                 completion_tokens=ct, latency_ms=int((time.monotonic() - t0) * 1000), outcome=outcome, style=style)
