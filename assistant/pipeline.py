"""One conversation turn (SPEC "One turn"). Code decides; a provider only phrases. Recommendations and notion
explanations go through chain() (Phase 4: Groq when configured); questions, small talk and refusals are always
the template. ChatResponse.provider names whoever actually wrote the reply.

safe_turn() is the always-reply boundary: whatever goes wrong inside a turn, the visitor gets a short apology
in their own language with HTTP 200, and the traceback goes to the server log. Never a 500 on stage.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import uuid
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field

from assistant import fallback, generation
from assistant.guard.pii import anonymize_text
from assistant.knowledge import discovery
from assistant.knowledge.amounts import bare_amount
from assistant.finall import client as finall_api
from assistant.finall import products
from assistant.knowledge.store import MAX_NOTIONS, Categorie, FactsPack, Need, load_notions, search_notions
from assistant.lang.language import detect_language_and_script
from assistant.providers import template
from assistant import runtime
from assistant.providers.claude import claude_provider
from assistant.providers.ollama import ollama_provider
from assistant.providers.openai_compat import groq_provider
from assistant.providers.template import Reply, Style
from assistant.settings import settings

log = logging.getLogger("finall.pipeline")

SESSION_TTL_S = 2 * 3600
MAX_SESSIONS = 2000
HISTORY_TURNS = 10


# ------------------------------------------------------------------ API models (the contract; frozen once the UI exists)

class SttMeta(BaseModel):
    """How a voice message was heard, sent back unchanged so the UI can show it under the voice bubble.
    `raw` is the transcript before any correction. Never logged and never used to answer: `message` is."""
    path: Literal["groq_whisper", "faster_whisper", "browser"]
    lang_sent: Optional[str] = Field(default=None, max_length=10)  # language forced on the recognizer, None = auto
    raw: str = Field(default="", max_length=2000)
    ms: Optional[int] = Field(default=None, ge=0, le=600_000)


class ChatRequest(BaseModel):
    message: str = Field(default="", max_length=2000)
    session_id: Optional[str] = Field(default=None, max_length=100)
    lang: Literal["auto", "fr", "en", "ar", "tn"] = "auto"
    contexte: Optional[str] = Field(default=None, max_length=50)  # id of the fiche open on screen
    secure: bool = False  # true -> the local model only (Ollama), then the template: nothing leaves the machine
    stt: Optional[SttMeta] = None  # present only when the message came from the microphone


class ChatResponse(BaseModel):
    session_id: str
    reply_text: str
    offer_ids: list[str] = Field(default_factory=list)
    notion_ids: list[str] = Field(default_factory=list)
    choices: list[str] = Field(default_factory=list)
    fictif_ids: list[str] = Field(default_factory=list)  # ids shown that are "fictif": the UI badges them
    lang: str
    script: str
    provider: str = template.NAME
    stt: Optional[SttMeta] = None  # the request's stt, echoed
    # Products shown, exactly as the FinAll platform returned them (the UI draws the cards from these, never from
    # the text). data_source says where the product data came from: "live", or "cache" = a local snapshot taken at
    # data_snapshot_at, which the UI shows. None when the reply used no platform data.
    products: list[dict] = Field(default_factory=list)
    data_source: Optional[str] = None
    data_snapshot_at: Optional[str] = None


# ------------------------------------------------------------------ sessions (in memory)

@dataclass
class Session:
    need: Need = field(default_factory=Need)
    style: Optional[Style] = None
    lang: Optional[str] = None
    script: Optional[str] = None
    pending: Optional[str] = None  # the discovery question awaiting an answer
    skipped: set = field(default_factory=set)  # platform slots asked and not answered: never asked a third time
    asked_as: Optional[str] = None  # "ask" | "reask": how the pending question was worded (never twice the same)
    topic: Optional[Categorie] = None  # product family of the last notion explained
    last_ids: tuple = ((), ())  # (offer_ids, notion_ids) of the previous reply: never served twice in a row
    # The platform's scarcity line ("332 of 338 are not micro-insurance", user): only where it IS the answer (the
    # visitor asked what exists for them, or nothing matched), and at most once per session.
    exists_asked: bool = False
    scarcity_shown: bool = False
    budget_said: bool = False  # the limited-budget line is said once per session
    history: deque = field(default_factory=lambda: deque(maxlen=2 * HISTORY_TURNS))
    touched: float = field(default_factory=time.time)


class SessionStore:
    def __init__(self) -> None:
        self._data: OrderedDict[str, Session] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, session_id: str) -> Session:
        now = time.time()
        with self._lock:
            for sid in [k for k, s in self._data.items() if now - s.touched > SESSION_TTL_S]:
                del self._data[sid]
            s = self._data.pop(session_id, None) or Session()
            s.touched = now
            self._data[session_id] = s
            while len(self._data) > MAX_SESSIONS:
                self._data.popitem(last=False)
            return s

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


SESSIONS = SessionStore()


# ------------------------------------------------------------------ language / reply style

def resolve_style(message: str, forced: str, session: Session) -> tuple[Style, str, str]:
    """(style, lang, script). Short or low-confidence Latin messages ("3000 dinar") keep the session's style."""
    det = detect_language_and_script(message) if message.strip() else {"lang": "fr", "script": "latin", "confidence": 0.0}
    lang, script, conf = det.get("lang", "fr"), det.get("script", "latin"), float(det.get("confidence", 0.0))
    if forced != "auto":
        if forced == "tn":
            return ("ar", "tn", "arabic") if script == "arabic" else ("arabizi", "tn", "arabizi")
        return {"fr": ("fr", "fr", "latin"), "en": ("en", "en", "latin"), "ar": ("ar", "ar", "arabic")}[forced]  # type: ignore[return-value]
    if not session.style and (c := discovery.courtesy(message)) is not None:
        # First turn, a courtesy phrase alone ("ahla bik", "bonjour", "hello"): its tagged list sets the style, never
        # langdetect on two words. A session that already has a style keeps it ("ok" in French stays French).
        if c.lang == "tn":
            return ("ar", "tn", "arabic") if c.arabic else ("arabizi", "tn", "arabizi")
        return (c.lang, c.lang, "latin")  # type: ignore[return-value]
    short = len(message.split()) <= 2
    if script != "arabic" and discovery.GREET_LATIN_RE.search(discovery._fold(message)):
        # "Salam aleikoum", "slm, n7eb kridi": a Tunisian greeting with no 3/7/9 is still Tunisian (our own marker
        # list; assistant/lang untouched). Unless the rest of the message is confidently French or English.
        rest = discovery.strip_greeting(message)
        if not any(ch.isalpha() for ch in rest):
            return "arabizi", "tn", "arabizi"
        r = detect_language_and_script(rest)
        if not (r.get("lang") in ("fr", "en") and float(r.get("confidence", 0.0)) > 0.8):
            return "arabizi", "tn", "arabizi"
    if script != "arabic" and discovery.EXPLAIN_ARABIZI_RE.search(discovery._fold(message)):
        return "arabizi", "tn", "arabizi"  # "fasarli tawa les micro_assurances": a Tunisian explain-verb decides
    if session.style and (not any(ch.isalpha() for ch in message) or bare_amount(message) is not None):
        # "3000", "٣٠٠٠", "خمسة مية دينار", "five hundred": an amount says nothing about the language
        return session.style, session.lang or "fr", session.script or "latin"
    if script == "arabic":
        if session.style == "ar" and session.lang == "tn" and short:
            return "ar", "tn", "arabic"  # "3000 دينار" inside a Derja conversation stays Derja
        if session.lang == "tn" and lang == "ar" and not _STANDARD_ARABIC.search(message):
            # "أنا فلاحة في القيروان ودخلي بالموسم" in a Derja conversation has no Derja marker, and no Standard Arabic
            # one either: it stays Derja (measured 5 December 2026: it switched the voice to Saudi Arabic mid-talk).
            return "ar", "tn", "arabic"
        return "ar", lang if lang in ("tn", "ar") else "ar", "arabic"
    if session.style and (conf <= 0.8 or short):
        return session.style, session.lang or "fr", session.script or "latin"
    if lang == "tn" or script == "arabizi":
        return "arabizi", "tn", "arabizi"
    if lang == "en":
        return "en", "en", "latin"
    return "fr", "fr", "latin"


