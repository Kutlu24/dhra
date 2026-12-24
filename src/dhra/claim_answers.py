"""Chat answers as a list of claims, each with its excerpt and the words of that excerpt it rests on.

The model is asked for JSON: a claim, the number of one excerpt, and a quotation copied from it. Code then looks the
quotation up. That turns "is there a citation?" into something a person can check at a glance: the claim on one side, the
words of the source on the other. It is still not proof: whether those words support the claim is for the reader
(`dhra.admission`). What the model says it cannot answer is kept apart, so that an honest "the excerpts do not say" is
not flagged as a statement without a source; it is shown as the model's own remark, unchecked.

Excerpts are numbered for the model (1 to 8). It never has to copy a long identifier, and code puts the real place in.
A reply that is not in this form is treated as an ordinary answer in prose and checked as one.
"""

from __future__ import annotations

import json
import re

from dhra import signals
from dhra.citations import _EDITORIAL, _norm, check_answer
from dhra.models import Passage
from dhra.repo import DHRARepo

MAX_CLAIMS = 20
MAX_REMARK = 600
MAX_QUOTE_PARTS = 8  # parts of one quotation joined by ellipses

PROMPT = (
    "You are answering a historian's question using ONLY the numbered evidence excerpts given below, drawn from their own "
    "primary-source corpus. Reply with JSON only, in this form:\n"
    '{"claims": [{"claim": "one factual statement", "excerpt": 1, "quote": "words copied exactly from that excerpt"}], '
    '"not_answered": ""}\n'
    "Each claim is one sentence that answers the question or a part of it and rests on one excerpt; if two excerpts are needed, "
    "write two claims. The quote is the shortest passage of that excerpt that shows the claim, copied character by character in "
    "its own language and spelling: never translate it, never shorten it, never correct it. If excerpts disagree, give each side "
    "as its own claim and say whose account it is. If the excerpts do not answer the question or a part of it, or if the question "
    "assumes something they do not say, put that in not_answered in one or two sentences and do not guess; claims may then be "
    "empty. Put no fact about the past in not_answered."
)

# what became of a claim's quotation
FOUND = "found"            # word for word in the excerpt the claim names
NUMBERS_LEFT_OUT = "numbers_left_out"  # word for word but for bare numbers (5, 10, 15 ...) that stand in the excerpt: often the line
#                                         numbers of an edition, now and then a real number, so it is said and not passed over
ELSEWHERE = "elsewhere"    # word for word in another excerpt that was shown, not in the one it names
NOT_FOUND = "not_found"    # in no excerpt that was shown
NO_QUOTE = "no_quote"      # the model gave none


def numbered(passages: list[Passage]) -> str:
    return "\n".join(f'- [{n}] "{p.text}"' for n, p in enumerate(passages, 1))


def place(p: Passage) -> str:
    l = p.locator
    return f"{l.item_id}/{l.rep_id}:{l.start}-{l.end}"


def _objects(text: str) -> list[dict]:
    """The complete {"claim": ...} objects of a reply that was cut off before its end."""
    found, decoder = [], json.JSONDecoder()
    for m in re.finditer(r'\{\s*"claim"', text):
        try:
            value, _end = decoder.raw_decode(text, m.start())
        except ValueError:
            continue
        found.append(value)
    return found


def parse(reply: str, passages: list[Passage]) -> dict | None:
    """{"claims": [{"claim", "place", "quote"}], "not_answered", "cut_off"} or None if the reply is not in the form asked for.
    A number that names no excerpt becomes a place that no check accepts ("excerpt 9"): it is shown, not repaired."""
    start, cut = reply.find("{"), False
    if start < 0:
        return None
    try:
        data, _end = json.JSONDecoder().raw_decode(reply, start)
    except ValueError:
        data, cut = {"claims": _objects(reply)}, True
        if not data["claims"]:
            return None
    if not isinstance(data, dict) or not isinstance(data.get("claims"), list):
        return None
    claims = []
    for c in data["claims"]:
        if not isinstance(c, dict) or not isinstance(c.get("claim"), str) or not c["claim"].strip():
            continue
        number = re.search(r"\d+", str(c.get("excerpt", "")))
        n = int(number.group()) if number and len(number.group()) < 6 else 0
        claims.append({"claim": " ".join(c["claim"].split())[:2000], "place": place(passages[n - 1]) if 1 <= n <= len(passages) else f"excerpt {n}",
                       "quote": c["quote"].strip()[:4000] if isinstance(c.get("quote"), str) else ""})
    cut = cut or len(claims) > MAX_CLAIMS
    remark = data.get("not_answered")
    remark = " ".join(remark.split())[:MAX_REMARK] if isinstance(remark, str) else ""
    if not claims and not remark:
        return None
    return {"claims": claims[:MAX_CLAIMS], "not_answered": remark, "cut_off": cut}


