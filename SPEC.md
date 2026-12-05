# SPEC — FinAll Derja assistant (frozen)

Frozen architecture and contracts. Change only with the user's explicit approval, and log every
change in DECISIONS.md.

Change log:
- 2026-12-05: added `TUNISIAN_LEXICON_PATH` to the .env variables (approved by user, Phase 0).
- 2026-12-05: `secure_mode` is a bool (`SECURE_MODE=off|on` parsed by pydantic); `LLM_MODE` and
  `FORCE_PROVIDER` are closed Literals that fail at startup on a bad value (approved by user, post-Phase 1).
- 2026-12-05: the session need carries `montant_total_dt` and `montant_mensuel_dt` as separate
  slots, plus `duree_mois`, via `knowledge/amounts.py` (approved by user, post-Phase 1).
- 2026-12-05: Data shapes extended — fictif, nom, categorie, montant_min_dt, mensualite_min_dt,
  conditions.regions, notion titre, null not 0 (approved by user, post-Phase 2); duree_min_mois /
  duree_max_mois, periodicite_autre, degrade-never-die loading (requested by user, post-Phase 2).
- 2026-12-05: Phase 3 (scope agreed with user): API out gains session_id, script, fictif_ids;
  /health gains llm_mode, secure_mode, show_fictitious, providers; SHOW_FICTITIOUS setting;
  per-family discriminators, two-question cap, tie rule; guard/pii.py moved from Phase 5 to Phase 3.
- 2026-12-05: post-Phase-3 review (requested by user): a bare amount answers the pending amount
  question; one thing per question; amount buttons; unsupported languages answered in English with
  no recommendation; amounts <= 0 ignored.
- 2026-12-05: Phase 4 (requested by user): MODEL_TIMEOUT_SECONDS, MODEL_STYLES, GROQ_BASE_URL,
  USAGE_LOG_PATH; /health gains force_provider, model_styles, model_timeout_seconds and `model`
  counters. Roadmap reordered by user: frontend + voice next; golden tests cut.
- 2026-12-05: providers wired (requested by user): Ollama via its native API (think=false, /no_think,
  think stripping, raw generate for thinking-only builds), Claude via the Anthropic SDK (prod only),
  explicit chain per mode, LOCAL_MODEL_TIMEOUT_SECONDS, GROQ_REASONING_EFFORT, OLLAMA_NUM_CTX /
  OLLAMA_NUM_PREDICT / OLLAMA_KEEP_ALIVE; OLLAMA_BASE_URL loses its /v1; /health gains `layers`.
- 2026-12-05: explain-verbs, keyword normalisation, model-assisted routing fallback (MODEL_FALLBACK),
  last-resort message (requested by user).
- 2026-12-05: live-run fixes (requested by user): relevance floor on notions, the routing model writes
  no text, local budget for any local step + secure-mode warm-up, one time budget across the Groq
  rotation with fast unreachable marking, never the same answer twice in a row, adjectives are not
  criteria.

## Objective

A chatbot for financial inclusion in Tunisia, inside a catalogue platform of micro-insurance and
microfinance offers (Lloyd is one provider among several). It speaks Derja in Arabic script,
Arabizi, and French. It does three things:

1. Explains a notion (account, wallet, microcredit, rate, premium, guarantor, savings) and its
   procedures.
2. Orients a stated need toward a product type (payment, savings, credit, insurance).
3. Recommends one or two catalogue offers, each with its source displayed.

It never subscribes anyone to anything, never decides final eligibility, and never states a figure
that is not in the data it was given.

## Core principle: code decides, the model only writes

There is no model-driven tool calling. A fixed pipeline of about 150 lines of Python fetches the
facts; the model only phrases them. This is what lets three very different models give the same
answer, and lets a template answer with no model at all.

## Stack

FastAPI + Pydantic backend, two JSON knowledge files, a React single-page chat, and three
interchangeable model providers behind one interface.

