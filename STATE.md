# STATE — live progress

Project root (all paths below are absolute): `D:\Hackathon\Hackathon 3 FinAll`
Every command must begin with `Set-Location 'D:\Hackathon\Hackathon 3 FinAll'` — the shell's default folder is a different project and git repo; never run git, rm or a write there.

Last updated: 2026-12-05, end of Phase 2 + post-Phase-2 fixes.

## Current phase

**Phase 0 — DONE. Phase 1 — DONE (accepted). Phase 2 — DONE (accepted) + post-review fixes.** Next: **Phase 3 — agree its scope with the user BEFORE writing any code.**

SPEC.md "Data shapes" is up to date (approved). The fiche schema is frozen tonight: the teammate types the real fiches from `D:\Hackathon\Hackathon 3 FinAll\assistant\knowledge\FICHE_TEMPLATE.md`.

## Phase 3 — what it consumes from Phase 2 (pinned)

- `from assistant.knowledge.store import Need, FactsPack, build_facts, fiches_report` — `build_facts(intent, need, *, lang, script, query="")` returns a `FactsPack` (intent, lang, script, need, offers 0-8 `Offre`, notions 0-2 `Notion`, property `empty`).
- `fiches_report()` → `{"offres": {"chargees", "rejetees", "rejets": [{"id", "reason"}]}, "notions": {...}}` — put it as the `fiches` section of GET /health (user requirement).
- `from assistant.knowledge.amounts import extract_amounts` — `extract_amounts(text)` → `montant_total_dt`, `montant_mensuel_dt`, `duree_mois`, `periodicite_autre`; merge the first three into `Need`. If `periodicite_autre` is set, discovery should ask "c'est par mois ?" (never convert it).
- `Need.type` is one of `paiement|epargne|credit|assurance` and is compared with `Offre.categorie`.
- **Not implemented yet:** filtering on `Need.duree_mois` against `Offre.duree_min_mois` / `duree_max_mois` (the fiche fields exist; the filter does not).
- Filtering/ranking/notion-search rules are in the docstring of `D:\Hackathon\Hackathon 3 FinAll\assistant\knowledge\store.py`.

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
- Verified: `pytest -q` → 69 passed (new: 9 chahria variants, the 4 periodicity sentences, frequency ≠ duration, month name ≠ periodicity, duration band order, one good + one broken fiche → 1 loaded + 1 reported, duplicate ids, unreadable/missing file, bot keeps answering with a broken file and reports it, pre-flight exit 1 / 0).

## Commands

    Set-Location 'D:\Hackathon\Hackathon 3 FinAll'
    .\.venv\Scripts\python.exe -m pytest -q
    # has the user filled the Groq key? (prints a boolean, never the value; never read .env itself)
    .\.venv\Scripts\python.exe -c "from assistant.settings import settings; print(bool(settings.groq_api_key))"
    # app (from Phase 3 on; D:\Hackathon\Hackathon 3 FinAll\assistant\api.py does not exist yet):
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

## Open questions for the user

- User fills `D:\Hackathon\Hackathon 3 FinAll\.env` themselves (agent never reads it): `GROQ_API_KEY`, `GROQ_MODEL`, `OLLAMA_MODEL` (Phase 5); `ANTHROPIC_API_KEY` only in Phase 7.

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
