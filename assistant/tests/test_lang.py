"""Phase 1 acceptance: assistant/lang imports and runs under the new paths."""

import importlib

import pytest

from assistant.settings import PROJECT_ROOT, Settings, settings

LANG_MODULES = ["quantities", "derja", "language", "tunisian_lexicon", "conversation_intents", "advice"]


@pytest.mark.parametrize("name", LANG_MODULES)
def test_lang_module_imports(name):
    importlib.import_module(f"assistant.lang.{name}")


def test_lexicon_paths_exist():
    assert settings.derja_lexicon_file.exists(), settings.derja_lexicon_file
    assert settings.tunisian_lexicon_file.exists(), settings.tunisian_lexicon_file
    assert settings.derja_lexicon_file.parent == PROJECT_ROOT / "data"
    assert settings.tunisian_lexicon_file.parent == PROJECT_ROOT / "data"


def test_empty_env_values_fall_back_to_defaults(monkeypatch):
    for key in ("DERJA_LEXICON_PATH", "TUNISIAN_LEXICON_PATH", "LLM_MODE", "SECURE_MODE", "FORCE_PROVIDER", "GROQ_MODEL"):
        monkeypatch.setenv(key, "")
    s = Settings(_env_file=None)
    assert s.derja_lexicon_path == "data/derja_lexicon.json"
    assert s.tunisian_lexicon_path == "data/tunisian_lexicon.json"
    assert s.llm_mode == "test"
    assert s.secure_mode == "off"
    assert s.force_provider == ""  # legitimately empty, must stay empty
    assert s.groq_model == ""
    assert s.derja_lexicon_file.exists()


def test_detects_french_exactly():
    from assistant.lang.language import detect_language_and_script
    assert detect_language_and_script("Bonjour, je voudrais ouvrir un compte d'épargne pour mon fils.")["lang"] == "fr"


def test_detects_english_exactly():
    from assistant.lang.language import detect_language_and_script
    assert detect_language_and_script("Hello, I would like to open a savings account for my son.")["lang"] == "en"


def test_langdetect_backend_is_live():
    # 'und' is the silent-failure signature of a missing langdetect
    from assistant.lang.language import _broad_language
    assert _broad_language("Bonjour, je voudrais ouvrir un compte d'épargne pour mon fils.")[0] == "fr"


def test_detects_derja_arabic_script():
    from assistant.lang.language import detect_language_and_script
    r = detect_language_and_script("نحب نعمل كريدي باش نشري ماكينة خياطة، قداش لازمني؟")
    assert (r["lang"], r["script"]) == ("tn", "arabic")


def test_detects_arabizi():
    from assistant.lang.language import detect_language_and_script
    r = detect_language_and_script("n7eb na3mel krid bech nechri machina, 9addeh lazemni?")
    assert (r["lang"], r["script"]) == ("tn", "arabizi")


def test_tunisian_lexicon_loads_non_empty():
    from assistant.lang import tunisian_lexicon
    assert tunisian_lexicon.PATH == settings.tunisian_lexicon_file
    data, index, _ = tunisian_lexicon._index()
    assert data["entries"] and index


def test_derja_lexicon_loads_non_empty():
    from assistant.lang import derja
    lex = derja._load_lexicon()
    assert lex["arabizi_to_ar"]


def test_advice_requested():
    from assistant.lang.advice import advice_requested
    assert advice_requested("chnoua ra2yek, a3tini nasi7a") is True
    assert advice_requested("What do you recommend?") is True
    assert advice_requested("Mon compte est ouvert depuis mars.") is False
