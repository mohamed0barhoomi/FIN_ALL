# STATE — live progress

Project root (all paths below are absolute): `D:\Hackathon\Hackathon 3 FinAll`
Every command must begin with `Set-Location 'D:\Hackathon\Hackathon 3 FinAll'` — the shell's default folder is a different project and git repo; never run git, rm or a write there.

Last updated: 2026-12-05, end of Phase 0 (plus post-review fixes).

## Current phase

**Phase 0 — DONE.** Next: **Phase 1** (not started).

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

## Next phase: Phase 1 — make assistant\lang\ import and run under the new paths

Work (fix imports and file paths only, never logic — ask the user before any logic change):
1. Write `D:\Hackathon\Hackathon 3 FinAll\assistant\settings.py` (pydantic-settings, reads `D:\Hackathon\Hackathon 3 FinAll\.env`) with at least `derja_lexicon_file` (`DERJA_LEXICON_PATH`, default `data/derja_lexicon.json`) and `tunisian_lexicon_file` (`TUNISIAN_LEXICON_PATH`, default `data/tunisian_lexicon.json`), resolved relative to `D:\Hackathon\Hackathon 3 FinAll`. Empty `.env` values must fall back to the defaults in SPEC.md.
2. `D:\Hackathon\Hackathon 3 FinAll\assistant\lang\derja.py`: repoint its settings import so `settings.derja_lexicon_file` comes from `assistant.settings`.
3. `D:\Hackathon\Hackathon 3 FinAll\assistant\lang\tunisian_lexicon.py`: line 12 hardcodes `PATH = Path(__file__).resolve().parents[1] / 'resources/tunisian_lexicon.json'` (→ nonexistent `assistant\resources\`). Repoint to `settings.tunisian_lexicon_file`.
4. `D:\Hackathon\Hackathon 3 FinAll\assistant\lang\language.py` and `...\assistant\lang\tunisian_lexicon.py`: change only their derja import path.
5. Create `D:\Hackathon\Hackathon 3 FinAll\assistant\lang\advice.py` containing exactly `advice_requested` plus its three module-level regexes `_ADVICE_PHRASE_RE`, `_ADVICE_ARABIC_RE`, `_ADVICE_TOKEN_RE`, copied from `D:\Hackathon\Hackathon 3 FinAll\reference\discovery.py`. Nothing else from discovery.py. Then change the lazy import at `D:\Hackathon\Hackathon 3 FinAll\assistant\lang\conversation_intents.py` line 145 to point at `assistant.lang.advice`.
6. `D:\Hackathon\Hackathon 3 FinAll\assistant\lang\quantities.py` and `D:\Hackathon\Hackathon 3 FinAll\assistant\runtime.py`: pure stdlib, zero internal imports — touch nothing.

**Acceptance test (Phase 1):** a new `D:\Hackathon\Hackathon 3 FinAll\assistant\tests\test_lang.py`, and `.\.venv\Scripts\python.exe -m pytest -q` (run from the project root) all green, with:
- every module in `assistant\lang\` imports (`import assistant.lang.X` for all 6 modules incl. advice);
- the language detector returns exactly `'fr'` for a French sentence and exactly `'en'` for an English sentence — **assert equality, never just "returned something"**, and never `'und'` (that is the silent-failure signature of a missing langdetect);
- a Derja Arabic-script sentence and an Arabizi sentence are each detected as Derja/Arabizi (use whatever labels language.py actually returns — read it first);
- the Tunisian lexicon loads from `D:\Hackathon\Hackathon 3 FinAll\data\` (non-empty), and so does the Derja lexicon;
- `advice_requested` returns True on an advice-seeking phrase and False on a neutral one.

## Commands

    Set-Location 'D:\Hackathon\Hackathon 3 FinAll'
    .\.venv\Scripts\python.exe -m pytest -q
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

## Open questions for the user

- User fills `D:\Hackathon\Hackathon 3 FinAll\.env` themselves (agent never reads it): `GROQ_API_KEY`, `GROQ_MODEL`, `OLLAMA_MODEL` (Phase 5); `ANTHROPIC_API_KEY` only in Phase 7.

## Known issues / traps (read before touching code)

- The session's shell starts in `D:\Hackathon\Hackathon 2 Agentic IA AFI\Travail\afi-agentic_public` (another project, its own git repo). Always `Set-Location 'D:\Hackathon\Hackathon 3 FinAll'` first; the cwd resets after every command.
- Reading `.env` (even by a script that does not print it) is blocked by the agent's permission classifier — intended. To check whether the user filled it, compare `LastWriteTime` only.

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
