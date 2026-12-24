"""Where to look first: small differences between a sentence and the passage it cites, found by comparing words.

A citation check can only say that a place exists. "Eighty men" with a place that says "eight men" passes it. These signals
point at such spots: a number, a name or a denial that stands on one side only. They are hints for a reader and nothing
more. A signal does not say that the sentence is wrong (a date may be worked out, a name translated), and no signal does not
say that it is right. No sentence is held back, approved or rejected because of them.
"""

from __future__ import annotations

import re
import unicodedata

NUMBER = "number_not_in_passage"
NAME = "name_not_in_passage"
DENIAL = "denial_differs"

_UNITS = {
    "en": "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty",
    "de": "zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn neunzehn zwanzig",
    "fr": "deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf vingt",
    "it": "due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici sedici diciassette diciotto diciannove venti",
}
_TENS = {
    "en": "thirty forty fifty sixty seventy eighty ninety", "de": "dreißig vierzig fünfzig sechzig siebzig achtzig neunzig",
    "fr": "trente quarante cinquante soixante soixante-dix quatre-vingts quatre-vingt-dix", "it": "trenta quaranta cinquanta sessanta settanta ottanta novanta",
}
# "sei" and "acht" are also ordinary words (it. "you are", de. "attention"); they are read as numbers only where a passage is
# searched, never as a claim that a sentence makes a number of them
_AMBIGUOUS = {"sei", "acht", "six", "dix", "due"}
_WORDS: dict[str, int] = {}
for _table, _first, _step in ((_UNITS, 2, 1), (_TENS, 30, 10)):
    for _names in _table.values():
        for _n, _word in enumerate(_names.split()):
            _WORDS[_word] = _first + _n * _step
_WORDS |= {"hundred": 100, "hundert": 100, "cent": 100, "cento": 100, "thousand": 1000, "tausend": 1000, "mille": 1000, "mila": 1000}
_DENIALS = {
    "en": {"not", "no", "never", "none", "neither", "nor", "nobody", "cannot"},
    "de": {"nicht", "kein", "keine", "keinen", "keiner", "keinem", "keines", "nie", "niemals", "weder", "niemand"},
    "fr": {"ne", "pas", "jamais", "aucun", "aucune", "ni"},
    "it": {"non", "mai", "nessun", "nessuno", "nessuna", "né"},
}
# names of peoples and languages describe a source as often as they report it, and passages use other words for them
_PEOPLES = frozenset("""british english american french german italian latin greek spanish dutch swiss ottoman turkish arabic jewish
christian roman european anglais anglaise américain française français allemand allemande italien italienne latine inglese inglesi
americano americani francese francesi tedesco tedeschi italiano italiani latino january february march april june july august
september october november december""".split())
_WORD = re.compile(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*")
_SENTENCES = re.compile(r"(?<=[.!?;])\s+|\n+")


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


_PARTS = {w: n for w, n in _WORDS.items() if w in (_UNITS["en"] + " " + _TENS["en"]).split()} | {"one": 1}
_RUN = re.compile(r"\b(?:" + "|".join(sorted([*_PARTS, "hundred", "thousand"], key=len, reverse=True))
                  + r")\b(?:(?:\s+and\s+|[\s-]+)(?:" + "|".join(sorted([*_PARTS, "hundred", "thousand"], key=len, reverse=True)) + r")\b)*")


def _english_runs(text: str) -> list[int]:
    """"one hundred and fifty-seven" is 157, not 7 and 50. Words that do not build one number ("two or three") stay apart."""
    out = []
    for run in _RUN.findall(text):
        total, current, before = 0, 0, 10**9
        for word in re.split(r"\s+and\s+|[\s-]+", run):
            if word == "hundred":
                current, before = max(current, 1) * 100, 100
            elif word == "thousand":
                total, current, before = total + max(current, 1) * 1000, 0, 1000
            else:
                n = _PARTS[word]
                if current % 100 and not (before >= 20 and n < 10):  # "two and three": two numbers
                    out.append(total + current)
                    total = current = 0
                current, before = current + n, n
        out.append(total + current)
    return [n for n in out if n > 1]


def numbers(text: str, *, claimed: bool = False) -> set[int]:
    """The numbers in a text, in digits or in words (EN; DE, FR, IT single words): "1,500" and "1500", "eight" and "8".
    `claimed`: leave out words that are often no number."""
    text = re.sub("[\u2010\u2011]", "-", text)
    found = {int(re.sub(r"\D", "", m)) for m in re.findall(r"(?<![\w.,])\d{1,3}(?:[.,'\u2019\u00a0\u202f ]\d{3})+(?!\d)|\d+", text)}
    low = text.casefold()
    english = _english_runs(low)
    return found | set(english) | {_WORDS[m] for m in _WORD.findall(low)
                                   if m in _WORDS and m not in _PARTS and m not in ("hundred", "thousand") and not (claimed and m in _AMBIGUOUS)}


def _names(sentence: str) -> list[str]:
    """Capitalised words inside a sentence, not its first word and not after a mark that starts a new one."""
    out = []
    sentence = re.sub(r"^\W*(?:[^\s:]+\s+){0,8}[^\s:]+:\s", "", sentence)  # a heading in capitals before a colon
    for m in _WORD.finditer(sentence):
        before = sentence[:m.start()].rstrip(" \"'\u201c\u2018\u00ab\u201e([*_")
        if m.group()[0].isupper() and len(m.group()) > 2 and before and before[-1] not in ".!?:;\u2013\u2014-":
            out.append(m.group())
    return out


def _stems(text: str) -> set[str]:
    return {_fold(p)[:5] for w in _WORD.findall(text) for p in re.split(r"[-\u2010\u2011]", w) if len(p) > 3}


def _denies(text: str, lang: str) -> bool:
    words = {w.casefold() for w in _WORD.findall(text)}
    return bool(words & _DENIALS[lang]) or lang == "en" and any(w.endswith(("n't", "n\u2019t")) for w in words)


def differences(sentence: str, passages: list[str], *, question: str = "", lang: str = "en") -> list[dict]:
    """[{"kind", "words"}]: what stands in `sentence` (citations removed) and not in the passages it cites. Words that the
    question brought in are left out. `lang`: the language of the sentence."""
    passage, out = "\n".join(passages), []
    missing = numbers(sentence, claimed=True) - numbers(passage) - numbers(question)
    if missing:
        out.append({"kind": NUMBER, "words": [str(n) for n in sorted(missing)]})
    if lang != "de":  # German writes every noun with a capital
        have = _stems(passage) | _stems(question)
        unknown = [n for n in dict.fromkeys(_names(sentence)) if len(n) > 3 and n.casefold() not in _PEOPLES and not all(_fold(p)[:5] in have for p in re.split(r"[-\u2010\u2011]", n) if len(p) > 3)]
        if unknown:
            out.append({"kind": NAME, "words": unknown})
    if lang in _DENIALS:
        mine = _stems(sentence)
        parts = [p for p in _SENTENCES.split(passage) if p.strip()]
        near = max(parts, key=lambda p: len(mine & _stems(p)) / (len(_stems(p)) or 1) ** 0.5, default="")
        parts_ok = len(_stems(near)) <= 2.5 * len(mine)  # a long period denies and affirms at once
        # only where one sentence of the passage clearly says the same thing in the same language
        if parts_ok and len(mine) >= 2 and len(mine & _stems(near)) >= (0.6 * len(mine) if len(mine) >= 5 else len(mine)) and _denies(sentence, lang) != _denies(near, lang):
            out.append({"kind": DENIAL, "words": [" ".join(near.split())[:200]]})
    return out
