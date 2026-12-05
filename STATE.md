# STATE — live progress

Project root (all paths below are absolute): `D:\Hackathon\Hackathon 3 FinAll`
Every command must begin with `Set-Location 'D:\Hackathon\Hackathon 3 FinAll'` — the shell's default folder is a different project and git repo; never run git, rm or a write there.

Last updated: 2026-12-05, end of Phase 1 + post-Phase-1 blocker fixes.

## Current phase

**Phase 0 — DONE. Phase 1 — DONE (accepted by user).** Next: **Phase 2** (not started; wait for the user's go).

## Phase 2 — required deliverables (from SPEC roadmap + user)

- Pydantic models `Offre` and `Notion`, `assistant\knowledge\store.py`, 3 fictitious samples of each (SPEC.md roadmap).
- **`D:\Hackathon\Hackathon 3 FinAll\assistant\knowledge\amounts.py`** — a thin finance adapter over `parse_quantities`. **Do NOT edit `assistant\lang\quantities.py`.**
  - Call the parser, then re-read each item's raw span in context: if a periodicity marker follows or is attached (`par mois`, `/mois`, `mensuel`, `fel chhar`, `f chhar`, `شهري`, `في الشهر`, `chaque mois`, `monthly`), the amount is a MONTHLY amount, whatever kind the parser assigned — including `unit_price_m2`. Otherwise a `total_budget` stays a total.
  - Returns two distinct slots, `montant_total_dt` and `montant_mensuel_dt`, plus `duree_mois` from the parser's durations.
  - `unit_price_m2` must never reach the facts pack: our domain has no square metres.
  - Why: the parser (verified by the user) mislabels recurring money:

        "prime 12 dinars par mois"           -> kind=unit_price_m2, unit=DT/m², value=12
        "assurance sante 25 DT/mois"         -> kind=unit_price_m2, unit=DT/m², value=25
        "najem nkhalles 300 dinar fel chhar" -> kind=total_budget, value=300
        "crédit de 10 000 DT sur 24 mois"    -> total_budget=10000 + duration 24 months (correct)

  - **Phase 2 tests must cover exactly these four sentences**, asserting the corrected slots: 12 → mensuel, 25 → mensuel, 300 → mensuel, 10000 → total with duree_mois=24.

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