## Folder structure

    assistant/
      api.py                 FastAPI routes
      pipeline.py            one conversation turn
      policy.py              which provider chain to use
      settings.py            pydantic-settings, reads .env
      runtime.py             bounded worker pool (copied from Dalila)
      providers/
        base.py              generate(system, facts, history) -> dict
        claude.py            native Anthropic SDK
        openai_compat.py     Groq and Ollama (same protocol, different base URL)
        template.py          reply with no model
      knowledge/
        offres.json
        notions.json
        store.py             load, filter, keyword search
        discovery.py         missing-slot questions
        amounts.py           finance adapter over lang/quantities: total vs monthly amounts
      guard/
        sensitivity.py       health, income, identity -> route to local model
        pii.py               scrubber before any cloud call
        validate.py          check IDs and numbers against the facts pack
      lang/                  copied from Dalila, logic untouched
      prompts/system.md
      tests/golden.jsonl, test_contract.py
    data/                    lexicons
    reference/               Dalila modules to adapt by hand
    frontend/                React, added last

## Data shapes

An offer:

    {
      "id": "OFF-012",
      "fictif": false,
      "institution": "...",
      "nom": "...",
      "categorie": "assurance",              # paiement | epargne | credit | assurance (matched by need.type)
      "type": "micro_assurance_sante",       # finer free label
      "public_cible": ["artisan"],           # [] = everyone
      "conditions": {"age_min": 18, "age_max": 60, "regions": []},   # [] = every region
      "montant_min_dt": null, "montant_max_dt": null,    # TOTAL amount band
      "prime_dt_mois": 12,                   # MONTHLY premium
      "mensualite_min_dt": null,             # smallest MONTHLY payment (instalment, deposit)
      "duree_min_mois": null, "duree_max_mois": null,    # duration band in months (no filter yet)
      "garanties": [], "exclusions": [], "pieces": [],   # pieces end every answer: "next step: go to X with ..."
      "paiement_cash": null,                 # true / false / null (not stated: never excludes, never shown)
      "source": {"titre": "...", "date": "2026-11", "url": "..."},   # mandatory
      "resume_derja_ar": "...", "resume_arabizi": "...", "resume_fr": "..."
    }

An unknown amount is `null`, never `0` (0 means zero dinars and would exclude the offer from every
amount search). Unknown keys are rejected. A notion has the same core (id, fictif, type: "notion",
titre, mots_cles, source, the three summaries) without the numeric fields, plus an optional `etape`
(the concrete next step). Part B: `type` is `"notion"` (what is X) or `"avantage"` (what do I gain,
why should I, cash or wallet; id `AVA-...`). An avantage fiche REQUIRES `gain` and `cout` (each
{fr, derja_ar, arabizi}, all three non-empty) and may carry `pour_qui`; one without its cost is
rejected at load. The bot explains and shows what someone gains; the catalogue is the last step of
an answer, not its point. Every notion must cite an
official or institutional document. Sample fiches carry `"fictif": true` and an invented
institution ("Institution Démo A/B/C"), never a real one, never a real-looking URL.

Loading degrades, never dies: an invalid or duplicated fiche is skipped (never recommended) and
reported at startup and in GET /health; `python -m assistant.knowledge.store` is the strict
pre-flight check (exit 1 on any reject). Full field guide: `assistant/knowledge/FICHE_TEMPLATE.md`.

Amounts in a message (`knowledge/amounts.py`): `montant_total_dt`, `montant_mensuel_dt`,
`duree_mois`, and `periodicite_autre` (semaine, trimestre, annee, "N mois") when an amount has a
non-monthly period; such an amount fills neither amount slot and is never converted to monthly.

The three pre-written summaries are what the template reply and the weak local model lean on, so
they carry the quality of the whole system.

## API contract

