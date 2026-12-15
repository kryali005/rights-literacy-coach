"""Match writer names across scripts and spellings (PRD R19), with rules, not AI.

The same writer can appear as "अरिजीत सिंह" on one record and "Arijit Singh" on another, or as "김민수",
"Kim Min-su" and "Minsoo Kim". These rules say when two names may be the same person. They only flag a
possible match for the artist to confirm; they never decide that a record is right or wrong.

Supported: Latin letters, Indian scripts (Devanagari, Tamil, Gurmukhi and others, through anyascii),
Korean Hangul and Japanese kana. Japanese kanji have several readings that need a dictionary, so kanji
names are reported as "can't compare" and the artist is asked to type the Latin spelling too.
"""

from __future__ import annotations

import re
import unicodedata
from itertools import permutations

from anyascii import anyascii
from rapidfuzz import fuzz

from .normalize import norm, variant_key

SAME, VARIANT, DIFFERENT, UNKNOWN = "same", "variant", "different", "unknown"

# Common Korean family names and their usual Latin spellings. Hangul is romanized one syllable at a time,
# so 이 comes out as "i" while most people write it "Lee", "Yi" or "Rhee".
KOREAN_SURNAMES = {
    "김": ("kim", "gim"), "이": ("lee", "yi", "rhee", "li", "i"), "박": ("park", "pak", "bak"),
    "최": ("choi", "choe"), "정": ("jung", "jeong", "chung"), "강": ("kang", "gang"), "조": ("cho", "jo"),
    "윤": ("yoon", "yun"), "장": ("jang", "chang"), "임": ("lim", "im", "rim"), "한": ("han",),
    "오": ("oh", "o"), "서": ("seo", "suh"), "신": ("shin", "sin"), "권": ("kwon", "gwon"),
    "황": ("hwang",), "안": ("ahn", "an"), "송": ("song",), "류": ("ryu", "yoo", "yu"), "유": ("yoo", "yu"),
    "전": ("jeon", "jun", "chun"), "홍": ("hong",), "고": ("ko", "go"), "문": ("moon", "mun"),
    "손": ("son", "sohn"), "배": ("bae",), "백": ("baek", "paik"), "허": ("heo", "huh"), "남": ("nam",),
    "양": ("yang",), "노": ("noh", "roh"), "하": ("ha",), "곽": ("kwak",), "성": ("sung", "seong"),
    "차": ("cha",), "주": ("joo", "ju"), "우": ("woo", "u"), "구": ("koo", "gu"), "민": ("min",),
}

# Spelling habits applied before the shared title rules: Japanese long vowels (Tarou / Taro / Tarō),
# Korean vowel spellings (eo/o, eu/u, ae/e), and sounds written with either of two Latin letters
# (k/g, t/d, p/b, l/r, ch/j).
_NAME_RULES = [
    (re.compile(r"ng"), "m"),                 # Devanagari anusvara: सिंह is "simh", usually written "Singh"
    (re.compile(r"n(?=[bdgjkpt])"), "m"),
    (re.compile(r"oh\b"), "o"),
    (re.compile(r"eo|eu"), "u"),
    (re.compile(r"ae"), "e"),
]
# o and u are folded together because Japanese long vowels (Tarou, Taro, Tarō) and Korean or Hindi
# spellings (Minsoo, Minsu) swap them.
_SOUND_FOLDS = str.maketrans({"k": "g", "t": "d", "p": "b", "l": "r", "c": "j", "o": "u"})
TYPO_SCORE = 90   # two long names this similar after folding are flagged as possible typos


def _has(text: str, *names: str) -> bool:
    return any(any(n in unicodedata.name(ch, "") for n in names) for ch in text)


def has_kanji(text: str | None) -> bool:
    """Chinese characters (as used in Japanese and some Korean names), which can't be read by rule."""
    return _has(text or "", "CJK UNIFIED IDEOGRAPH")


def is_native_script(text: str | None) -> bool:
    """True when a name or title uses letters other than Latin ones."""
    return any(ch.isalpha() and not anyascii(ch) == ch for ch in (text or "")
               if not unicodedata.name(ch, "").startswith("LATIN"))


def _fold(token: str) -> str:
    for pattern, repl in _NAME_RULES:
        token = pattern.sub(repl, token)
    token = variant_key(token).replace(" ", "")
    return token.translate(_SOUND_FOLDS)


# Indian scripts share one layout: consonants, vowel signs and a "virama" that removes the vowel. A consonant
# with none of these carries a short "a", which anyascii leaves out ("लता" would read "lt"). In Hindi and most
# North Indian languages that "a" is silent at the end of a word and between a vowel and a consonant with its
# own vowel sign ("गुलज़ार" is Gulzar, not Gulazar); in Tamil it is always written, with a pulli to remove it.
_INDIC_BASES = (0x0900, 0x0980, 0x0A00, 0x0A80, 0x0B00, 0x0B80, 0x0C00, 0x0C80, 0x0D00)
_SMALL_KANA = set("ゃゅょャュョ")


def _indic_base(ch: str) -> int | None:
    code = ord(ch)
    return next((b for b in _INDIC_BASES if b <= code < b + 0x80), None)


