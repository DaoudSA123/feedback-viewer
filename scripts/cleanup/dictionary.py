"""Leave a GLiNER span visible when every word is an ordinary English or French word.

The lists are normal dictionary words (SCOWL size 60, and Lexique 3.83).
A noun that is only a person's name (Jacob, Florence, Pierre) is left out of
the French list. "Florence Wilson" stays redacted. "Administrative assistant"
is left visible because both words are ordinary words.

Nationality words already listed in the cleanup (syrian, canadian, ...) count
too. SCOWL stores many of those only as capitalized entries, mixed in with names.
"""
import unicodedata
from pathlib import Path

try:
    from .noise_filter import NATIONALITIES, WORD, _norm
except ImportError:
    from noise_filter import NATIONALITIES, WORD, _norm

_DIR = Path(__file__).resolve().parent / "dictionaries"


def _fold(word):
    word = unicodedata.normalize("NFKD", word)
    return "".join(ch for ch in word if not unicodedata.combining(ch))


def _load():
    words = set()
    for path in (_DIR / "en.txt", _DIR / "fr.txt"):
        for line in path.read_text(encoding="utf-8").splitlines():
            word = line.strip().lower()
            if not word or word.startswith("#"):
                continue
            words.add(word)
            folded = _fold(word)
            if folded != word:
                words.add(folded)
    for word in NATIONALITIES:
        words.add(word)
        folded = _fold(word)
        if folded != word:
            words.add(folded)
    return words


_WORDS = _load()


def _known(word):
    if word in _WORDS:
        return True
    folded = _fold(word)
    return folded in _WORDS


def _ordinary_token(token):
    word = _norm(token)
    if len(word) < 2:
        return False
    if _known(word):
        return True
    if "-" in word:
        parts = [part for part in word.split("-") if part]
        return bool(parts) and all(len(part) >= 2 and _known(part) for part in parts)
    return False


def is_ordinary_phrase(span_text):
    """True when every word is an ordinary dictionary word, so the span should stay visible."""
    tokens = WORD.findall(span_text or "")
    return bool(tokens) and all(_ordinary_token(token) for token in tokens)


def drop_ordinary_phrases(entities, text_key="text"):
    return [entity for entity in entities if not is_ordinary_phrase(entity.get(text_key, ""))]
