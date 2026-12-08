"""Leave a GLiNER span visible when every word is an ordinary English or French word.

The lists are normal dictionary words (SCOWL size 60, and Lexique 3.83).
A noun that is only a person's name (Jacob, Florence, Pierre) is left out of
the French list. "Florence Wilson" stays redacted. "Administrative assistant"
is left visible because both words are ordinary words.

Nationality words already listed in the cleanup (syrian, canadian, ...) count
too, and so do place names (ottawa, kenya, toronto) and service brands
(bcservices, interac). SCOWL stores many of
those only as capitalized entries, mixed in with names.
"""
import unicodedata
from pathlib import Path

_DIR = Path(__file__).resolve().parent / "dictionaries"


def _token_tools():
    try:
        from .noise_filter import WORD, _norm
    except ImportError:
        from noise_filter import WORD, _norm
    return WORD, _norm


def _fold(word):
    word = unicodedata.normalize("NFKD", word)
    return "".join(ch for ch in word if not unicodedata.combining(ch))


def _read_lists():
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
    return words


def _with_nationalities(words, nationalities):
    extra = set(words)
    for word in nationalities:
        extra.add(word)
        folded = _fold(word)
        if folded != word:
            extra.add(folded)
    return extra


_DICT_WORDS = _read_lists()
_WORDS = None


def _phrase_words(dictionary_only):
    """Nationalities are read lazily so typo variants added at import are included."""
    global _WORDS
    if dictionary_only:
        return _DICT_WORDS
    if _WORDS is None:
        from .noise_filter import NATIONALITIES, PLACES, SERVICES

        _WORDS = _with_nationalities(_DICT_WORDS, NATIONALITIES | PLACES | SERVICES)
    return _WORDS


def _known(word, words):
    if word in words:
        return True
    return _fold(word) in words


def _ordinary_token(token, words):
    _, _norm = _token_tools()
    word = _norm(token)
    if len(word) < 2:
        return False
    if _known(word, words):
        return True
    if "-" in word:
        parts = [part for part in word.split("-") if part]
        return bool(parts) and all(len(part) >= 2 and _known(part, words) for part in parts)
    return False


def is_ordinary_phrase(span_text, *, dictionary_only=False):
    """True when every word is an ordinary dictionary word, so the span should stay visible.

    dictionary_only skips the hand-written nationality list and uses the
    English and French dictionary files alone.
    """
    words = _phrase_words(dictionary_only)
    word_pattern, _ = _token_tools()
    tokens = word_pattern.findall(span_text or "")
    return bool(tokens) and all(_ordinary_token(token, words) for token in tokens)


def drop_ordinary_phrases(entities, text_key="text", *, dictionary_only=False):
    return [
        entity
        for entity in entities
        if not is_ordinary_phrase(entity.get(text_key, ""), dictionary_only=dictionary_only)
    ]