def clean(raw: object) -> dict | None:
    """A structured answer that travelled through the page's form: input like any other."""
    if not isinstance(raw, dict) or not isinstance(raw.get("claims"), list):
        return None
    claims = [{k: c[k][:4000] for k in ("claim", "place", "quote")} for c in raw["claims"][:MAX_CLAIMS]
              if isinstance(c, dict) and all(isinstance(c.get(k), str) for k in ("claim", "place", "quote"))]
    remark = raw.get("not_answered")
    return {"claims": claims, "not_answered": remark[:MAX_REMARK] if isinstance(remark, str) else "", "cut_off": raw.get("cut_off") is True}


def as_text(structured: dict) -> str:
    """The answer as prose, for the conversation the model is shown next, and for the checks that read sentences."""
    lines = [f"{c['claim']} [{c['place']}]" for c in structured["claims"]]
    return "\n".join([*lines, *([structured["not_answered"]] if structured["not_answered"] else [])])


def with_places(reply: str, passages: list[Passage]) -> str:
    """An answer in prose after all: its "[3]" becomes the place of excerpt 3."""
    def put(m: re.Match) -> str:
        numbers = [int(n) for n in re.findall(r"\d+", m.group(1))]
        return " ".join(f"[{place(passages[n - 1])}]" for n in numbers) if all(1 <= n <= len(passages) for n in numbers) else m.group()

    return re.sub(r"\[((?:excerpt\s*)?\d{1,2}(?:\s*,\s*\d{1,2})*)\]", put, reply, flags=re.IGNORECASE)


def check(repo: DHRARepo, structured: dict, passages: list[Passage], *, question: str = "", lang: str = "en") -> dict:
    """The same result as `dhra.citations.check_answer`, plus "rows": for each claim its place, what became of its quotation,
    and where a reader should look first (`dhra.signals`)."""
    claims = structured["claims"]
    out = check_answer(repo, "\n".join(f"{c['claim']} [{c['place']}]" for c in claims), [p.locator for p in passages])
    by_place = {place(p): p.text for p in passages}
    valid = {c["locator"] for c in out["cited"]}
    rows = []
    for c in claims:
        own = by_place.get(c["place"]) if c["place"] in valid else None
        if not re.search(r"\w", c["quote"]):
            quote = NO_QUOTE
        elif own is not None and _in(c["quote"], own):
            quote = FOUND
        elif own is not None and _in(c["quote"], _LINE_NUMBER.sub(" ", own)):
            quote = NUMBERS_LEFT_OUT
        else:
            quote = ELSEWHERE if any(_in(c["quote"], t) for t in by_place.values()) else NOT_FOUND
        rows.append({**c, "valid_place": own is not None, "quote_state": quote, "look": [] if own is None else signals.differences(
            c["claim"], [own], question=question, lang=lang)})
    out["rows"] = rows
    out["unknown"] = list(dict.fromkeys([*out["unknown"], *(c["place"] for c in claims if c["place"] not in valid)]))
    out["unknown_reasons"] = {u: out["unknown_reasons"].get(u, "not_shown") for u in out["unknown"]}
    out["uncited"] = []  # every claim names its excerpt; one that names none is in `unknown`
    out["short_claims"] = []
    out["short_quotes"] = []
    out["unverified_quotes"] = [r["quote"] for r in rows if r["quote_state"] in (NOT_FOUND, ELSEWHERE)]
    out["misplaced_quotes"] = [r["quote"] for r in rows if r["quote_state"] == ELSEWHERE]
    out["without_quote"] = [r["claim"] for r in rows if r["quote_state"] == NO_QUOTE]
    out["declined"] = not claims
    out["cites_nothing"] = False  # an answer without claims declines; it does not state something without a source
    out["no_valid_citation"] = bool(claims) and not valid
    return out


_LINE_NUMBER = re.compile(r"(?<!\S)\d{0,3}[05](?!\S)")


def _in(quote: str, text: str) -> bool:
    """Word for word and whole, as the model was asked to copy it: stricter than the rule for prose, where [...] and short joining
    words are let through. An ellipsis is accepted only if every part around it has three words or more and the parts stand in
    this order; anything the model put in brackets must stand in the source."""
    parts = [p.strip(" .,;:") for p in re.split(r"\u2026|\.{3}|\[\s*(?:\u2026|\.{3})\s*\]", quote)]
    if len(parts) > 1:
        parts = [p for p in parts if p]
        if not parts or any(len(re.findall(r"\w+", p)) < 3 for p in parts):
            return False
    if not all(re.search(r"\w", p) for p in parts):
        return False
    if len(parts) > MAX_QUOTE_PARTS:
        return False
    wanted = [re.compile(r"(?<!\w)" + re.escape(_norm(p).strip()) + r"(?!\w)") for p in parts]
    # as it stands, and without an editor's sigla such as [A21b] in the source
    return any(_in_order(wanted, _norm(t)) for t in (text, _EDITORIAL.sub(" ", text)))


def _in_order(wanted: list[re.Pattern], text: str) -> bool:
    """Each part after the one before. One search per part, from where the last one ended: the earliest match is always the best
    one, so nothing has to be tried again (one joined pattern would try every combination)."""
    at = 0
    for pattern in wanted:
        found = pattern.search(text, at)
        if found is None:
            return False
        at = found.end()
    return True
