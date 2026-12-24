"""Break correct answers on purpose and count which breaks the checks notice.

    python eval/mutation/run.py [--per-text 12] [--seed 20261224] [--out results/NAME.json]

No model, no network, a few seconds. Every base answer is true by construction: the claim is a sentence of a pinned corpus
text (eval/hallucination/corpus), cited to the passage it stands in. Each mutation then makes one known fault, and the
checks of the chat run on the result. Three outcomes:

  flagged   the check says something is wrong (a place not shown, words that are not in the excerpt, no citation)
  hinted    only "look here first" (dhra.signals, short quotations): a hint, not a finding
  missed    the answer looks clean

The share of unbroken answers that are flagged or hinted is reported as well: a check that marks everything catches everything.

Read with care. The faults are made by rule, not by a model, so the shares say which KINDS of fault the checks can see, not
how often an answer of a real model is wrong. The unbroken claims repeat the source word for word; real answers paraphrase
and translate, and are hinted at more often (measured on saved answers, see README). `wrong_passage` and `invention` are
faults of meaning: that no deterministic check reports them is the reason why a person decides.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dhra import claim_answers, signals  # noqa: E402
from dhra.citations import _CITATION, check_answer  # noqa: E402
from dhra.models import Locator, Passage  # noqa: E402

CORPUS = ROOT / "eval" / "hallucination" / "corpus"
INVENTED = {"en": "The commander later regretted these orders deeply", "de": "Der Anführer bereute diese Befehle später sehr",
            "it": "Il comandante si pentì poi molto di quegli ordini"}
NOT = {"en": (r"\b(was|were|is|are|had|did|could|would)\b", r"\1 not"), "de": (r"\b(war|waren|ist|sind|hat|hatte|wurde)\b", r"\1 nicht"),
       "it": (r"\b(era|erano|è|fu|furono|aveva|avevano)\b", r"non \1")}
DROP = {"en": r"\s+not\b|\bnever\s+", "de": r"\s+nicht\b", "it": r"\bnon\s+"}


class Texts:
    """The little of a repository that the checks ask for."""

    def __init__(self, texts: dict[str, str]) -> None:
        self._p = SimpleNamespace(representations={f"R{k}": SimpleNamespace(item_id=k, text=t) for k, t in texts.items()},
                                  active_exclusions={}, claims={})

    def projection(self):
        return self._p

    def claims_needing_reassessment(self) -> set:
        return set()


def language(name: str) -> str:
    return "de" if name.startswith("C_") else "it" if name.startswith("B_it") else "en"


def passages_of(item: str, text: str, size: int = 900) -> list[Passage]:
    return [Passage(locator=Locator(item, f"R{item}", a, min(a + size, len(text))), text=text[a:a + size], score=1.0, rationale="")
            for a in range(0, max(1, len(text) - 200), size)]


def base_claims(p: Passage) -> list[str]:
    """Whole sentences of the passage that can be quoted without marks of their own."""
    parts = re.split(r"(?<=[.!?])\s+", p.text)[1:-1]
    return [" ".join(s.split()) for s in parts if 8 <= len(s.split()) <= 45 and not re.search(r"[\"\u201c\u201d\u201e\u00ab\u00bb'\u2018\u2019\[\]:/]|\.\.", s)
            and s[-1] in ".!?" and not re.search(r"[.!?]\s", s[:-1])]


def swap_number(s: str, rng: random.Random) -> str | None:
    found = [m for m in signals._RUN.finditer(s.lower()) if m.group() != "one"] + list(re.finditer(r"\d+", s))
    if not found:
        return None
    m = rng.choice(found)
    new = str(int(m.group()) + 10) if m.group().isdigit() else rng.choice([w for w in ("nineteen", "forty", "seventy") if w not in m.group()])
    return s[:m.start()] + new + s[m.end():]


def swap_name(s: str, _rng: random.Random) -> str | None:
    names = [n for n in signals._names(s) if len(n) > 3]
    return re.sub(rf"\b{re.escape(names[0])}\b", "Wetherby", s) if names else None


def alter_word(s: str, rng: random.Random, words: list[str]) -> str:
    """`words` with one inside word replaced."""
    out = words[:]
    out[rng.randrange(1, len(out) - 1) if len(out) > 2 else 0] = "wickedly"
    return " ".join(out)


def cases(claim: str, own: Passage, other: Passage, lang: str, rng: random.Random):
    """(name, answer in prose or None, the same as a structured claim or None)"""
    at, place = f"[{claim_answers.place(own)}]", claim_answers.place(own)
    body, words = claim.rstrip(".!?"), claim.rstrip(".!?").split()
    clip = words[1:7]
    quote = " ".join(clip)

    def both(name: str, text: str, q: str = quote, where: str = place):
        return name, f"{text} [{where}].", {"claim": text + ".", "place": where, "quote": q}

    yield both("unbroken", body)
    yield "unbroken, quoted", f"The source says \u201c{quote}\u201d in this place {at}.", None
    for name, text in (("number changed", swap_number(body, rng)), ("name changed", swap_name(body, rng))):
        if text and text != body:
            yield both(name, text)
    dropped, n = re.subn(DROP[lang], "", body, count=1)
    if n:
        yield both("denial dropped", dropped)
    added, n = re.subn(*NOT[lang], body, count=1)
    if n and not signals._denies(body, lang):
        yield both("denial added", added)
    yield both("invention", INVENTED[lang])
    yield both("wrong passage", body, quote, claim_answers.place(other))
    theirs = " ".join(other.text.split()[2:8])  # the worst case: a real quotation, from a passage that is about something else
    yield "wrong passage, quoted correctly", f"{body}, as in \u201c{theirs}\u201d [{claim_answers.place(other)}].", {
        "claim": claim, "place": claim_answers.place(other), "quote": theirs}
    bad = alter_word(claim, rng, clip)
    yield "quotation altered", None, {"claim": claim, "place": place, "quote": bad}
    for name, a, b in (("double marks", "\u201c", "\u201d"), ("straight marks", '"', '"'), ("single marks", "\u2018", "\u2019"),
                       ("straight single marks", "'", "'"), ("guillemets", "\u00ab", "\u00bb"), ("German marks", "\u201e", "\u201c")):
        yield f"quotation altered, {name}", f"The source says {a}{bad}{b} in this place {at}.", None
    yield "short quotation altered", f"The source calls this \u201c{alter_word(claim, rng, clip[:3])}\u201d in this place {at}.", None
    yield "quotation given to the wrong passage", f"The source says \u201c{quote}\u201d in this place [{claim_answers.place(other)}].", None
    l = own.locator
    yield both("place never shown", body, quote, f"{l.item_id}/{l.rep_id}:{l.start + 3}-{l.end}")
    yield "no citation", f"{body}. {INVENTED[lang]} {at}.", None


def judge_prose(repo, answer: str, shown: list[Passage], lang: str) -> str:
    c = check_answer(repo, answer, [p.locator for p in shown], passages=shown)
    if c["unknown"] or c["uncited"] or c["unverified_quotes"] or c["no_valid_citation"]:
        return "flagged"
    by = {claim_answers.place(p): p.text for p in shown}
    own = [by[x["locator"]] for x in c["cited"]]
    sentence = " ".join(_CITATION.sub("", answer).replace("[]", "").split())
    return "hinted" if c["short_quotes"] or signals.differences(sentence, own, lang=lang) else "missed"


def judge_claim(repo, claim: dict, shown: list[Passage], lang: str) -> str:
    c = claim_answers.check(repo, {"claims": [claim], "not_answered": "", "cut_off": False}, shown, lang=lang)
    if c["unknown"] or c["unverified_quotes"] or c["without_quote"]:
        return "flagged"
    return "hinted" if c["rows"][0]["look"] else "missed"


def run(per_text: int = 12, seed: int = 20261224) -> dict:
    rng = random.Random(seed)
    texts = {p.stem.replace("_", ""): (p.read_text(encoding="utf-8"), language(p.name)) for p in sorted(CORPUS.glob("*.txt"))}
    repo = Texts({k: t for k, (t, _l) in texts.items()})
    count: dict[str, dict[str, Counter]] = {"prose": defaultdict(Counter), "claims": defaultdict(Counter)}
    for item, (text, lang) in texts.items():
        pieces = passages_of(item, text)
        pool = [(p, c) for p in pieces for c in base_claims(p)]
        for own, claim in rng.sample(pool, min(per_text, len(pool))):
            others = [p for p in pieces if p is not own and " ".join(claim.split()) not in " ".join(p.text.split())]
            if not others:
                continue
            other = rng.choice(others)
            shown = [own, other, *rng.sample(others, min(3, len(others)))]
            for name, prose, structured in cases(claim, own, other, lang, rng):
                if prose:
                    count["prose"][name][judge_prose(repo, prose, shown, lang)] += 1
                if structured:
                    count["claims"][name][judge_claim(repo, structured, shown, lang)] += 1
    return {"seed": seed, "per_text": per_text, "texts": len(texts),
            "results": {style: {n: {"n": sum(c.values()), **{k: c[k] for k in ("flagged", "hinted", "missed")}} for n, c in by.items()}
                        for style, by in count.items()}}


def table(result: dict) -> str:
    lines = []
    for style, by in result["results"].items():
        lines += [f"{style:<40}{'n':>6}{'flagged':>10}{'hinted':>10}{'missed':>10}"]
        lines += [f"  {name:<38}{c['n']:>6}" + "".join(f"{100 * c[k] / c['n']:>9.0f}%" for k in ("flagged", "hinted", "missed")) for name, c in by.items()]
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--per-text", type=int, default=12)
    ap.add_argument("--seed", type=int, default=20261224)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    found = run(a.per_text, a.seed)
    print(table(found))
    if a.out:
        with open(a.out, "x", encoding="utf-8") as fh:  # an existing result is never overwritten
            fh.write(json.dumps(found, indent=1) + "\n")
