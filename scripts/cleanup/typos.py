"""One-edit misspellings of the hardcoded cleanup words.

A token counts as a listed word when it is the same letters with one mistake:
a swapped pair, a wrong letter, a doubled letter dropped, or (for longer words)
one letter added or removed. Ordinary dictionary words are not treated as
misspellings, so a real word that happens to be one letter off stays as it is.
"""
import re
import unicodedata

_LETTERS = "abcdefghijklmnopqrstuvwxyz"
_LATIN = re.compile(r"^[a-z]+(?:-[a-z]+)*$")
# Names that are one edit from a list word and are not in the ordinary dictionary.
# They stay redacted. Occupation-shaped surnames are not in this set.
_KEEP_AS_NAMES = {
    "albert", "bernard", "christian", "germain", "gilbert",
    "herbert", "humbert", "jordan", "lambert", "norbert", "robert", "thierry",
}


def fold(word):
    word = unicodedata.normalize("NFKD", word.lower())
    return "".join(ch for ch in word if not unicodedata.combining(ch))


def _edits(word, *, sub_from, insert_from, delete_from):
    """One swapped pair, plus a wrong, extra, or missing letter past the length cutoffs.

    A wrong letter on a 5-letter word turns "names" into "james" and "clerk" into "clark",
    so substitutions start later unless the caller lowers sub_from (acronyms).
    """
    splits = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    out = set()
    out.update(left + right[1] + right[0] + right[2:] for left, right in splits if len(right) > 1)
    out.update(left + right[1:] for left, right in splits if len(right) > 1 and right[0] == right[1])
    if len(word) >= sub_from:
        out.update(
            left + letter + right[1:]
            for left, right in splits
            if right
            for letter in _LETTERS
            if letter != right[0]
        )
    if len(word) >= insert_from:
        out.update(left + letter + right for left, right in splits for letter in _LETTERS)
    if len(word) >= delete_from:
        out.update(left + right[1:] for left, right in splits if right)
    out.discard(word)
    return out


def add_typos(
    bucket,
    skip,
    *,
    min_len=5,
    sub_from=6,
    insert_from=6,
    delete_from=6,
):
    """Add one-edit variants of words already in bucket. skip is left untouched."""
    from .dictionary import _DICT_WORDS

    bases = set()
    for word in bucket:
        folded = fold(word)
        if len(folded) >= min_len and _LATIN.fullmatch(folded):
            bases.add(folded)
    extra = []
    for word in bases:
        for variant in _edits(
            word, sub_from=sub_from, insert_from=insert_from, delete_from=delete_from
        ):
            if len(variant) < min_len or not _LATIN.fullmatch(variant):
                continue
            if variant in skip or variant in _KEEP_AS_NAMES or variant in _DICT_WORDS:
                continue
            extra.append(variant)
    bucket.update(extra)
