"""Post-filters for GLiNER person spans.

Full cleanup, used in the earlier tests:
  entities = drop_ordinary_phrases(extend_names(text, drop_noise(entities)))

Production cleanup keeps a short never-redact list (pronouns, Government of
Canada acronyms, federal and provincial service names, and form numbers),
widens names, then leaves a phrase visible when every word is in the English
or French dictionary:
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
    SERVICES,
    WORD,
    _norm,
    _service_hits,
    _short_letter_span,
    drop_noise,
)
from .pronoun_filter import is_pronoun


def apply_gliner_cleanup(text: str, entities: list[dict]) -> list[dict]:
    """Drop pronoun/role/noise spans, widen remaining names, then drop ordinary-word phrases.

    Job words are left visible even when the same word is also a surname
    ("Cook", "Farmer", "Crane").
    """
    return drop_ordinary_phrases(extend_names(text, drop_noise(entities)))


def _protected_token(word: str) -> bool:
    return (
        word in GC_ACRONYMS
        or word in SERVICES
        or is_pronoun(word)
        or word.isdigit()
        or bool(FORM_NUMBER.match(word))
        or bool(ID_LIKE.fullmatch(word))
    )


def drop_short_never_redact(entities: list[dict], text_key: str = "text") -> list[dict]:
    """Drop pronouns, form numbers, id-like tokens, service names, and Government of Canada acronyms.

    A multi-word service name ("Service Canada", "BC Services Card") is dropped
    when every word belongs to that name. Does not use the job, family, or
    nationality lists, and does not trim words off the front of a name.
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
            or _short_letter_span(stripped)
        ):
            continue
        words = list(WORD.finditer(span))
        if not words:
            continue
        norms = [_norm(word.group()) for word in words]
        service = _service_hits(norms)
        if all(_protected_token(norms[i]) or service[i] for i in range(len(norms))):
            continue
        out.append(entity)
    return out


def apply_gliner_prod_cleanup(text: str, entities: list[dict]) -> list[dict]:
    """Production path: short never-redact list, widen names, then the dictionary."""
    widened = extend_names(text, drop_short_never_redact(entities))
    return drop_ordinary_phrases(widened, dictionary_only=True)