# Standard Arabic cues that do change a Derja conversation's language (language.py's list).
from assistant.lang.language import STANDARD_ARABIC_MARKERS as _MSA  # noqa: E402

_STANDARD_ARABIC = re.compile("|".join(re.escape(m) for m in sorted(_MSA, key=len, reverse=True)))


# ------------------------------------------------------------------ unsupported languages

# Languages language.py can name that we have no framing for. A verdict outside tn/ar/fr/en is trusted only
# for these: short Arabizi often comes back from langdetect as so/tl/id/cy, and must not be refused.
FOREIGN_LANGS = frozenset("de tr es it pt nl ru uk pl ro el zh-cn zh-tw ja ko hi fa ur he".split())
# language.py falls back to "fr" when it finds no cue at all ("3000 dinar kredi istiyorum" -> fr 0.75).
# langdetect is no second opinion here ("oui merci" -> pt 0.86), so a few unambiguous words decide.
_FOREIGN_CUES = {
    # Not re.I as a whole: under IGNORECASE the dotless ı matches every Latin i ("dinar", "merci").
    "tr": re.compile(r"(?i:\b\w+(?:iyor|uyor|üyor)(?:um|sun|uz|sunuz|lar)?\b|\b(?:lütfen|sigorta|teşekkür\w*|merhaba)\b)"
                     r"|\w*ıyor\w*|[ğşĞŞ]"),
    "es": re.compile(r"\b(?:quiero|necesito|préstamo|prestamo|gracias|ahorro|seguro de)\b", re.I),
    "it": re.compile(r"\b(?:voglio|vorrei|prestito|grazie|bisogno|risparmio|assicurazione)\b", re.I),
    "pt": re.compile(r"\b(?:quero|preciso|empréstimo|emprestimo|obrigad[oa]|poupança)\b", re.I),
    "de": re.compile(r"\b(?:brauche|möchte|versicherung|danke)\b", re.I),
}


