"""Post-processing rules that widen GLiNER name spans so no part of the name is left visible.

1. Whole words: a span that stops mid-word is widened to the full word. This only applies to
   scripts that put spaces between words (Latin, Cyrillic, Greek). It is skipped for Chinese,
   Japanese, Korean, Arabic and syllabics, where it would swallow the surrounding sentence,
   particles or attached prefixes.
2. "Last, First": when a flagged surname starts the comment (or follows ":" or "("),
   the given name after the comma is included ("Tremblay, Marie" -> whole thing).
3. Initials: a lone initial right before a flagged surname is included ("J. Smith").

Usage, after drop_noise():
    entities = extend_names(text, entities)   # each entity needs 'start' and 'end'
"""
import re

NOT_A_NAME = {"she", "he", "i", "je", "il", "elle", "please", "merci", "thanks", "the", "and", "et"}

def _spaced_letter(ch):
    """Letters from scripts that separate words with spaces: Latin, Greek, Cyrillic, plus digits."""
    o = ord(ch)
    return (ch.isalnum() and (o < 0x0370 or 0x0370 <= o <= 0x052F)) or ch in "'’-"

def _whole_words(text, a, b):
    if a < len(text) and not _spaced_letter(text[a]):      # flag starts in a non-spaced script
        return a, b
    while a > 0 and _spaced_letter(text[a - 1]):
        a -= 1
    while b < len(text) and _spaced_letter(text[b]) and _spaced_letter(text[b - 1]):
        b += 1
    return a, b

def _last_comma_first(text, a, b):
    # Require capitalized given-name tokens so verbs like "needs" / "called" are not swallowed.
    # Still allows multi-part given names: "Tremblay, Marie José".
    m = re.match(
        r",\s*([^\W\d_][\w'’\-]*(?:\s+[^\W\d_][\w'’\-]*)?)",
        text[b:],
    )
    if m and re.match(r"[\w.\-]*@", text[b + m.start(1) :]):  # "Name, jean.tremblay@..." is an email
        m = None
    if m:
        parts = m.group(1).split()
        if any(not p[:1].isupper() for p in parts):
            # Fall back to the first capitalized token only (if any).
            m1 = re.match(r",\s*([^\W\d_][\w'’\-]*)", text[b:])
            if m1 and m1.group(1)[:1].isupper():
                m = m1
            else:
                m = None
    if m and m.group(1).split()[0].lower() not in NOT_A_NAME:
        if a == 0 or text[:a].rstrip().endswith((":", "(", "\n")):
            b += m.end()
    return a, b

def _initial(text, a):
    m = re.search(r"(?:^|\s)([^\W\d_])\.\s*$", text[:a])
    return m.start(1) if m else a

def extend_names(text, entities):
    out = []
    for e in entities:
        a, b = _whole_words(text, e["start"], e["end"])
        a, b = _last_comma_first(text, a, b)
        a = _initial(text, a)
        out.append(dict(e, start=a, end=b, text=text[a:b]))
    return out
