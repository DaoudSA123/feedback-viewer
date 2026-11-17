"""Post-filters for GLiNER person spans.

Full cleanup, used in the earlier tests:
  entities = drop_ordinary_phrases(extend_names(text, drop_noise(entities)))

Production cleanup keeps a short never-redact list (pronouns, Government of
Canada acronyms and form numbers), widens names, then leaves a phrase visible
when every word is in the English or French dictionary:
  entities = apply_gliner_prod_cleanup(text, entities)
"""

from __future__ import annotations

import re

from .dictionary import drop_ordinary_phrases
from .name_rules import extend_names
from .noise_filter import (
    FORM_NUMBER,
    GC_ACRONYMS,
    ID_LIKE,
    WORD,
    _norm,
    drop_noise,
)
from .pronoun_filter import is_pronoun


def apply_gliner_cleanup(
    text: str, entities: list[dict], *, keep_occupation_surnames: bool = True
) -> list[dict]:
    """Drop pronoun/role/noise spans, widen remaining names, then drop ordinary-word phrases.

    keep_occupation_surnames keeps a bare "Driver" or "Parent" redacted, because
    those words are also last names. Set it false to treat them as occupations.
    """
    return drop_ordinary_phrases(
        extend_names(text, drop_noise(entities, keep_occupation_surnames=keep_occupation_surnames))
    )


def _protected_token(word: str) -> bool:
    return (
        word in GC_ACRONYMS
        or is_pronoun(word)
        or word.isdigit()
        or bool(FORM_NUMBER.match(word))
        or bool(ID_LIKE.fullmatch(word))
    )


def drop_short_never_redact(entities: list[dict], text_key: str = "text") -> list[dict]:
    """Drop pronouns, form numbers, id-like tokens, and Government of Canada acronyms.

    Does not use the job, family, or nationality lists, and does not trim words
    off the front of a name.
    """
    out = []
    for entity in entities:
        span = entity[text_key]
        if is_pronoun(span) or not span.strip():
            continue
        if span.strip() in {"Im"}:
            out.append(entity)
            continue
        stripped = span.strip()
        if (
            FORM_NUMBER.match(stripped)
            or ID_LIKE.fullmatch(stripped)
            or re.fullmatch(r"[\d\W]+", stripped)
            or re.fullmatch(r"[^\W\d_]", stripped, re.U)
        ):
            continue
        words = list(WORD.finditer(span))
        if not words:
            continue
        if all(_protected_token(_norm(word.group())) for word in words):
            continue
        out.append(entity)
    return out


def apply_gliner_prod_cleanup(text: str, entities: list[dict]) -> list[dict]:
    """Production path: short never-redact list, widen names, then the dictionary."""
    widened = extend_names(text, drop_short_never_redact(entities))
    return drop_ordinary_phrases(widened, dictionary_only=True)
