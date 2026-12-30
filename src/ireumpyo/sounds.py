"""How a name is written in Latin letters, how it sounds, and how close two names are.

The sound of a word is a string with one character per sound. English spelling is turned into sounds with
a short list of rules and not with a dictionary, so it is an approximation."""

from __future__ import annotations

from functools import lru_cache

ONSETS = "g kk n d tt r m b pp s ss _ j jj ch k t p h".split()
VOWELS = "a ae ya yae eo e yeo ye o wa wae oe yo u wo we wi yu eu ui i".split()
# The 28 final consonants as they sound at the end of a word, and what moves on when a vowel follows.
CODAS = "_ k k k n n n t l k m l l l p l m p p t t ng t t k t p t".split()
LIAISON = "_|_ _|g _|kk k|s _|n n|j n|_ _|d _|r l|g l|m l|b l|s l|t l|p l|_ _|m _|b p|s _|s _|ss ng|_ _|j _|ch _|k _|t _|p _|_".split()
# Sounds that the rules below do not give: an added n, or t before i turning into ch or j.
IRREGULAR = {"꽃잎": "kkonnip", "풀잎": "pullip", "솔잎": "sollip", "나뭇잎": "namunnip", "떡잎": "tteongnip", "해돋이": "haedoji"}


def is_hangul(text: str) -> bool:
    return bool(text) and all("가" <= c <= "힣" for c in text)


def romanize(word: str) -> str:
    """Revised Romanization of a Korean word, following its pronunciation."""
    return IRREGULAR.get(word) or "".join(o + v + c for o, v, c in _syllables(word))


def hangul_sounds(word: str) -> str:
    """The sounds of a Korean word, read from Hangul, where "oeu" cannot be misread."""
    if word in IRREGULAR:
        return sounds(IRREGULAR[word], korean=True)
    return _no_doubles("".join(KOREAN.get(x, x) for syllable in _syllables(word) for x in syllable))


def _syllables(word: str) -> list[tuple[str, str, str]]:
    parts = []
    for c in word:
        n = ord(c) - 0xAC00
        parts.append([ONSETS[n // 588], VOWELS[n % 588 // 28], n % 28])
    out = []
    carry = None
    for i, (onset, vowel, coda) in enumerate(parts):
        onset = carry if carry is not None else onset
        carry = None
        end = CODAS[coda]
        if i + 1 < len(parts) and coda:
            after = parts[i + 1][0]
            if after == "_":
                end, carry = LIAISON[coda].split("|")
            elif after in ("n", "m") and end in ("k", "t", "p"):
                end = {"k": "ng", "t": "n", "p": "m"}[end]
            elif (end, after) in (("l", "n"), ("n", "r"), ("l", "r")):
                end, carry = "l", "l"
            elif after == "r":
                end, carry = {"k": "ng", "t": "n", "p": "m"}.get(end, end), "n"
        out.append((onset.replace("_", ""), vowel, end.replace("_", "")))
    return out


KOREAN = {"yeo": "yA", "yae": "ye", "wae": "we", "eo": "A", "eu": "U", "ae": "e", "oe": "we", "ui": "Ui", "ng": "N", "ch": "C",
          "kk": "k", "tt": "t", "pp": "p", "ss": "s", "jj": "J", "ll": "l", "j": "J", "ya": "ya", "ye": "ye"}  # fmt: skip
ENGLISH = {"ough": "o", "eigh": "e", "igh": "ay", "tch": "C", "dge": "J", "sch": "sk", "que": "k", "gue": "g",
           "ch": "C", "sh": "S", "th": "T", "ph": "f", "ck": "k", "ng": "N", "qu": "kw", "wh": "w", "gh": "g", "kn": "n", "wr": "r",
           "ee": "i", "ea": "i", "ie": "i", "ei": "e", "ai": "e", "ay": "e", "oa": "o", "oo": "u", "ou": "aw", "ow": "aw", "oi": "oy", "oy": "oy",
           "au": "o", "aw": "o", "ew": "yu", "ue": "u", "ce": "se", "ci": "si", "cy": "si", "ge": "Je", "gi": "Ji", "gy": "Ji",
           "c": "k", "q": "k", "x": "ks", "j": "J"}  # fmt: skip


@lru_cache(maxsize=8192)
def sounds(word: str, korean: bool = False) -> str:
    w = "".join(c for c in word.lower() if "a" <= c <= "z")
    table = KOREAN if korean else ENGLISH
    out = ""
    i = 0
    if not korean and len(w) > 3 and w.endswith("e") and w[-2] not in "aeiouy":
        w = w[:-1] + "_"  # silent e. The mark keeps "ce" and "ge" soft.
        w = w.replace("c_", "s").replace("dg_", "J").replace("g_", "J").replace("_", "")
        if w.endswith("l") and len(w) > 2 and w[-2] not in "aeiouy":
            w = w[:-1] + "ul"  # apple, needle
    while i < len(w):
        for size in (4, 3, 2, 1):
            if len(w) - i >= size and w[i : i + size] in table:
                out += table[w[i : i + size]]
                i += size
                break
        else:
            c = w[i]
            if c == "y" and not korean and i and (i + 1 == len(w) or w[i + 1] not in "aeiou"):
                c = "i"
            out += c
            i += 1
    return _no_doubles(out)


def _no_doubles(text: str) -> str:
    return "".join(c for n, c in enumerate(text) if n == 0 or c != text[n - 1])


VOWEL_SOUNDS = set("aeiouAU")
NEAR = {}
for cost, groups in {
    0.3: "pb td kg fv sz SZ CJ mn nN mN ie ea ao ou aA oA uA Uu Ui UA",
    0.4: "lr JZ CS sS zZ",
    0.6: "pt tk pk bd dg bg fT sT vT fs bv vw tC dJ hf",
}.items():
    for a, b in groups.split():
        NEAR[a, b] = NEAR[b, a] = cost


def _swap(a: str, b: str) -> float:
    if a == b:
        return 0.0
    if (a in VOWEL_SOUNDS) != (b in VOWEL_SOUNDS):
        return 1.5
    return NEAR.get((a, b), 0.5 if a in VOWEL_SOUNDS else 1.0)


def _drop(a: str) -> float:
    return 0.6 if a in VOWEL_SOUNDS or a in "hwy" else 1.0


def sound_likeness(a: str, b: str) -> float:
    """1 for the same sounds, 0 for nothing in common. Takes the result of sounds()."""
    if not a or not b:
        return 0.0
    row = [0.0]
    for y in b:
        row.append(row[-1] + _drop(y))
    for x in a:
        new = [row[0] + _drop(x)]
        for j, y in enumerate(b, 1):
            new.append(min(row[j - 1] + _swap(x, y), row[j] + _drop(x), new[-1] + _drop(y)))
        row = new
    return max(0.0, 1 - row[-1] / max(len(a), len(b), 1))


def spelling_likeness(a: str, b: str) -> float:
    """1 minus the share of letters to change. Two swapped neighbours count as one change."""
    a, b = a.lower(), b.lower()
    before, row = [], list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            v = min(row[j - 1] + (x != y), row[j] + 1, new[-1] + 1)
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                v = min(v, before[j - 2] + 1)
            new.append(v)
        before, row = row, new
    return 1 - row[-1] / max(len(a), len(b), 1)