def _romanize_indic(word: str, base: int) -> str:
    units: list[dict] = []
    for ch in word:
        off = ord(ch) - base if _indic_base(ch) == base else -1
        if 0x15 <= off <= 0x39 or 0x58 <= off <= 0x5F:
            units.append({"c": anyascii(ch), "v": None, "virama": False, "tail": ""})
        elif (0x3E <= off <= 0x4C or off in (0x62, 0x63)) and units and "c" in units[-1]:
            units[-1]["v"] = anyascii(ch)
        elif off == 0x4D and units and "c" in units[-1]:
            units[-1]["virama"] = True
        elif off in (0x01, 0x02) and units:          # chandrabindu, anusvara: a nasal sound
            units[-1]["tail"] += "n"
        elif off == 0x3C:                              # nukta: a dot that changes the sound slightly
            continue
        else:
            units.append({"raw": anyascii(ch), "tail": ""})
    tamil = base == 0x0B80
    out, prev_vowel = [], False
    for i, u in enumerate(units):
        if "raw" in u:
            out.append(u["raw"] + u["tail"])
            prev_vowel = bool(u["raw"]) and u["raw"][-1] in "aeiou"
            continue
        if u["v"] is not None:
            text, prev_vowel = u["c"] + u["v"], True
        elif u["virama"]:
            text, prev_vowel = u["c"], False
        else:
            nxt = units[i + 1] if i + 1 < len(units) else None
            silent = not tamil and len(units) > 1 and (
                nxt is None or (prev_vowel and "c" in nxt and nxt["v"] is not None and not u["tail"]))
            text, prev_vowel = (u["c"], False) if silent else (u["c"] + "a", True)
        out.append(text + u["tail"])
    return "".join(out)


def _romanize(word: str) -> str:
    """Latin letters for one word, in any script anyascii knows, with fixes for Indian scripts and kana."""
    base = next((b for ch in word if (b := _indic_base(ch)) is not None), None)
    if base is not None:
        return norm(_romanize_indic(word, base))
    out = ""
    for ch in word:
        if ch in _SMALL_KANA and out.endswith("i"):   # きょ is "kyo", じょ is "jo", しゃ is "sha"
            out = out[:-1]
            small = anyascii(ch)
            out += small[1:] if out.endswith(("sh", "ch", "j")) else small
        else:
            out += anyascii(ch)
    return norm(out)


def _hangul_tokens(word: str) -> list[list[str]]:
    """Ways to write one Hangul word in Latin letters: the family name's usual spellings, then the rest."""
    syllables = [anyascii(ch).lower() for ch in word if _has(ch, "HANGUL")]
    if not syllables:
        return [[norm(word)]]
    first = word[0]
    if len(syllables) >= 2 and first in KOREAN_SURNAMES:
        given = "".join(syllables[1:])
        return [[s, given] for s in KOREAN_SURNAMES[first]] + [["".join(syllables)]]
    return [["".join(syllables)]]


def name_keys(name: str | None) -> set[str]:
    """Loose keys for a person's name. Two names that share a key may be the same person.

    Word order is ignored (family name first or last), as are spaces and hyphens inside a name
    ("Min-su", "Minsu", "Min Su")."""
    name = re.sub(r"\(.*?\)", " ", name or "").strip()
    if not name:
        return set()
    spellings: list[list[str]] = [[]]
    for word in name.split():
        options = _hangul_tokens(word) if _has(word, "HANGUL") else [_romanize(word).split()]
        spellings = [s + o for s in spellings for o in options]
    keys = set()
    for words in spellings:
        words = [w for w in words if w]
        if not words or len(words) > 5:
            continue
        for order in permutations(words):
            keys.add(_fold("".join(order)))
    # A Latin-letter name like "Min-su Kim" also matches a Hangul given name written as one word.
    return {k for k in keys if k}


def compare_names(a: str | None, b: str | None) -> str:
    """same: the same letters once accents, case and order are set aside. variant: may be the same
    person, spelled differently or in another script. different: no rule links them. unknown: one name
    is written in kanji, which these rules can't read."""
    if not (a or "").strip() or not (b or "").strip():
        return DIFFERENT
    if sorted(norm(a).replace("-", " ").split()) == sorted(norm(b).replace("-", " ").split()) \
            and not (is_native_script(a) != is_native_script(b)):
        return SAME
    if has_kanji(a) or has_kanji(b):
        return UNKNOWN
    ka, kb = name_keys(a), name_keys(b)
    if ka & kb:
        return VARIANT
    # A small typo ("Rivera" / "Riviera") in a long enough name.
    if any(min(len(x), len(y)) >= 8 and fuzz.ratio(x, y) >= TYPO_SCORE for x in ka for y in kb):
        return VARIANT
    return DIFFERENT


def split_names(text: str | None) -> list[str]:
    """Names from a list such as "Kurt Cobain; Dave Grohl" or "A, B & C"."""
    return [p.strip() for p in re.split(r"[;,/]| and | & ", text or "") if p.strip()]


def best_match(name: str, others: list[str]) -> tuple[str, str]:
    """The closest name in `others` and how it compares: SAME beats VARIANT beats UNKNOWN."""
    rank = {SAME: 0, VARIANT: 1, UNKNOWN: 2, DIFFERENT: 3}
    best = ("", DIFFERENT)
    for other in others:
        result = compare_names(name, other)
        if rank[result] < rank[best[1]]:
            best = (other, result)
    return best
