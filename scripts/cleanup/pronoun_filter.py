"""Pronoun filter for GLiNER (or any NER) person-name predictions.

Drops a predicted span when the whole span is a pronoun that is not already an
ordinary English or French word (usted, im, le mien). Those dictionary pronouns
stay in the dictionary files and are not listed here.
Spans that contain a pronoun inside a longer name ("J. Smith", "Elle Tremblay")
are kept, because only exact whole-span matches are removed.

Use it right after the model returns its entities, before redaction:

    entities = model.predict_entities(text, labels, threshold=0.5)
    entities = drop_pronouns(entities)
"""
import re

PRONOUNS = {
    # French possessives that are not dictionary lines
    "le mien", "la mienne", "le tien", "la tienne", "le sien", "la sienne",
    # Typing shortcut seen in feedback
    "im",
    # Other languages common in Canada (I / me / we / you / he / she)
    "usted", "él", "nosotros", "nosotras", "ustedes",                 # Spanish
    "você",                                                              # Portuguese
    "ich", "wir", "dich",                                              # German
    "noi",                                                                     # Italian
    "tayo", "ikaw", "siya", "sila",                                    # Tagalog
    "saya", "aku",                                                             # Indonesian / Malay
    "chúng tôi",                                                              # Vietnamese
    "أنا", "نحن", "أنت", "هو", "هي",                              # Arabic
    "من", "ما", "تو", "او",                                                    # Persian
    "میں", "ہم", "آپ",                                                         # Urdu
    "मैं", "हम", "आप",                                                          # Hindi
    "ਮੈਂ", "ਅਸੀਂ", "ਤੁਸੀਂ",                                                       # Punjabi
    "நான்", "நாங்கள்", "நீங்கள்",                                                 # Tamil
    "我", "我们", "我們", "你", "您", "他", "她",                                   # Chinese
    "저", "나", "우리", "제가", "내가",                                             # Korean
    "私", "わたし", "僕", "ぼく", "俺", "私たち", "我々", "あなた", "彼", "彼女",          # Japanese
    "ᐅᕙᖓ", "ᐅᕙᒍᑦ", "ᐃᓕᑦ", "ᐃᓕᔅᓯ",                                                # Inuktitut
    "я", "мы", "ты", "вы", "он", "она", "мене", "ми",                           # Russian / Ukrainian
}

# Left OUT on purpose because they are also given names, surnames or name parts:
# ella, el, io, mi, er, sie, ma, du (surname), mir, mich, lei (given name), anh, em,
# ka, ako, kita, and French "ma"/"ta" (also the surnames Ma and Ta). Better to over-redact these than to leave a name visible.
# Kept redacted even though it looks like a pronoun: "Im" (capital I) is also a Korean surname.
CASE_SENSITIVE_KEEP = {"Im"}

def _clean(s):
    # Lowercase, fold accents, and strip surrounding punctuation: "J'" -> "j", "I," -> "i"
    from .typos import fold

    return fold(re.sub(r"^[\W_]+|[\W_]+$", "", s.strip().lower()))

def _prepare_pronouns():
    from .typos import add_typos, fold

    extra = {fold(word) for word in PRONOUNS}
    PRONOUNS.update(extra)
    add_typos(PRONOUNS, set(PRONOUNS))


_prepare_pronouns()


def is_pronoun(span_text):
    if span_text.strip() in CASE_SENSITIVE_KEEP:
        return False
    return _clean(span_text) in PRONOUNS

def drop_pronouns(entities, text_key="text"):
    """entities: list of dicts with the span text under text_key (GLiNER uses 'text')."""
    return [e for e in entities if not is_pronoun(e[text_key])]
