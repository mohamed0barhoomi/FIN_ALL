"""Phase 0 smoke test: the scaffolding and copied files are in place."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

EXPECTED = [
    "assistant/runtime.py",
    "assistant/lang/quantities.py",
    "assistant/lang/derja.py",
    "assistant/lang/language.py",
    "assistant/lang/tunisian_lexicon.py",
    "assistant/lang/conversation_intents.py",
    "reference/egress.py",
    "reference/learning.py",
    "reference/router.py",
    "reference/discovery.py",
    "data/derja_lexicon.json",
    "data/tunisian_lexicon.json",
    "TUNISIAN_LEXICON_SOURCES.txt",
    ".env.example",
]


def test_expected_files_exist():
    missing = [p for p in EXPECTED if not (ROOT / p).is_file()]
    assert not missing, f"missing: {missing}"


def test_lexicon_attribution_next_to_data():
    assert (ROOT / "data/TUNISIAN_LEXICON_SOURCES.txt").is_file()