def foreign_language(message: str, forced: str) -> Optional[str]:
    """The code of a language we cannot answer in, or None. Never fires on a forced lang or on Arabic script."""
    if forced != "auto" or not message.strip():
        return None
    det = detect_language_and_script(message)
    lang, conf = det.get("lang", "fr"), float(det.get("confidence", 0.0))
    if lang in FOREIGN_LANGS:
        return lang
    if lang == "fr" and conf <= 0.85:  # no French word found, at most an accent
        for code, cue in _FOREIGN_CUES.items():
            if cue.search(message):
                return code
    return None


# ------------------------------------------------------------------ unanswered log (scrubbed, always)

def log_unanswered(message: str, session_id: str, kind: str, lang: str) -> None:
    """Scrubbed message + session id only, never the raw text. Failing to log never fails the turn."""
    try:
        path = settings.unanswered_log_file
        path.parent.mkdir(parents=True, exist_ok=True)
        row = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "session_id": session_id,
               "kind": kind, "lang": lang, "message": anonymize_text(message)}
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        log.exception("unanswered log write failed")


# ------------------------------------------------------------------ the turn

_FORCED = {"template": (), "groq": ("groq",), "local": ("ollama",), "claude": ("claude",)}


def chain_names(secure: bool = False) -> tuple[str, ...]:
    """The layers a turn tries, in order, before the template (SPEC "Router"). First rule that applies wins:

        secure mode on, or request secure=true -> ollama          (never Groq or Claude, even with keys)
        FORCE_PROVIDER set                     -> that one        (template = none: the no-model demo)
        LLM_MODE=test                          -> groq, ollama
        LLM_MODE=prod                          -> claude, groq, ollama
    """
    if settings.secure_mode or secure:
        return ("ollama",)
    if settings.force_provider:
        return _FORCED[settings.force_provider]
    return ("claude", "groq", "ollama") if settings.llm_mode == "prod" else ("groq", "ollama")


def chain(secure: bool = False) -> list:
    """The configured providers of chain_names(), in order. A layer that is not configured (no model, no key, Claude
    outside prod) is skipped; only the layers named are ever constructed. The template is always the last resort,
    outside the chain."""
    factories = {"claude": claude_provider, "groq": groq_provider, "ollama": ollama_provider}
    return [p for p in (factories[n]() for n in chain_names(secure)) if p is not None]


def handle_turn(req: ChatRequest) -> ChatResponse:
    resp = _handle_turn(req)
    resp.stt = req.stt
    return resp


