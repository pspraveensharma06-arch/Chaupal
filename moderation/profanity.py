"""Profanity filter for English, Hinglish (romanised Hindi) and Hindi (Devanagari).

Catches common disguises: capitals, leetspeak (@ for a, 0 for o...), stretched letters
("chuuutiya") and dotted/spaced spellings ("c.h.u.t.i.y.a"). Extend the lists as needed;
it errs on the side of fewer false positives (short words only match whole tokens).
"""
import re
import unicodedata

# Whole-token matches (after normalising)
LATIN_WORDS = {
    # English
    "fuck", "fucker", "fucking", "fck", "shit", "bitch", "bastard", "asshole", "dick", "cunt",
    "slut", "whore", "motherfucker", "retard",
    # Hinglish
    # ("bc"/"mc" are very common Hinglish abuse; remove them if they block real use like "300 BC")
    "mc", "bc", "bsdk", "bkl", "chutiya", "chutiye", "chutia", "chootiya", "gandu", "gaandu", "gaand",
    "bhosdi", "bhosdike", "bhosadi", "randi", "randwa", "harami", "haramkhor", "lund", "lauda",
    "lavda", "laude", "lodu", "jhaant", "chodu", "kutiya", "bhadwa", "bhadwe", "chinal",
}
# Prefix roots: any token starting with these (long enough not to hit normal words)
LATIN_ROOTS = ("madarchod", "maderchod", "madarchot", "behenchod", "bahenchod", "bhenchod", "benchod",
               "behnchod", "chutiy", "bhosd", "fuck", "motherf", "randib", "gandmar")
# Devanagari: substring matches (avoid short roots that sit inside normal words, e.g. लंडन)
DEVANAGARI = ("मादरचोद", "बहनचोद", "बहेनचोद", "भेनचोद", "चूतिया", "चुतिया", "गांडू", "गाँडू",
              "भोसड़ी", "भोसडी", "रंडी", "हरामी", "हरामखोर", "लौड़ा", "लौडा", "भड़वा", "कुतिया", "चोदू")

LEET = str.maketrans({"@": "a", "4": "a", "3": "e", "1": "i", "!": "i", "0": "o", "$": "s", "5": "s", "7": "t"})
SEPARATED = re.compile(r"\b(?:[a-z][\s._\-*]){3,}[a-z]\b")


def _collapse(word):
    return re.sub(r"(.)\1+", r"\1", word)


LATIN_COLLAPSED = {_collapse(w) for w in LATIN_WORDS}
ROOTS_COLLAPSED = tuple(_collapse(r) for r in LATIN_ROOTS)


def _latin_tokens(text):
    t = unicodedata.normalize("NFKC", text).lower().translate(LEET)
    # join "c.h.u.t.i.y.a" / "f u c k" into single tokens
    t = SEPARATED.sub(lambda m: re.sub(r"[\s._\-*]", "", m.group(0)), t)
    return [_collapse(tok) for tok in re.findall(r"[a-z]+", t)]


def contains_profanity(text):
    if not text:
        return False
    norm = unicodedata.normalize("NFC", text)
    if any(w in norm for w in DEVANAGARI):
        return True
    for tok in _latin_tokens(text):
        if tok in LATIN_COLLAPSED or tok.startswith(ROOTS_COLLAPSED):
            return True
    return False