- POST /assistant/chat — in: message (≤ 2000 chars), session_id (optional: the server creates one
  and returns it), lang (auto | fr | en | ar | tn, default auto), contexte (id of the fiche open on
  screen), secure (bool; true -> the local model only, then the template: nothing leaves the machine),
  stt (optional, voice messages only: {path: groq_whisper | faster_whisper | browser, lang_sent,
  raw (transcript before any correction), ms}; never logged, never used to answer).
  Out: session_id, reply_text, offer_ids, notion_ids, choices (button labels; the UI sends the
  label back as the next message), fictif_ids (shown fiches that are fictitious: the UI badges
  them), lang, script (arabic | arabizi | latin), provider (claude | groq | ollama | template: who wrote the reply),
  stt (the request's stt echoed, null for typed messages; the UI shows it under the voice bubble).
  Always HTTP 200 with a reply: any failure inside a turn returns a template apology in the
  visitor's language (`pipeline.safe_turn`).
- GET /catalogue (respects SHOW_FICTITIOUS), GET /health: status, llm_mode, secure_mode,
  show_fictitious, providers (the chain a turn tries now, configured layers only, then template),
  chain_rule (what the mode asks for), and `layers`: for claude, groq, ollama, template —
  configured, reachable (probed on every call: an unauthenticated GET, no visitor text, no key;
  cloud layers not probed in secure mode), live; groq adds key_count and each key's state by
  index; ollama adds model_pulled (from /api/tags) and timeout_seconds. Pull the cable and the
  cloud layers say live: false. Plus a `fiches` section (loaded/rejected counts and each rejected
  id with its reason, from `store.fiches_report()`)
- POST /api/voice/stt (Phase 4'): multipart `audio`, `lang` (UI language; tn/ar force Arabic),
  `secure`. Groq Whisper by default (STT_PROVIDER=groq_whisper); local faster-whisper in secure mode,
  without a Groq key, or when Groq fails. Kept in memory only. Out: ok, text, raw_text,
  detected_lang, language_forced, script, stt_path, fallback_reason (all_keys_exhausted | timeout | http_error).
- POST /api/voice/tts (Phase 4'): in text, lang (tn|ar|fr|en), script, secure; out MP3 (edge-tts).
  Refused with 403 when SECURE_MODE is on or `secure` is true: edge-tts sends the text to Microsoft.
- The UI draws offer cards and source chips from the returned IDs, never from the model's text, so
  a source cannot be invented.

## One turn

1. Detect language and script, normalise the Derja. A language outside tn/ar/fr/en gets one English
   line naming the four supported languages; nothing is extracted from it, nothing recommended.
2. Classify the intent in code: avantage (first: "3lech", "pourquoi", "why should I", "cash wala"...),
   besoin, notion, or hors_sujet. Greetings (salam, slm, 3aslema, سلام عليكم...) are recognised by our
   own list and read as Tunisian when nothing else in the message is clearly French or English.
3. Update the session need: type, montant_total_dt, montant_mensuel_dt, duree_mois, profile,
   region. A total (a loan of 10 000 DT) and a monthly amount (a 12 DT/month premium, a
   300 DT/month repayment capacity) are never the same slot; `knowledge/amounts.py` separates them.
4. If a required slot is missing, ask the templated question and stop. Required: the type, plus
   one discriminator per family — credit: a total or a monthly amount; assurance: a monthly amount
   or what to protect (sous_type); epargne: a monthly amount; paiement: nothing more. An amount
   with a non-monthly period triggers "combien par mois ?". At most two questions before a
   recommendation (the type excepted: nothing can be recommended without it). When 3+ offers tie
   at the top, show two "sans ordre de préférence" and name what would separate them; never present
   the id-first fiche as "the" recommendation.
   Each question asks one thing. A message that is only an amount ("3000", "3 mille", "٣٠٠٠") is the
   answer to the pending amount question, which decides total or monthly; with no pending question it
   is not an amount. Amount questions offer up to 3 buttons that some visible offer accepts. An amount
   <= 0 is ignored as not stated.
   Intent: a stated need (an amount, or a product word with a need verb, or "famma / is there") beats
   a notion keyword. A question is never sent twice in a row in the same words: the second time it
   names the one thing missing, with the buttons. A choice question with a single possible answer is
   not asked, UNLESS the visitor named something that option does not match ("n7eb assurance
   voiture" when the only insurance is health): then the honest no-match fires, never a silent
   assumption. A free-text answer to "what do you want to protect?" is the answer.
   No matching fiche: name what the catalogue does not cover ("nothing covers agriculture"), then
   show what exists without that one criterion; never "I did not understand" for what was understood.
   Avantage answer: what cash is good for if the visitor lives in cash, the gain, the cost, who it is
   for, the source, one concrete next step, then at most one offer — never an offer alone.
   INVARIANT: avantage answers are always rendered by the template, never by a model, including once
   Claude is wired in. Reason: a required cost field is worthless if a model can drop it.
   Every recommendation ends with one concrete next step (institution, papers, monthly cost).
   Explain-verbs (chnowa, fasarli, ahkili, explique, tell me about, شنوة...): an explain-verb AND a
   product word is a notion, checked after avantage and before besoin. Before keyword matching `_`
   and `-` split words and a plural adds its singular when the singular is a known keyword.
   Relevance floor: a notion is served only when one of ITS OWN keywords occurs in the message (exact,
   normalised, or the anchored substring rule). A match through the product family alone is not an
   answer: the reply names the subject we have no fiche for, names the family we do cover, and offers
   that family's notions and "I am looking for <family>" as buttons.
   Never the same answer twice in a row: a reply whose offer and notion ids equal the previous turn's
   (same need) becomes "we already covered that" plus the adjacent notions of the family.
   Size and quality adjectives (sghira, kbira, rkhisa, ghalia, mlih, petite, small, cheap...) are never
   the thing to protect nor a filter criterion: "assurance sghira" is an insurance need.
   Tone: no pressure wording (the validator rejects it: pressure_wording), never judge cash, every
   benefit with its cost, no promise of approval, rate or eligibility.
   Reply style: fr; en (English framing + resume_fr); ar and Derja in Arabic script (resume_derja_ar);
   arabizi (resume_arabizi).
5. Build the facts pack: 3 to 8 filtered offers, or 1 to 2 notions.
6. Pick the provider chain.
7. Call the first provider; on error or failed validation, fall to the next.
8. Return, and log provider, tokens, and any question with no matching fiche.

Routing fallback (MODEL_FALLBACK=true, `assistant/fallback.py`): only when the code cannot classify
(no question pending, no fiche on screen) or a notion question finds no fiche. The first layer of
the turn's chain (secure: the local model or nothing) receives the message, the four families and
id + titre + type of every notion and avantage, nothing else, under a strict JSON schema whose
fields are all enums: intent, notion_id, categorie. The model picks, the template speaks: it writes
no text. An id outside the catalogue is rejected in code. A resolved id or family continues down the
normal path; "unclear" with a family gets the template's clarifying question for that family;
"unclear" with nothing gets the last resort (what we can do, two examples, buttons). One attempt,
no retry; any failure gives today's template answer.

Pseudo-code:

    def handle_turn(req, session):
        lang = detect_language(req.message, session)
        intent = classify(req.message, session)
        if intent == "hors_sujet":
            return template.refus(lang)
        session.need.update(extract_slots(req.message))
        if intent == "besoin" and (q := discovery.missing(session.need)):
            return template.question(q, lang)
        facts = store.build_facts(intent, session.need, req.contexte)
        if facts.empty:
            log_unanswered(req.message)
            return template.sans_source(lang)
        for provider in policy.chain(req, facts):
            try:
                out = provider.generate(SYSTEM, facts, session.history)
                if validate(out, facts):
                    return reply(out, provider.name)
            except ProviderError:
                policy.report_failure(provider)
        return template.from_facts(facts, lang)

## Router

    secure_mode on, or request secure=true  -> [ollama]                then template
    FORCE_PROVIDER set                      -> [that one]              then template
                                               (groq | local = ollama | claude | template = none)
    LLM_MODE=test                           -> [groq, ollama]          then template
    LLM_MODE=prod                           -> [claude, groq, ollama]  then template

First rule that applies wins (`pipeline.chain_names`). A layer that is not configured (no model, no
key, Claude outside prod) is skipped, and only the layers named are ever constructed. Any provider
error, a validator rejection, or all Groq keys exhausted moves to the next entry. Secure mode never
touches Groq or Claude, even when keys are present.

Any step whose provider is the local model (reply or routing) uses LOCAL_MODEL_TIMEOUT_SECONDS.
With SECURE_MODE=on the local model is warmed at startup, in the background.

Groq rotation: MODEL_TIMEOUT_SECONDS spans the whole rotation; each attempt gets only what remains
(connect capped at 1.5 s), and when it is spent the template answers. A failed DNS lookup (bounded
at 1 s), a connection error or a connect timeout marks the network unreachable for 15 s: no further
key is tried and later turns skip Groq without a call. A read timeout sets the key aside without
rotating; only a 5xx or a rate limit moves to the next key.

Budgets: the cloud layers share MODEL_TIMEOUT_SECONDS (8). Ollama has LOCAL_MODEL_TIMEOUT_SECONDS
(45), which is also the turn's deadline when it is in the chain: after a cloud failure it gets
what remains, and a request deadline caps both. The local call runs on `runtime.CHAT_POOL`
(bounded workers and queue), so a 45 s turn never blocks the API; a full queue or an expired
deadline is a timeout like any other and the template answers with a 200.

Ollama uses its native API (POST /api/chat, think=false, format json), not /v1: qwen3 is a
thinking model and /v1 has no `think`. For qwen3 the Ollama system prompt gets `/no_think` (the
Groq prompt stays byte-identical for its prompt cache); `<think>` blocks are stripped; a reply that
is only chain-of-thought is a `reasoning_only` failure, never shown and never retried; a
thinking-only build (a `qwen3:4b` tag without "instruct") goes through raw /api/generate with a
pre-closed think block. Claude uses the Anthropic SDK with the same JSON contract; its key is
loaded only when LLM_MODE=prod. `reasoning_effort` (GROQ_REASONING_EFFORT) is sent only to a
model id containing "gpt-oss", never to Ollama.

`settings.secure_mode` is a bool (`SECURE_MODE=off` → False, `on` → True), so the first test is a
real boolean test, never the truthiness of a string ("off" would be truthy).

The template is always the last resort, outside the chain. In test mode the Claude key is not
loaded at all, so a test can never spend paid tokens. A request goes local when the message
contains a name, phone, CIN, account number, health detail, or raw transaction question.

## Model output and validator

The model returns only this JSON: reply_text, offer_ids, notion_ids. Parse it with a Pydantic
model and retry once on invalid JSON. The validator then checks: every ID is in the facts pack,
every number in the text appears in the fiches sent, the script matches the user's, and there is no
commitment wording (garanti, مضمون, accepté).

## .env variables

    LLM_MODE=test            # test | prod
    SECURE_MODE=off          # off | on  (bool)
    FORCE_PROVIDER=          # empty, groq, local, claude, template  (anything else fails at startup)
    GROQ_API_KEYS=           # comma-separated, any number; read first. Key values never logged: index only
    GROQ_API_KEY=            # single-key fallback when GROQ_API_KEYS is empty
    GROQ_DEMO_KEY_INDEX=     # 1-based key reserved for the pitch (prod: first; test: only once the others are day-exhausted)
    GROQ_WAIT_MAX_S=20       # every key busy: wait at most this for one to free up, inside the request budget
    GROQ_MODEL=openai/gpt-oss-20b   GROQ_REASONING_EFFORT=low   # sent only to gpt-oss ids
    GROQ_STT_MODEL=whisper-large-v3   GROQ_STT_PROMPT=true   # language + finance vocabulary prompt sent to Groq
    WHISPER_MODEL=small      WHISPER_MODEL_TN=      # TN: optional Derja CTranslate2 model, used when the language is "ar"
    WHISPER_DEVICE=cpu       WHISPER_COMPUTE_TYPE=int8
    WHISPER_BEAM_SIZE=5      # clamped 1..5; 5 because local whisper is the fallback (Dalila: 1, primary path)
    WHISPER_WORD_TIMESTAMPS=false  WHISPER_PROMPT=true  WHISPER_SECOND_PASS=true  WHISPER_RETRY_BUDGET_SECONDS=5
    # voice language sent by the UI: tn / ar -> forced "ar"; fr / en -> "auto" (probe fr/ar/en + second pass)
    ANTHROPIC_API_KEY=       CLAUDE_MODEL=claude-haiku-5-5
    OLLAMA_BASE_URL=http://127.0.0.1:11434   OLLAMA_MODEL=qwen3:8b   # native API root: no /v1
    OLLAMA_NUM_CTX=2048   OLLAMA_NUM_PREDICT=192   OLLAMA_KEEP_ALIVE=30m
    MODEL_TIMEOUT_SECONDS=8          # cloud layers (Claude, Groq), the whole step
    LOCAL_MODEL_TIMEOUT_SECONDS=45   # any Ollama step; also the turn's deadline when it is in the chain
    MODEL_FALLBACK=true      # model-assisted routing when the code cannot classify
    DAILY_TOKEN_BUDGET=
    DERJA_LEXICON_PATH=data/derja_lexicon.json
    TUNISIAN_LEXICON_PATH=data/tunisian_lexicon.json
    SHOW_FICTITIOUS=true     # false hides "fictif" sample fiches; flip once the real fiches are in
    UNANSWERED_LOG_PATH=logs/unanswered.jsonl   # scrubbed messages only; logs/ is git-ignored

The values shown are the defaults, and `.env.example` carries them (DAILY_TOKEN_BUDGET=200000).
Only the secrets and user-chosen values are empty there: GROQ_API_KEYS, GROQ_API_KEY, GROQ_DEMO_KEY_INDEX, ANTHROPIC_API_KEY,
GROQ_MODEL, OLLAMA_MODEL, FORCE_PROVIDER. The user fills `.env` (never read, printed or committed
by an agent). `settings.py` strips and maps an empty value back to its default for LLM_MODE,
SECURE_MODE, FORCE_PROVIDER, OLLAMA_BASE_URL, CLAUDE_MODEL, DAILY_TOKEN_BUDGET and both lexicon
paths; keys and user-chosen models stay legitimately empty.

## Roadmap

- Phase 0 — scaffolding, copied modules, the four markdown files
- Phase 1 — make assistant/lang/ import and run under the new paths, with a language-detection test
- Phase 2 — Pydantic models Offre and Notion, knowledge/store.py, 3 fictitious samples of each,
  knowledge/amounts.py (total vs monthly amounts)
- Phase 3 — discovery, template provider, pipeline with an empty provider loop, api.py, guard/pii.py
  (moved up from Phase 5: the unanswered log needs it), tests/test_demo_script.py.
  The demo must work end to end with no model at all. This is the safety net; it cannot be cut.
- Phase 4 — providers/base.py and openai_compat.py on Groq, prompts/system.md, guard/validate.py
  (built and tested offline; the measurement on Groq waits for the key)
- Order from here (changed by the user, 2026-12-05):
  - Phase 4' — React chat UI with voice in and out (frontend/, POST /api/voice/stt and /api/voice/tts);
    in secure mode no audio or text leaves the machine (no browser recognizer, no edge-tts)
  - Phase 5 — Ollama through the same adapter, guard/sensitivity.py, policy.py, pii.py before cloud
    calls. Must survive the network being switched off. Cannot be cut.
  - then the Groq measurement, then Phase 7 — providers/claude.py, native SDK, one paid smoke run
  - golden tests (old Phase 6) are cut

If time runs short we cut from the bottom. Phases 3 and 5 are not negotiable, because they are
what we demonstrate when the network or the tokens fail.