def _handle_turn(req: ChatRequest) -> ChatResponse:
    session_id = req.session_id or uuid.uuid4().hex
    session = SESSIONS.get(session_id)
    message = (req.message or "").strip()

    foreign = foreign_language(message, req.lang)
    if foreign:
        # A sentence we cannot read back is never turned into slots, let alone a recommendation.
        log_unanswered(message, session_id, "langue_non_supportee", foreign)
        reply = template.simple("langue_non_supportee", "en")
        return ChatResponse(session_id=session_id, lang="en", script="latin", **reply.model_dump())

    style, lang, script = resolve_style(message, req.lang, session)
    session.style, session.lang, session.script = style, lang, script
    show = settings.show_fictitious

    ex = discovery.extract(message, pending=session.pending)
    if ex.request:
        session.exists_asked = True  # "chnowa famma ta2min lia?", "quelle assurance existe pour moi ?"
    notions = discovery.find_notions(message, show)
    kind = discovery.classify_turn(message, ex, pending=session.pending, topic=session.topic, notions=notions)
    prev_need = session.need
    if kind == "notion" and not notions and ex.type:
        # "tell me about loans": the family is known but no fiche keyword matched -> the notion ABOUT that family
        # ("Le crédit"), never a notion that merely belongs to it (relevance floor).
        notions = [n for n in discovery.family_notions(ex.type, show) if discovery.is_family_notion(n)][:1]
    free = any(c.isalpha() for c in message) and discovery.courtesy(message) is None
    if session.pending == "categorie" and kind in ("inconnu", "hors_sujet") and free and ex.categorie is None:
        # "pc", "nheb nehmi l pc": a free-text answer to "what do you want to protect?" IS the answer. If no platform
        # category covers it, the honest reply says so; never "I did not understand". Adjectives alone name nothing.
        ex.objet = discovery.free_answer(message) or None
        kind = "besoin"
    elif session.pending == "activity" and kind in ("inconnu", "hors_sujet", "besoin") and free and ex.activity is None:
        # The activity is free text: the platform's engine derives the segment from it. Scrubbed before it leaves us.
        ex.activity = anonymize_text(message).strip()[:80] or None
        kind = "besoin"
    elif session.pending and kind == "inconnu":
        kind = "besoin"  # an answer we could not read: ask again, in other words, with the buttons (then skip it)

    data_source: Optional[str] = None
    data_snapshot_at: Optional[str] = None
    shown_products: list[dict] = []
    reply: Reply
    provider = template.NAME
    routed: Optional[fallback.Routed] = None
    if _fallback_wanted(kind, notions, ex, session, req, show):
        # The code could not classify (or found no fiche): a model picks the route on a closed list, then the
        # normal deterministic path below builds and renders the answer.
        routed = fallback.route(message, style, _fallback_provider(req.secure), show=show)
        if routed is not None:
            kind = routed.kind
            if routed.kind == "besoin":
                ex.type = routed.categorie  # type: ignore[assignment]
    if kind == "besoin":
        prev_type, pending = session.need.type, session.pending
        session.need = discovery.merge(session.need, ex, topic=session.topic)
        need = session.need
        if need.type != prev_type:
            session.skipped = set()  # a new product family is a new flow
        if pending and pending != "categorie" and getattr(need, pending, None) is None and session.asked_as == "reask":
            session.skipped.add(pending)  # asked twice, still unreadable: go on without it
        if need.type in ("credit", "epargne", "paiement") and need.categorie is None:
            # Credit, savings and wallets are not products on the platform (credit deliberately out of scope).
            log_unanswered(message, session_id, "hors_plateforme", lang)
            session.pending, session.asked_as = None, None
            reply = template.hors_plateforme(need.type, style)
        elif need.objet and need.categorie is None:
            # "ta2min pc": understood, and no platform category covers it. Say so, then show the categories.
            log_unanswered(message, session_id, "categorie_absente", lang)
            session.need = need.model_copy(update={"objet": None, "type": "assurance"})
            if session.pending == "categorie" and session.asked_as == "absent":
                session.asked_as = "reask"  # never the same answer twice in a row: name what is missing instead
                reply = template.reask("categorie", style)
            else:
                session.asked_as = "absent"
                reply = template.objet_absent(need.objet, style)
            session.pending = "categorie"
        elif q := discovery.missing(need, skipped=session.skipped):
            if q == session.pending and session.asked_as == "ask":
                session.asked_as = "reask"  # never the same question twice in a row
                reply = template.reask(q, style)
            else:
                session.asked_as = "ask"
                reply = template.question(q, style)
            session.pending = q
        else:
            session.pending, session.asked_as = None, None
            reco = products.recommend(categorie=need.categorie, governorate=need.governorate,
                                      activity=need.activity, income_frequency=need.income_frequency,
                                      loan=bool(need.loan))
            if not reco.ok:
                log.warning("recommend_products: %s", reco.error)
                log_unanswered(message, session_id, "plateforme_" + str((reco.error or {}).get("code")), lang)
                reply = template.plateforme_indisponible(style)
            else:
                data_source, data_snapshot_at = reco.source, reco.cached_at
                scarcity = None
                if reco.micro_excluded and not session.scarcity_shown and (session.exists_asked or not reco.shown):
                    scarcity, session.scarcity_shown = reco.micro_excluded, True
                if not reco.shown:
                    log_unanswered(message, session_id, "besoin_sans_produit", lang)
                    reply = template.reco_none(reco.data, style, source=reco.source, cached_at=reco.cached_at,
                                               micro=reco.micro, micro_excluded=scarcity,
                                               skipped=len(reco.skipped))
                else:
                    pack = FactsPack(intent="besoin", lang=lang, script=script, need=need, products=reco.shown,
                                     reco=reco.data, source=reco.source, cached_at=reco.cached_at,
                                     micro=reco.micro, micro_excluded=scarcity, skipped=len(reco.skipped))
                    shown_products = [products.card(r) for r in reco.shown]
                    reply, provider = _generate(pack, style, secure=req.secure)
    elif kind == "avantage":
        # Gain, cost, next step, then at most one offer: written by the template only, so the cost can never be
        # dropped by a model.
        session.pending, session.asked_as = None, None
        hits = [routed.fiche] if routed and routed.fiche else search_notions(message, show_fictitious=show,
                                                                              kind="avantage")
        av = hits[0] if hits else None
        if av is None:
            log_unanswered(message, session_id, "avantage_sans_fiche", lang)
            reply = template.simple("avantage_sans_fiche", style, with_type_choices=True)
        else:
            cat = discovery.notion_categorie(av)
            session.topic = cat or session.topic
            reply = template.avantage_reply(av, style, cash_first=bool(ex.cash), categorie=cat)
    elif kind == "notion":
        # Only notions past the relevance floor (discovery.find_notions), or the one the routing model picked.
        served = [routed.fiche] if routed and routed.fiche else notions
        pack = FactsPack(intent="notion", lang=lang, script=script, need=session.need, notions=served[:MAX_NOTIONS])
        session.topic = next((c for n in pack.notions if (c := discovery.notion_categorie(n))), ex.type or session.topic)
        session.pending = None
        if not pack.empty:
            reply, provider = _generate(pack, style, categorie=session.topic, secure=req.secure)
        elif ex.type:
            # A family word alone is not an answer: say which subject is missing, name what we do cover.
            log_unanswered(message, session_id, "notion_absente", lang)
            reply = template.notion_absente(discovery.subject_of(message), ex.type,
                                            discovery.family_notions(ex.type, show), style)
        else:
            reply = template.simple("inconnu", style, with_type_choices=True)
    elif kind == "hors_sujet":
        reply = template.simple("refus", style, with_type_choices=True)
    elif kind == "unclear":
        # Even the routing model could not tell: its own question if it passed the checks, else what we CAN do,
        # with two examples. Buttons either way; never a bare "I did not understand".
        log_unanswered(message, session_id, "inconnu", lang)
        if routed and routed.categorie:
            reply = template.clarifier_famille(routed.categorie, style)  # the model picked, the template speaks
        else:
            reply = template.simple("dernier_recours", style, with_type_choices=True)
    elif kind in ("greet", "thanks", "wellbeing", "meta", "bye", "ack"):
        reply = template.simple(kind, style, with_type_choices=kind in ("greet", "wellbeing", "ack"))
    else:
        found = _context_product(req.contexte)
        if found is not None:
            p, r = found
            data_source, data_snapshot_at = r.source, r.cached_at
            shown_products = [products.product_card(p)]
            reply = template.describe_product(p, style, source=r.source, cached_at=r.cached_at)
        else:
            log_unanswered(message, session_id, "inconnu", lang)
            reply = template.simple("inconnu", style, with_type_choices=True)

    if kind == "besoin" and ex.budget and not shown_products and not session.budget_said:
        # "ma3andich barcha flous": understood and said back once, before the question (never a price).
        session.budget_said = True
        reply = reply.model_copy(update={"reply_text": template.t("budget_ack", style) + "\n\n" + reply.reply_text})
    ids = (tuple(reply.offer_ids), tuple(reply.notion_ids))
    if any(ids) and ids == session.last_ids and session.need == prev_need:
        # Never the same answer twice in a row (a re-recommendation after NEW information is not a repeat).
        family = session.topic or session.need.type
        adjacent = [n for n in discovery.family_notions(family, show) if n.id not in ids[1]] if family else []
        reply, provider, ids = template.deja_dit(adjacent, style), template.NAME, ((), ())
        shown_products, data_source, data_snapshot_at = [], None, None
    session.last_ids = ids
    session.history.append(("user", message))
    session.history.append(("assistant", reply.reply_text))
    return ChatResponse(session_id=session_id, lang=lang, script=script, provider=provider, products=shown_products,
                        data_source=data_source, data_snapshot_at=data_snapshot_at, **reply.model_dump())


