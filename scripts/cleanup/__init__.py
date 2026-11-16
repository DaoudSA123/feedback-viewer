"""Post-filters for GLiNER person spans.

Pipeline after the model returns entities:
  entities = drop_ordinary_phrases(extend_names(text, drop_noise(entities)))
"""

from __future__ import annotations

from .dictionary import drop_ordinary_phrases
from .name_rules import extend_names
from .noise_filter import drop_noise


def apply_gliner_cleanup(text: str, entities: list[dict]) -> list[dict]:
    """Drop pronoun/role/noise spans, widen remaining names, then drop ordinary-word phrases."""
    return drop_ordinary_phrases(extend_names(text, drop_noise(entities)))
