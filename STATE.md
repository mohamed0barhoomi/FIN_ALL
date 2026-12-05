# STATE — live progress

Project root (all paths below are absolute): `D:\Hackathon\Hackathon 3 FinAll`
Every command must begin with `Set-Location 'D:\Hackathon\Hackathon 3 FinAll'` — the shell's default folder is a different project and git repo; never run git, rm or a write there.

**2026-12-05 — branche `integration` : étapes 3 et 5 FAITES, 816 passed + 1 skipped.**
- Étape 5 (port) : `API_PORT=8765` / `API_HOST` dans les settings, `python -m assistant` (assistant/__main__.py), alias `/chat` de `/assistant/chat`. Tests : assistant/tests/test_stage5.py.
- Étape 3 (aucun prix) : règle `price_claim` dans assistant/guard/validate.py — « pas cher », « abordable », « gratuit », « coûte », cheap, affordable, rkhis, رخيص… rejetés sauf s'ils sont dans les fiches envoyées ; « Tarif non publié : demandez un devis » reste permis. Raison comptée dans les métriques. Tests : test_price_rule.py.
- Vraie capture micro-assurance : assistant/tests/fixtures/finall_captured_micro.json (agriculteurs, Kairouan : sans catégorie, santé, véhicule). test_captured_micro.py prouve que finall_constructed.json a la même forme (la plateforme n'a ajouté que `kashy_compatible`) et rejoue le flux réel : santé → Enda hospitalisation ; crédit-vie écarté sans prêt ; véhicule → repli sur les assureurs classiques avec le message.
- Bug « voiture » : déjà corrigé depuis l'étape 2 (couvert par le test véhicule ci-dessus).
- Preflight : `check_providers.py --preflight` a une section « demo day » (LLM_MODE, FORCE_PROVIDER, SECURE_MODE, groq, claude, ollama, lexiques suivis par git, graine, cache, edge-tts, port 8765). Aucun réseau dans les tests.
- assistant-ui : deux messages distincts quand la voix du serveur n'est pas utilisée — mode confidentiel (refus 403 ou `secure`) et hors ligne.
- RESTE sur la machine de Hadded/Mohamed : Ollama (OLLAMA_MODELS + modèle servi), test Derja en mode local, test micro réel avec Groq, et avant le pitch : `LLM_MODE=prod`, `FORCE_PROVIDER` vide, `SHOW_FICTITIOUS=false`, vraies fiches notion.

Last updated: 2026-12-05, Part A (A1 STT line, A2 server-first STT, A3 spoken numbers + amount confirmation) done, 279 passed. **Waiting for the user's real-microphone test before Part B** (B1 conversation bugs, B2 avantage fiche type, B3 tone, B4 content lists, B5 demo test rewrite).

**Rollback point before Part A:** bc25963 (246 passed). **Before the Groq key pool:** ea354ff (279 passed).

**FinAll API integration — stage 2 of 5 DONE (products come from the platform), 609 passed + 1 live test skipped.** Rollback before it: 9472c82 (stage 1; before stage 1: f5a3e9c). offres.json and our product filter / ranking are deleted; products come only from recommend_products (assistant/finall/products.py), in the platform's order, never re-ranked. Two passes: microinsurance=true first, then without the flag when the micro pass has nothing for the need (said plainly). Credit-life is dropped unless the visitor mentioned a loan; when shown, its precondition comes first. The micro pass's "Pas une micro-assurance" count is shown with their reason verbatim. Discovery asks category -> governorate -> activity -> income_frequency, no amounts. Credit / savings / wallet -> hors_plateforme. Notions (ours) unchanged. The micro-insurance answers in tests are CONSTRUCTED (assistant/tests/fixtures/finall_constructed.json), not captured: replace them with a real capture when Django runs. After stage 2 (89f45e3, 626 passed): scarcity line once per session; the live smoke test checks the micro response's field names; recommend_products snapshot keyed on the platform's segment with a learned activity table + synonyms + nearest entry; startup preloads FINALL_CACHE_PROFILES (agricultrice:seasonal) x FINALL_CACHE_GOVERNORATES (now Kairouan,Sousse) x 8 categories x micro/regular. Stage 5 port: **8765** (user; 8001 is taken here by another project, 8000 is the friend's Django). Lexicons now tracked in git; a missing / empty one shows in /health as a degraded component (assistant/lexicons.py, 738536c, 632 passed); what must be present: INTEGRATION.md. Offline seed (73cdc68, 641 passed): data/seed/ tracked, read after the git-ignored data/cache/; `.\.venv\Scripts\python.exe -m assistant.finall.promote_seed` copies the cache into it. **data/seed/ is EMPTY (README only)**: capture while Django is up, promote, commit — until then a fresh clone has no offline products. Easiest capture (391ca53, 781 passed): the platform owner runs `python capture_seed.py` (repo root, stdlib only, any Python 3.8+) next to his Django, then commits data/seed/. WAITING for the user's real micro-insurance capture: replace assistant/tests/fixtures/finall_constructed.json with it and rerun, then stage 3 (prices out, cost-word validator rule). Stage 1: assistant/finall/client.py (7 read tools), snapshot in data/cache/, /health finall_api. Live smoke test by hand, once Django runs: `$env:FINALL_LIVE_TESTS='1'; .\.venv\Scripts\python.exe -m pytest -q assistant/tests/test_finall_client.py -k live`. Until stage 5 moves us to :8001, our backend on :8000 collides with their Django: the default FINALL_API_BASE then reaches OUR server, which answers 404 -> "unavailable" (no crash).

**Courtesy phrases set the first-turn style — DONE, 583 passed.** "ahla bik", "marhba", "labes", "sbe7 el khir", "ey", "y3aychek" -> Arabizi on a fresh session; "أهلا بيك" -> Arabic script; "bonjour" -> fr; "hello" -> en; an established style is kept ("ok" in a French session stays French). SPEC wording pending approval.

**Reply length cap — DONE, 550 passed.** MAX_COMPLETION_TOKENS=160, at most three sentences in system.md, validator too_long (2 x the summaries + 40). Live Groq, demo stories: prompt ~660, completion ~110 tokens per call (was 670 + 397). Open: at 160, 4 / 20 gpt-oss calls are cut (400 json_validate_failed -> template); 220 measured 19 / 20. SPEC "Model output and validator" does not yet list too_long (needs approval).

**Six live-run fixes — DONE, 547 passed.** Rollback before them: 40819be (check_providers.py committed separately in 75b6e21). SPEC.md updated with the approved text (previous round + this one). No switch for fixes 1, 2 and 4 (user).
1. Relevance floor: a notion is served only when one of its OWN keywords is in the message; a family-only match gets `notion_absente` (names the missing subject, the family we cover, buttons). "ahkili 3ala les micro assurances" and "chnya lfar9 mabinet micro assurance w assurance 3adiya" no longer return NOT-002.
2. The routing model writes no text: schema = intent, notion_id, categorie (enums). "unclear" + family -> template `clarifier_famille`, in the visitor's style.
3. Any local step (reply or routing) uses LOCAL_MODEL_TIMEOUT_SECONDS; SECURE_MODE=on warms the local model at startup (background thread).
4. One budget across the Groq rotation; DNS failure / connect error / connect timeout marks the network unreachable for 15 s, no other key tried. **Cable-out measured** (real settings, real pool, unreachable host, through the API): DNS failure (cable out) 158 ms to a template reply; connect blackhole (wifi up, no internet) 1.59 s; following turns 10-25 ms (Groq skipped without a call). Ollama not live on :11434 during the measure (404 fast); with Ollama live, the local layer answers instead.
5. Never the same ids twice in a row (same need): `deja_dit` + adjacent notions. The demo's re-recommendation after a changed need is unaffected.
6. Size / quality adjectives (sghira, kbira, rkhisa, ghalia, mlih, petite, small, cheap...) are never the protected thing nor a criterion: "assurance sghira" -> the micro-insurance offer.

**Explain-verbs, keyword normalisation, model-assisted routing fallback — DONE, 535 passed.** Rollback before it: a01b740. Switch: MODEL_FALLBACK=false in .env (one line) restores the previous behaviour exactly.
- Live check against Groq (openai/gpt-oss-20b, strict json_schema with enums): accepted, 0.2-0.5 s per routing; "kifech nab3ath flous l ommi fi sfax" -> besoin/paiement; unreadable sentences -> "unclear" with a question that passed the checks.
- Seen during that check: on network connection errors the Groq key pool tried several keys and returned after 11 s. Fixed by the live-run fix 4 above.

**Providers wired: Ollama (native API), Claude (prod), chain per mode, /health layers — DONE, 497 passed.** Rollback before it: 6f94cdd.

Measured on this laptop (RTX 3050 6 GB, i7-13650HX, 32 GB), one real turn through pipeline.handle_turn, native /api/chat, think=false, /no_think, format json:
- qwen3:8b: cold 10.0 s (model load), warm 3.1 s (fr), 3.1 s (en), 4.1 s (arabizi), 4.6 s (Derja, Arabic script); 60-90 tokens; 5 / 5 accepted by the validator. Placement 25% CPU / 75% GPU (5.7 GB does not fit in 6 GB VRAM).
- qwen3:4b (this tag is the Thinking-2507 build): through /v1 it failed 8 / 8 (invalid_json, 242-334 tokens of reasoning). Not to be used.
- LOCAL_MODEL_TIMEOUT_SECONDS=45 leaves about 4x margin over the cold turn on this machine.
- Derja-in-Arabic-script quality of qwen3:8b is weak (mixed Latin "كREDIT" passed the 70% Arabic check). Not tonight.

Before going on stage:
- `.env` must say: OLLAMA_BASE_URL=http://127.0.0.1:11434 (no /v1; a stale /v1 is stripped anyway), OLLAMA_MODEL=qwen3:8b, GROQ_MODEL=openai/gpt-oss-20b. The agent did not edit .env (never read; it was open in the editor).
- The Ollama app on :11434 cannot see the models. `C:\Users\medra\.ollama` is a junction to `D:\AI_Data\Ollama_Models`; the files are intact (qwen3:8b, qwen3:4b, 7.2 GB), but the server logs "bad manifest ... cannot find the path specified" since 2026-12-04 21:49 and `ollama list` is empty. A second server started with OLLAMA_MODELS=`D:\AI_Data\Ollama_Models\models` sees both models (that is how the measurement was made, on :11435, now stopped). Fix: set the user variable OLLAMA_MODELS to that path and restart the Ollama app. /health `layers.ollama.model_pulled` tells the truth either way.
- Groq models llama-3.3-70b-versatile and llama-3.1-8b-instant were SHUT DOWN in August 2026: never use them as a fallback. GROQ_MODEL=openai/gpt-oss-20b (reasoning model: GROQ_REASONING_EFFORT=low, sent only to gpt-oss ids).

**Substring rule anchored to the token end — DONE, 452 passed.**

**Part B approvals applied — DONE, 445 passed** (rollback before it: 5519e0d). SPEC.md updated (approved text + avantage template-only invariant + single-button guard); 13 choices approved; avantage list cut to 4 in FICHE_TEMPLATE.md; single-button guard ("n7eb assurance voiture" -> honest no-match); keyword glued inside a longer token matches (نفكريدي -> كريدي).

Known limits, accepted, NOT for tonight:
- English replies show avantage gain / cost (and summaries) in French: fiches have no en field.
- Offer pieces ("Carte d'identité nationale"...) stay French inside Arabic / Arabizi next steps.

**Part B (B1-B5) — DONE, 429 passed** (rollback before it: e7209cc).

**Local prompt + anti-echo, auto language for fr/en voice, full second pass — DONE, 349 passed** (rollback before it: 7ccf6c4). Measured "نحب كريدي": see DECISIONS (prompt fixes 3 of 4 synthetic clips; the short female-voice clip stays wrong: "نفكريدي").

**Whisper settings + two-model switch + Groq prompt — DONE, 327 passed** (rollback before it: 624a2de). WHISPER_* in .env, applied on backend restart. Local latency (this machine, synthetic clips): beam 1 1.9-2.2 s, beam 5 2.2-3.1 s (word timestamps on), 1.9-2.6 s (off). WHISPER_MODEL_TN empty: the hook exists.

**Groq key pool (assistant/providers/keypool.py) — DONE offline, 312 passed.** GROQ_API_KEYS (comma-separated), GROQ_DEMO_KEY_INDEX (pitch key: kept back in LLM_MODE=test, first in prod), GROQ_WAIT_MAX_S. /health -> groq_keys shows the count and each index's state. The user pastes the keys into .env; the agent never reads it. **Before the pitch: set LLM_MODE=prod** so the reserved key goes first.

## Current phase

**Phase 0–3 — DONE (accepted). Groq model step — BUILT, tested offline, NOT measured on Groq** (no key yet). **Order changed by the user:** Phase 4' frontend chat with voice (DONE, awaiting the user's screen review) → local model + router + secure mode → Groq measurement → Claude. Golden tests are cut.

Groq, when the key is filled: run `.\.venv\Scripts\python.exe -m assistant.measure_groq`, write the per-style result here (Arabizi especially), and drop a failing style from MODEL_STYLES in .env — a measured result, not a defect. Until GROQ_API_KEY and GROQ_MODEL are both set, chain() is empty and every reply is the template.

**Rollback point (last green commit, no model at all):** a09b84f. If anything after it breaks the demo: `git checkout a09b84f -- assistant/` and rerun `pytest -q`.

The demo works end to end with no model: `D:\Hackathon\Hackathon 3 FinAll\assistant\tests\test_demo_script.py` is the guard — **keep it green until the demo.** Since stage 2 it plays the farmer story (Kairouan, seasonal income, health -> pr-mae-sahtek, the contract's captured answer) in 4 languages, typed and by button, plus the education stories (credit notion then hors_plateforme, cash avantage then wallet notion). Stage 4 adds the agency turn.

Before the real demo (user): fill the real fiches, run the pre-flight check, then set `SHOW_FICTITIOUS=false` in `.env` (the line is in `.env.example`; add it to `.env` by hand — the agent never touches `.env`), restart, and check `/health` shows `"show_fictitious": false`.

**Rollback point before Phase 4' (frontend + voice):** ebb8db0 (205 passed).

Run the demo screen (two shells, both starting with `Set-Location 'D:\Hackathon\Hackathon 3 FinAll'`):

    .\.venv\Scripts\python.exe -m uvicorn assistant.api:app --port 8000 --host 127.0.0.1
    Set-Location frontend; npx vite --port 5173 --host 127.0.0.1      # then open http://127.0.0.1:5173

## Known limits (accepted, not tonight)

- **Groq (chat, Whisper and the key pool) is tested offline only** (SDK through a MockTransport): no key yet. With the key, record a real Derja question and compare with the local path.
- Spoken number words are amounts now (Part A3). Not covered: "nkhalles miya fel chhar" (no unit) is not read as monthly unless a question is pending — same as digits.
- **Local STT on short synthetic Arabizi audio is poor** (edge-tts, whisper small, forced ar): "nheb kridi" -> "نفكر إيديي"; the longer "نحب كريدي باش نبدا مشروع" -> "نحبك ريدي..." (now fixed to نحب كريدي); "خمسة مية دينار" -> "5 مئة دينارن" -> 500. Real voices and Groq still to measure.
- **Voice, measured (before the fixes below):** faster-whisper small transcribes a synthetic Derja sentence "نحب كريدي ب ثلاثة آلاف دينار" as "نحن كريد بثلاثة ألف دينارن", which the pipeline does not understand (French: exact). Chrome's recognizer (ar-TN) is used outside secure mode; in secure mode whisper small is the only path. Options, not done: finance STT corrections in our own module (كريد -> كريدي…), or whisper "medium" (slower on CPU). Measure with real voices on the demo laptop.
- Arabizi replies are read by the ar-TN voice after Dalila's arabizi_to_arabic, which transliterates only part of the words (the rest is read as Latin).
- In secure mode the browser voice is restricted to voices installed on the device (`localService`); with no local voice for the language the reply stays written. Chrome on Windows usually has local fr/en voices; Arabic depends on the installed Windows voices.
- Before an offline / secure-mode demo, run one /api/voice/stt call while online: the first load downloads whisper small (~0.5 GB) into the Hugging Face cache.
- PyAV is pinned `av<19`: faster-whisper 1.2.1 passes `metadata_errors` to av.open(), removed in PyAV 19 (found by the real smoke run).

- **No `resume_en`.** English visitors get English framing sentences + the French summary, with one line saying the detail is in French. Adding resume_en = 30 more hand-written fields.
- **Duration filter not implemented:** `Need.duree_mois` vs `Offre.duree_min_mois` / `duree_max_mois` (the fiche fields exist; the filter does not).
- `3 snin` (years in Derja) is not parsed as a duration by quantities.py.
- PII: `anonymize_text` is the verbatim Dalila port. It misses a name after "je m appelle" written without an apostrophe; its name regex can swallow up to 5 following words (over-scrubbing, safe direction).
- Sessions are in memory: a server restart forgets every conversation.
- `contexte` is used only when the message is otherwise not understood ("chnowa hedha" + the fiche on screen → that fiche).
- **Phase 8 frontend must cap the input at 2000 characters** and show a friendly message: a longer message gets a raw HTTP 422 from the server (correct server-side, ugly on screen).
- "n7eb assurance voiture" offers the only protection the catalogue has ("sa77a"). Should say "nothing in the catalogue protects that" instead; needs a vocabulary of things we do NOT cover (review MINOR, open).
- "ey" / "oui" in answer to "Chnowa t7eb t7mi?" still falls through to "I didn't understand" (review MINOR; the question is now single, but a yes is not an answer to it).
- Unsupported-language detection is marker-based outside the languages language.py already names (de, es, it...): Turkish is caught by its verb suffix -iyor/-uyor and a few words, Portuguese by a few words. A Turkish sentence with none of them still falls to French.
- A negative amount ("-500") answering the amount question gets "I didn't understand", not the question again.

## Phase 4 — what it consumes from Phase 3 (pinned)

- `assistant/pipeline.py`: `PROVIDERS` list and `_generate(pack, style)`: each provider gets the `FactsPack` and the reply style and returns a `template.Reply` (reply_text, offer_ids, notion_ids, choices, fictif_ids) or raises; the template answers when the list is empty or every provider fails. `ChatResponse.provider` must then carry the provider that actually answered (today always "template").
- The template's `fictif_ids` / fictitious text marker rule must hold for model replies too (the validator should enforce it).
- `ChatRequest.secure` is accepted and ignored: Phase 5 wires it into `policy.chain`.

## Finished and how it was verified

Phase 0 — scaffolding:
- Folder tree from `D:\Hackathon\Hackathon 3 FinAll\SPEC.md` created; empty `__init__.py` in `D:\Hackathon\Hackathon 3 FinAll\assistant\` and in its `providers\`, `knowledge\`, `guard\`, `lang\`, `tests\`. `D:\Hackathon\Hackathon 3 FinAll\assistant\prompts\` and `D:\Hackathon\Hackathon 3 FinAll\frontend\` hold only `.gitkeep`.
- Copied, unmodified, from `D:\dev\hackatons\agentic_ai_AFI` (source is read-only, never modify it):
  - `D:\dev\hackatons\agentic_ai_AFI\backend\services\{quantities,derja,language,tunisian_lexicon,conversation_intents}.py` → `D:\Hackathon\Hackathon 3 FinAll\assistant\lang\`
  - `D:\dev\hackatons\agentic_ai_AFI\backend\services\runtime.py` → `D:\Hackathon\Hackathon 3 FinAll\assistant\runtime.py`
  - `D:\dev\hackatons\agentic_ai_AFI\backend\services\{egress,learning,router,discovery}.py` → `D:\Hackathon\Hackathon 3 FinAll\reference\`
  - `D:\dev\hackatons\agentic_ai_AFI\data\derja_lexicon.json`, `D:\dev\hackatons\agentic_ai_AFI\backend\resources\tunisian_lexicon.json`, `D:\dev\hackatons\agentic_ai_AFI\backend\resources\TUNISIAN_LEXICON_SOURCES.txt` → `D:\Hackathon\Hackathon 3 FinAll\data\`
  - `TUNISIAN_LEXICON_SOURCES.txt` also copied to `D:\Hackathon\Hackathon 3 FinAll\TUNISIAN_LEXICON_SOURCES.txt` (tracked; `data\` is git-ignored).
- `D:\Hackathon\Hackathon 3 FinAll\.env.example` holds the non-secret defaults with `GROQ_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_MODEL`, `OLLAMA_MODEL`, `FORCE_PROVIDER` empty. `D:\Hackathon\Hackathon 3 FinAll\.env` is a copy of it (user fills the keys). `.gitignore`, `requirements.txt` written.
- `D:\Hackathon\Hackathon 3 FinAll\.venv` created with Python 3.14.7; `pip install -r requirements.txt` succeeded fully (uvicorn[standard] included, no fallback needed).
- Verified: `langdetect` in the venv detects `fr` and `en` correctly; `pytest -q` → 2 passed (`D:\Hackathon\Hackathon 3 FinAll\assistant\tests\test_scaffold.py`, file-presence check).
- git repo initialised on `main` in `D:\Hackathon\Hackathon 3 FinAll`; `core.autocrlf=input` (repo-local).

Phase 1 — `assistant\lang\` imports and runs under the new paths (imports/paths only, no logic changed):
- New `D:\Hackathon\Hackathon 3 FinAll\assistant\settings.py`: Dalila config.py shape (`PROJECT_ROOT = Path(__file__).resolve().parent.parent`, absolute `env_file`, path properties `derja_lexicon_file` / `tunisian_lexicon_file`). Holds every SPEC .env variable. A before-validator maps `""` to the default for `llm_mode`, `secure_mode`, `derja_lexicon_path`, `tunisian_lexicon_path` only; keys, models and `force_provider` stay legitimately empty.
- The 5 `backend.*` imports repointed: `derja.py` (settings → `assistant.settings`, quantities → `assistant.lang.quantities`), `language.py` and `tunisian_lexicon.py` (derja → `assistant.lang.derja`), `conversation_intents.py` line 145 lazy import → `assistant.lang.advice`. `tunisian_lexicon.py` `PATH` now `settings.tunisian_lexicon_file`. `language.py` docstring line 8 reworded (comment only).
- New `D:\Hackathon\Hackathon 3 FinAll\assistant\lang\advice.py`: `advice_requested` + `_ADVICE_TOKEN_RE`, `_ADVICE_ARABIC_RE`, `_ADVICE_PHRASE_RE`, copied verbatim from `reference\discovery.py` lines 172-212.
- Verified: `grep -rn "backend\." assistant/` → zero hits. `pytest -q` → 18 passed (`assistant\tests\test_lang.py`: 6 module imports, lexicon paths `.exists()`, empty-env fallback, exact `fr`/`en`, langdetect not `und`, Derja arabic → `('tn','arabic')`, Arabizi → `('tn','arabizi')`, both lexicons non-empty, advice True/False). Also checked from `C:\` with PYTHONPATH: lexicon paths resolve to the project's `data\`.

Post-Phase-1 blocker fixes (SPEC changes approved by user, logged in DECISIONS.md):
- `secure_mode: bool = False` (was a string: bool("off") is True → every request would have gone local). `.env` keeps `SECURE_MODE=off`.
- `llm_mode: Literal["test","prod"]`, `force_provider: Literal["","groq","local","claude","template"]`; the before-validator `.strip()`s and maps `""` to the default for `llm_mode`, `secure_mode`, `force_provider`, `ollama_base_url`, `claude_model`, `daily_token_budget` and both lexicon paths. A bad value fails at startup with a ValidationError.
- SPEC.md: router bool note, need/slot list (`montant_total_dt`, `montant_mensuel_dt`, `duree_mois`), `knowledge/amounts.py` in folder tree and Phase 2 roadmap.
- Verified: `pytest -q` → 27 passed (new: secure_mode off/on/empty/" on ", bad LLM_MODE/FORCE_PROVIDER raise, stripping, empty infra values → defaults). Real `.env` loads: `test False ''`.

Phase 2 — knowledge layer (`assistant\lang\` untouched):
- `D:\Hackathon\Hackathon 3 FinAll\assistant\knowledge\amounts.py`: `extract_amounts(text)` over `parse_quantities` (not edited). A periodicity marker after the amount (the parser sometimes swallows `par ` or `/` into the span, so span tail + following text are read together) or before it (`mensualité de`, `kol chhar`, `كل شهر`) makes it monthly, whatever the parser's kind. Non-monthly `unit_price_m2` is dropped. Durations: months, years×12; days ignored. A bare `mois` after an amount is NOT a marker (`10 000 DT mois de mars` stays a total). An annual amount (`par an`) yields no slot.
- `D:\Hackathon\Hackathon 3 FinAll\assistant\knowledge\store.py`: models `Source`, `Conditions`, `Offre`, `Notion` (all `extra="forbid"`, source mandatory), `Need`, `FactsPack`; strict loader listing every bad fiche by id (`python -m assistant.knowledge.store` checks the files); `filter_offres`, `search_notions`, `build_facts`.
  - Filtering: an unstated need field never excludes; an unfilled fiche field never excludes either (not applicable, not counted). Monthly need vs `prime_dt_mois` / `mensualite_min_dt` only; total need vs `montant_min_dt..montant_max_dt` only. Empty `public_cible` / `conditions.regions` = everyone.
  - Ranking: satisfied stated criteria desc → band width asc (only when a total is stated; otherwise a band would buy rank) → id. Top 8.
  - Notions: query and each mot-clé go through `normalize_tunisian_query`; token sets of `normalized_text` and of `canonical_fr_ar` (accents folded, Arabic article `ال` stripped); a mot-clé matches if one of its forms is a subset of the query tokens. Top 2 by matched mots-clés, then id.
- `D:\Hackathon\Hackathon 3 FinAll\assistant\knowledge\offres.json`, `...\notions.json`: 3 + 3 samples, all `"fictif": true`, "Institution Démo A/B/C", `source.url: null`; every number in a résumé is in the fiche's fields.
- `D:\Hackathon\Hackathon 3 FinAll\assistant\knowledge\FICHE_TEMPLATE.md`: schema in French, full example offer + notion, blank templates, rules (source mandatory, `null` not `0`, monthly vs total, no commitment wording).
- `D:\Hackathon\Hackathon 3 FinAll\assistant\settings.py`: model_validator blanks `anthropic_api_key` when `llm_mode == "test"`.
- Verified: `pytest -q` → 47 passed. `D:\Hackathon\Hackathon 3 FinAll\assistant\tests\test_knowledge.py` covers the four STATE sentences, no m² leak, samples fictitious/sourced, source-less and misspelled fiches rejected, empty need → all 3, missing fields never exclude, monthly never vs total, no-match → `empty` pack, 12 matches → 8 by id regardless of file order, neutral ranking (reversed input → same order), Arabizi `chnowa el kridi?` and Arabic `شنوة الكريدي؟` → NOT-001, `chnia el 9ardh` → NOT-001 via the lexicon bridge only, Claude key blanked in test mode and kept in prod.

Post-Phase-2 fixes (user review):
- Loading degrades, never dies: `_load` returns `(valid, rejects)`; bad fiche skipped, duplicate id rejects every copy, unreadable file → 0 fiches. stderr line at import (`[fiches] offres: N loaded, M REJECTED | ...` + one line per reject; ASCII, `errors="replace"`, never raises). `fiches_report()` for /health. `python -m assistant.knowledge.store` strict, exit 1 on any reject.
- amounts: Arabizi monthly adjectives (chahria, chahri, chhari, shahri, shahria, ch-hari) before/after; other periodicities (semaine, trimestre, annee, "N mois") → neither amount slot, `periodicite_autre` set; "tous les 3 mois" is not a duration. Known parser limit: `3 snin` (years in Derja) is not parsed as a duration by quantities.py.
- `Offre.duree_min_mois` / `duree_max_mois` added (ordered-band validator), in the samples (OFF-002: 6-36) and FICHE_TEMPLATE.md. No filter yet.
- SPEC.md Data shapes, /health `fiches` section, amounts contract updated; DECISIONS.md records the completeness-ranking choice as deliberate.
- Verified (post-Phase-2): `pytest -q` → 69 passed (new: 9 chahria variants, the 4 periodicity sentences, frequency ≠ duration, month name ≠ periodicity, duration band order, one good + one broken fiche → 1 loaded + 1 reported, duplicate ids, unreadable/missing file, bot keeps answering with a broken file and reports it, pre-flight exit 1 / 0).

Phase 3 — working chatbot with no model (`assistant\lang\` untouched):
- `D:\Hackathon\Hackathon 3 FinAll\assistant\guard\pii.py`: `anonymize_text` + its regexes + `_normalize_unicode_digits` + `_scrub_unlabeled_person_match`, copied verbatim (by script) from `reference\learning.py`; nothing else.
- `D:\Hackathon\Hackathon 3 FinAll\assistant\knowledge\discovery.py`: `extract` (type, sous_type, profil, region among the 24 gouvernorats, age — whose "35 ans" is removed before amounts so it is not a duration —, amounts, need verb, question marker), `classify_turn` (besoin > notion rule, choice buttons, topic inheritance, small talk/off-topic via Dalila's `conversation_intents.classify`), `merge` (latest wins; product-family change drops family slots), `missing` (per-family discriminators, 2-question cap), `notion_categorie`. Lexicons folded like query tokens.
- `D:\Hackathon\Hackathon 3 FinAll\assistant\providers\template.py`: replies in fr/en/ar/arabizi (framing) with the 3-way summaries; tie rule (3+ → two "sans ordre de préférence" + what would separate them); fictitious marker in text + `fictif_ids`; insurance question offers only protections present in the catalogue; no commitment wording.
- `D:\Hackathon\Hackathon 3 FinAll\assistant\pipeline.py`: `ChatRequest` / `ChatResponse` (contract), in-memory sessions (2 h TTL, 2000 max, 10 turns of history), `resolve_style` (short/low-confidence messages keep the session's style), `handle_turn`, `safe_turn` (always-reply boundary), scrubbed `log_unanswered`, `catalogue`, empty `PROVIDERS` loop.
- `D:\Hackathon\Hackathon 3 FinAll\assistant\api.py`: POST /assistant/chat, GET /catalogue, GET /health (status, llm_mode, secure_mode, show_fictitious, providers, fiches), CORS, last-resort exception handler.
- `store.py`: `Need.sous_type`, `show_fictitious` param on filter/search/build_facts (None = settings), `FactsPack.ex_aequo`, `count_ex_aequo`, public `query_tokens`. `settings.py`: `show_fictitious`, `unanswered_log_path`, `cors_origins`. `.gitignore`: `logs/`. `.env.example`: `SHOW_FICTITIOUS=true`. FICHE_TEMPLATE.md: values the bot recognises (public_cible, insurance `type` tokens, regions).
- Verified: `pytest -q` → 99 passed. `test_demo_script.py` (4 languages × 3 turns: notion NOT-001 → amount question → OFF-002 with source, institution, fictitious marker, expected lang/script each turn). `test_api.py`: forced exception → 200 + apology in fr/arabizi/arabic, empty message, contract keys, `secure` accepted, /health fields, /catalogue flag, request-beats-definition, buttons drive the flow, unknown → working buttons, 2-question cap, off-topic, contexte, 4-way tie → 2 shown + narrowing hint, unique best alone, English framing + French detail, MSA → derja summary, fictitious marker, flag off → no fiche, unanswered log scrubbed (no phone, no name, session id kept) for both unknown and no-match. Tests never write to the real `logs/` (`assistant\tests\conftest.py`). Manual: real uvicorn on port 8765 → /health and a chat turn OK, startup `[fiches]` line printed.

Post-Phase-3 review (user adversarial pass; Phase 3 accepted):
- BLOCKER bare number: `discovery.consume_answer` (Dalila pattern: interpret a short answer ONLY against the pending question) + `amounts.bare_amount` (Dalila `_BARE`, plus k / mille / alef / ألف / آلاف, Arabic-Indic digits, optional unit and period). The pending question decides total (montant_credit) vs monthly (montant_epargne, assurance_quoi, par_mois); an explicit "fel chhar" wins. `amounts.normalize_amount_text` also makes "3 alef dinar", "ألف دينار", "٣٠٠٠ دينار" parse in full sentences. A digits-only message keeps the session's reply style.
- Amount questions now carry buttons (`template.amount_choices`): up to 3 amounts that at least one visible offer accepts (samples: 500 / 3000 / 5000 DT), labelled per style, read back by `consume_answer`. No matching offer → no button.
- One thing per question: "9addeh t7eb tetsallef?" and "Chnowa t7eb t7mi?" (the "wala 9addeh ... fel chhar?" halves removed), so a bare answer has one meaning.
- MAJOR unsupported language: `pipeline.foreign_language` — language.py's verdict trusted for a named list (de tr es it pt nl ru ...; never so/tl/id/cy, which short Arabizi gets), plus word cues when language.py falls back to fr with no French cue. Reply in English naming Derja (Arabic script or Arabizi), Arabic, French, English; no slot extracted, nothing recommended; logged (scrubbed) as `langue_non_supportee`. langdetect rejected as a second opinion: "oui merci" → pt 0.86.
- MAJOR negative amounts: an amount ≤ 0, or preceded by a minus sign (not a range dash), is ignored as not stated.
- Verified: `pytest -q` → 164 passed. `test_demo_script.py` now 4 languages × 3 ways to play turn 3 (with unit / bare number — "3000", "٣٠٠٠", "3 mille" / the amount button's own label). New tests: 9 bare answers, the question decides total vs monthly, a bare number with no pending question is not an amount, every amount button leads to an offer, one question mark per discovery question, 5 unsupported sentences → English + no offer + logged, 8 supported short messages not taken for foreign, -500 ignored, bare_amount accept/reject tables, thousands words and signs in full sentences, a range dash is not a minus.

Phase 4 (Groq model step; scope agreed with the user, six additions):
- `assistant/providers/base.py` (Provider protocol: complete(system, user, timeout) -> Completion; ProviderError(reason); ModelOutput JSON), `assistant/providers/openai_compat.py` (openai 3.63 SDK, checked with inspect; max_retries=0; 429 -> rate_limit, timeout -> timeout, connection/5xx -> transport, other 4xx -> http_error), `assistant/prompts/system.md`, `assistant/generation.py` (prompt, retry policy, deadline, counters), `assistant/guard/validate.py`, `assistant/metrics.py`, `assistant/measure_groq.py`.
- Code still decides: `template.plan()` picks the shown offers (tie rule included) for template AND model; `template.compose()` wraps the model's body in the code-owned frame (ids, source line + fictitious marker per fiche, disclaimer, buttons).
- Validator: ids exactly the shown ones (bad_id); commitment wording; script (ar: >= 70% Arabic letters; fr/en/arabizi: language.py must read fr/en/tn) — never loosened; numbers whitelisted = every number in the fiches sent + the visitor's stated amounts + integers <= 10 + the current year; Arabizi letter-digits (n7eb, 3ardh) are not numbers.
- Prompt minimum: only the shown fiches (<= 3); per offer id, nom, institution, categorie, non-null amount fields, the one summary in the visitor's script; resume_arabizi as `exemple_de_style` for Arabizi. MODEL_TIMEOUT_SECONDS=8 bounds the whole step, retry included.
- Retry once only for invalid JSON or transport; content failure, 429, timeout, 4xx -> template at once.
- Observability: GET /health `model` (calls, retries, accepted, rejected by reason, by style, tokens today), `providers`, `force_provider`, `model_styles`; logs/usage.jsonl one row per call (provider, model, prompt/completion tokens, latency, outcome); pytest prints a one-line model-step summary.
- Guarantees: FORCE_PROVIDER=template -> chain() empty (exact no-model demo); conftest forces it for every test, so no test reaches the network. MODEL_STYLES lists the styles the model may write.
- Verified: `pytest -q` -> 205 passed (41 new in test_model.py, incl. the real SDK through an httpx2 MockTransport for 200/429/5xx/4xx/timeout). Mutation check: removing the script check fails 3 tests, removing the small-integer whitelist fails 2.

Phase 4' — frontend chat with voice (order changed by the user):
- `frontend/` Vite 6 + React 18, plain CSS: message list, input capped at 2000 (maxLength + slice, so the 422 cannot be reached), offer cards and notion cards with source chips drawn from offer_ids/notion_ids + GET /catalogue (source lines hidden from the bubble when cards are shown), RTL bubbles for Arabic script, choices as buttons sending their own label, provider badge, "exemple fictif" badge from fictif_ids, language selector (auto/tn/fr/en/ar), read-aloud toggle, replay button, secure-mode badge.
- Copied from Dalila: `lib/voiceResult.js`, `i18n/languages.js` (verbatim); `hooks/useVoice.js` and http/transcribe/synthesize of `services/api.js` (adapted: browser recognizer first, MediaRecorder -> /api/voice/stt as fallback and on recognizer network errors; silence detection, 30 s cap, speech queue, autoplay replay kept).
- Backend `assistant/voice.py` + routes in `assistant/api.py`: POST /api/voice/stt reads the request body in memory with a 10 MB cap and parses the multipart with the stdlib email parser (Starlette's UploadFile spools > 1 MB to a temp file on disk); faster-whisper small, cpu int8, language=None, vad_filter, then derja.clean_stt_tunisian_terms; one transcription at a time (STT_BUSY after 15 s); model loaded lazily, warmed in a background thread at startup (STT_WARMUP). POST /api/voice/tts: edge-tts MP3, in-memory LRU (128) keyed by (voice, sha256(text)); voices tn ar-TN-ReemNeural, ar ar-SA-ZariyahNeural, fr fr-FR-DeniseNeural, en en-US-JennyNeural; Arabizi transliterated for the Tunisian voice.
- Privacy: secure mode (SECURE_MODE=on, or the request's `secure`) -> the frontend never uses the browser recognizer (MediaRecorder to our faster-whisper only), never asks edge-tts, and speaks only with local browser voices; the backend refuses /api/voice/tts with 403. Also `pipeline.chain(secure)` returns no cloud provider in secure mode (nothing typed goes to Groq; Phase 5 adds the local model). Microphone consent asked once (localStorage), stating where the audio goes (Google for the browser recognizer, our server otherwise) and that it is not kept, plus where read-aloud text goes.
- Verified: `pytest -q` -> 221 passed (test_voice.py: audio in memory only — Starlette's SpooledTemporaryFile made to fail —, oversized audio 413 before transcription, bad requests, busy/failed reported, TTS mp3, TTS refused in secure mode and for a secure request without calling edge-tts, browser fallback on TTS failure, Arabizi transliterated, voices, LRU cache bounded; test_model.py: secure mode -> no cloud provider). `npm run build` OK. Live run through the Vite proxy: demo 3 turns (bare "3000" -> OFF-002), real edge-tts 1.3 s, real faster-whisper 3.3 s, TTS 403 in secure.

Post-Phase-4' fix 1 — speech to text, server first (user's instruction reversed: Chrome's single-language recognizer turned Tunisian speech into French phonetics):
- Frontend: MediaRecorder -> /api/voice/stt first, as in Dalila; the browser recognizer only where MediaRecorder does not exist, never in secure mode. The UI language (tn|ar|fr|en) and `secure` go with the audio. Consent stored per path (finall.micConsent.v2.<path>) and names the active path: Groq (external) or our server; the path label shows while recording.
- Backend `voice.transcribe(audio, lang_hint, secure)`: a) groq_whisper (default STT_PROVIDER): Groq /audio/transcriptions, GROQ_STT_MODEL=whisper-large-v3, same key, 25 MB max, language forced "ar" for tn/ar (fr/en forced too; auto only without a hint), in-memory file tuple; b) local faster-whisper when secure, STT_PROVIDER=faster_whisper, no key, or Groq failing (429, unreachable, any HTTP error — no immediate retry), language forced likewise; response carries stt_path and fallback_reason. /health gains stt_provider and stt_path.
- FINANCE_STT_FIXES (voice.py, after clean_stt_tunisian_terms), measured with whisper small on edge-tts ar-TN sentences (synthetic voice): كريد/كريجي -> كريدي, واثكريدي -> هو الكريدي, دينارن/ديناره/دينارا -> دينار, صحيحي -> صحي, في الشهري -> في الشهر. Heard right, no rule: قرض توفير محفظة مية ألف. نحب -> نحن left alone (a real word). Forcing "ar" changed nothing on these samples.
- Verified: `pytest -q` -> 246 passed (Groq path with the language field for tn/ar/fr/en, no language without a hint, 429/503/401/unreachable -> local with the reason and no retry, secure request / secure setting / STT_PROVIDER=faster_whisper / no key never reach Groq, endpoint passes lang and secure, /health stt_path, 10 fix cases incl. untouched words). Live through the proxy (local path, no key): synthetic "نحب كريدي بثلاثة آلاف دينار" -> OFF-002, "نحب تأمين صحي" -> OFF-001, French -> OFF-002, about 1.3 s each.

## Commands

    Set-Location 'D:\Hackathon\Hackathon 3 FinAll'
    .\.venv\Scripts\python.exe -m pytest -q
    # has the user filled the Groq key? (prints a boolean, never the value; never read .env itself)
    .\.venv\Scripts\python.exe -c "from assistant.settings import settings; print(bool(settings.groq_api_key))"
    # app:
    .\.venv\Scripts\python.exe -m uvicorn assistant.api:app --reload --port 8000

## Files touched so far (all under D:\Hackathon\Hackathon 3 FinAll)

- `D:\Hackathon\Hackathon 3 FinAll\START_HERE.md`, `...\SPEC.md`, `...\STATE.md`, `...\DECISIONS.md`
- `D:\Hackathon\Hackathon 3 FinAll\.env.example`, `...\.env` (never read/commit), `...\.gitignore`, `...\requirements.txt`, `...\TUNISIAN_LEXICON_SOURCES.txt`
- `D:\Hackathon\Hackathon 3 FinAll\assistant\__init__.py`, `...\assistant\{providers,knowledge,guard,lang,tests}\__init__.py`, `...\assistant\prompts\.gitkeep`, `...\frontend\.gitkeep`
- `D:\Hackathon\Hackathon 3 FinAll\assistant\runtime.py`, `...\assistant\lang\{quantities,derja,language,tunisian_lexicon,conversation_intents}.py` (copied, untouched)
- `D:\Hackathon\Hackathon 3 FinAll\reference\{egress,learning,router,discovery}.py` (copied, untouched)
- `D:\Hackathon\Hackathon 3 FinAll\data\{derja_lexicon.json,tunisian_lexicon.json,TUNISIAN_LEXICON_SOURCES.txt}` (copied, git-ignored)
- `D:\Hackathon\Hackathon 3 FinAll\assistant\tests\test_scaffold.py`
- Phase 1: `D:\Hackathon\Hackathon 3 FinAll\assistant\settings.py`, `...\assistant\lang\advice.py`, `...\assistant\tests\test_lang.py` (new); `...\assistant\lang\{derja,language,tunisian_lexicon,conversation_intents}.py` (imports/paths only)
- Phase 2: `D:\Hackathon\Hackathon 3 FinAll\assistant\knowledge\{amounts.py,store.py,offres.json,notions.json,FICHE_TEMPLATE.md}`, `...\assistant\tests\test_knowledge.py` (new); `...\assistant\settings.py` (test-mode key blanking)
- Post-Phase-3: `D:\Hackathon\Hackathon 3 FinAll\assistant\knowledge\{amounts.py,discovery.py}`, `...\assistant\{pipeline.py,providers\template.py}`, `...\assistant\tests\{test_api.py,test_demo_script.py,test_knowledge.py}`, SPEC.md, DECISIONS.md, STATE.md
- Phase 3: `D:\Hackathon\Hackathon 3 FinAll\assistant\{api.py,pipeline.py}`, `...\assistant\guard\pii.py`, `...\assistant\knowledge\discovery.py`, `...\assistant\providers\template.py`, `...\assistant\tests\{conftest.py,test_api.py,test_demo_script.py}` (new); `...\assistant\knowledge\store.py`, `...\assistant\settings.py`, `...\assistant\tests\test_knowledge.py`, `...\.gitignore`, `...\.env.example`, `...\assistant\knowledge\FICHE_TEMPLATE.md` (changed)

## Open questions for the user

- User fills `D:\Hackathon\Hackathon 3 FinAll\.env` themselves (agent never reads it): `GROQ_API_KEYS` (or `GROQ_API_KEY`), `GROQ_DEMO_KEY_INDEX`, `GROQ_MODEL`, `OLLAMA_MODEL` (Phase 5); `ANTHROPIC_API_KEY` only in Phase 7.

## Known issues / traps (read before touching code)

- The session's shell starts in `D:\Hackathon\Hackathon 2 Agentic IA AFI\Travail\afi-agentic_public` (another project, its own git repo). Always `Set-Location 'D:\Hackathon\Hackathon 3 FinAll'` first; the cwd resets after every command.
- Reading `.env` (even by a script that does not print it) is blocked by the agent's permission classifier — intended. To check whether the user filled a key, use the app-level boolean command under Commands (never the file).

Verified against the Dalila source:
- `D:\Hackathon\Hackathon 3 FinAll\assistant\lang\conversation_intents.py` lazily imports `advice_requested` from `backend.services.discovery` (line 145). Fix: Phase 1 step 5 above (new `assistant\lang\advice.py`, 3 regexes + 1 function only).
- `D:\Hackathon\Hackathon 3 FinAll\assistant\lang\derja.py` reads its lexicon via `settings.derja_lexicon_file` → repoint at `assistant.settings` / `D:\Hackathon\Hackathon 3 FinAll\data\`.
- `D:\Hackathon\Hackathon 3 FinAll\assistant\lang\tunisian_lexicon.py` line 12 hardcodes `parents[1] / 'resources/tunisian_lexicon.json'` → must use `settings.tunisian_lexicon_file` (`TUNISIAN_LEXICON_PATH`).
- `D:\Hackathon\Hackathon 3 FinAll\assistant\lang\language.py` line 31 lazily imports `langdetect.detector_factory` inside `try/except Exception` returning `('und', 0.0)`. Missing package = silent degradation, not a crash. langdetect==1.0.9 is in requirements and verified working; Phase 1 tests must assert exact `'fr'`/`'en'`.
- `quantities.py` and `runtime.py`: pure stdlib, zero internal imports — copy untouched, no fixes needed. `derja.py` and `tunisian_lexicon.py` are the only modules needing a settings path; `language.py` and `tunisian_lexicon.py` need only their derja import path changed.
- `D:\Hackathon\Hackathon 3 FinAll\reference\egress.py` depends on `anonymize_text` from `reference\learning.py`, which drags in the database and ontology. In Phase 5, extract only `anonymize_text` and its regexes into `D:\Hackathon\Hackathon 3 FinAll\assistant\guard\pii.py`. Never import from `reference\`.
- Dalila's frontend `ChatPanel.jsx` is tied to voice, accessibility and app-state code. Phase 8 writes a fresh small chat in `D:\Hackathon\Hackathon 3 FinAll\frontend\` instead.
- `D:\Hackathon\Hackathon 3 FinAll\data\` is git-ignored: a fresh clone has no lexicons; copy them again from the Dalila source paths above. `test_scaffold.py` fails loudly if they are missing.

Notes for later phases:
- **Phase 4 and 7 — SDK versions:** the installed SDKs are major versions newer than what a model is likely to remember: openai 3.63.0, anthropic 2.17.0, fastapi 0.165.1, pydantic 2.14.4, httpx 0.29.0 (httpx2 2.18.0 also present). Before writing either provider adapter, check the installed package's real API with `.\.venv\Scripts\python.exe -c` plus `inspect` / `help` rather than writing remembered syntax. Do not pin or downgrade anything: the install works.
- The AFI curated lexicon (`D:\Hackathon\Hackathon 3 FinAll\data\derja_lexicon.json`) is industrial-land vocabulary (terrain, lot, zone, hypothèque). We reuse only the domain-neutral machinery: elongation collapse, Arabizi variants, protected spans, quantity parsing. Finance terms (crédit, prime, épargne, garant, taux, wallet, nano-crédit) are absent. In Phase 2, add them in a separate project lexicon file. **Never edit the AFI lexicon.**
- `D:\Hackathon\Hackathon 3 FinAll\data\tunisian_lexicon.json` is CC BY-SA 4.0 (adapted from Derja.Ninja); `TUNISIAN_LEXICON_SOURCES.txt` must stay next to it.
- Python 3.14 contingency (not triggered): if a wheel fails for uvicorn[standard], fall back to plain uvicorn and record it here. Do not hunt for compiler toolchains.