def _fallback_wanted(kind: str, notions: list, ex, session: Session, req: ChatRequest, show: bool) -> bool:
    """The routing fallback runs only when the code could not classify (no question pending, no fiche open on
    screen to describe), or classified a notion question but found no fiche AND no family (with a family, the code
    already knows what to say: the subject is missing, here is what we cover)."""
    if not settings.model_fallback or session.pending:
        return False
    if kind == "inconnu":
        return not req.contexte
    return kind == "notion" and not notions and not ex.type


def _fallback_provider(secure: bool):
    """The first layer of the turn's chain: in secure mode that is the local model or nothing, never the cloud."""
    providers = chain(secure)
    return providers[0] if providers else None


def _generate(pack, style: Style, categorie: Optional[Categorie] = None, secure: bool = False) -> tuple[Reply, str]:
    """(reply, provider name). The first provider whose reply passes the validator wins; any error or rejection
    moves to the next layer; the template answers last.

    Budgets: the cloud layers (Claude, Groq) share MODEL_TIMEOUT_SECONDS (key rotation and waits included). The
    local layer (Ollama) has LOCAL_MODEL_TIMEOUT_SECONDS, which is also the deadline of the whole turn when it is
    in the chain: after a cloud failure it gets whatever remains. A deadline set on the request thread
    (runtime.remaining_request_seconds) caps both. When time runs out, the template still answers."""
    if style in settings.model_style_set:
        providers = chain(secure)
        start = time.monotonic()
        has_local = any(getattr(p, "local", False) for p in providers)
        turn = settings.local_model_timeout_seconds if has_local else settings.model_timeout_seconds
        turn_deadline = start + runtime.remaining_request_seconds(turn)
        cloud_deadline = min(turn_deadline, start + settings.model_timeout_seconds)
        for p in providers:
            deadline = turn_deadline if getattr(p, "local", False) else cloud_deadline
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                continue  # an exhausted cloud budget must not skip the local layer behind it
            try:
                out = generation.generate(p, pack, style, timeout=remaining, categorie=categorie)
            except Exception:
                log.exception("model step crashed (%s); falling back", getattr(p, "name", p))
                out = None
            if out is not None:
                return out, p.name
    if pack.notions:
        return template.notion_reply(pack.notions, style, categorie=categorie), template.NAME
    return template.from_facts(pack, style), template.NAME


def _context_product(contexte: Optional[str]):
    """(product, Result) for a product id open on screen, from the platform (or its snapshot); None otherwise."""
    if not contexte or not contexte.startswith("pr-"):
        return None
    r = finall_api.get_product(contexte)
    return (r.data, r) if r.ok and isinstance(r.data, dict) else None


def safe_turn(req: ChatRequest) -> ChatResponse:
    """The always-reply boundary."""
    try:
        return handle_turn(req)
    except Exception:
        log.exception("turn failed; answering with the template apology")
        style: Style = "fr"
        lang, script = "fr", "latin"
        try:
            style, lang, script = resolve_style(req.message or "", req.lang, Session())
        except Exception:
            pass
        return ChatResponse(session_id=req.session_id or uuid.uuid4().hex, lang=lang, script=script, stt=req.stt,
                            **template.apology(style).model_dump())


def catalogue(show: Optional[bool] = None) -> dict:
    show = settings.show_fictitious if show is None else show
    # Products are no longer ours: they arrive with each reply (ChatResponse.products), from the platform.
    return {"offres": [], "notions": [n.model_dump() for n in load_notions() if show or not n.fictif]}
