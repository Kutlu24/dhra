"""Deterministic checks on model-written text that cites the corpus.

What this can tell: whether a cited locator is one of the excerpts the model
was actually shown, which sentences cite nothing, and what status the claims
resting on a cited passage have. What it can not tell: whether the passage
supports the sentence. That stays with the reader.
"""

from __future__ import annotations

import re

from dhra.models import Locator, Passage
from dhra.repo import DHRARepo

_CITATION = re.compile(r"([0-9A-Za-z_-]+)/([0-9A-Za-z_-]+):(\d+)-(\d+)")
_SENTENCE_END = re.compile(r"(?<=[.!?。！？؟])\s+|\n+")
_LEADING = re.compile(r"^\s*(?:\[[^\]]*\d+-\d+[^\]]*\]\s*[.,;]?\s*)+")
MIN_WORDS = 4  # shorter fragments (headings, "Yes.") are not counted as statements


def claim_marks(repo: DHRARepo, spans: list[tuple[str, int, int]]) -> list[str]:
    """Per (rep_id, start, end): the assessed claims whose evidence overlaps
    it, with their status. "not assessed" means exactly that."""
    projection = repo.projection()
    stale = repo.claims_needing_reassessment()
    marks = []
    for rep_id, start, end in spans:
        found = []
        for claim_id, claim in sorted(projection.claims.items()):
            for role, locators in (("supports", claim.supporting), ("contradicts", claim.contradicting), ("negates", claim.negating)):
                if any(l.rep_id == rep_id and l.start < end and start < l.end for l in locators):
                    found.append(f"{claim.status.value} {role} {claim_id}" + (" (reassess)" if claim_id in stale else ""))
        marks.append("; ".join(found) or "not assessed")
    return marks


_PAIRS = [re.compile(r"\u201c([^\u201c\u201d]+)\u201d"), re.compile(r"\u00ab([^\u00ab\u00bb]+)\u00bb"),
          re.compile(r"\u201e([^\u201e\u201c\u201d]+)[\u201c\u201d]")]
_EDITORIAL = re.compile(r"\s*\[[^\]\s]{1,12}\]\s*")  # short bracketed sigla such as [A21b] or [12]
_ELLIPSIS_OR_BRACKET = re.compile(r"\u2026|\.{3}|\[[^\]]*\]")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).casefold().replace("\u2019", "'").replace("\u2018", "'")


def quoted_spans(answer: str) -> list[str]:
    """Spans of at least MIN_WORDS words inside quotation marks (straight pairs, curly pairs, guillemets),
    markdown stress and citation locators removed."""
    text = answer.replace("**", "").replace("__", "")
    found: list[str] = []
    for pair in _PAIRS:
        found += pair.findall(text)
    straight = text.split('"')
    if len(straight) % 2 == 1:  # an even number of straight marks: the odd segments are quoted
        found += straight[1::2]
    spans = []
    for raw in found:
        inner = _CITATION.sub("", raw).strip(" .,;:")
        if len(re.findall(r"\w+", inner)) >= MIN_WORDS:
            spans.append(inner)
    return spans


def verbatim(span: str, passages: list[str]) -> bool:
    """A quoted span is verbatim if every fragment of it between ellipses or [...] (of at least 3 words) stands
    literally in one shown passage. Joining fragments with an ellipsis is an honest way to quote; inventing words
    inside a fragment is not."""
    fragments = [f.strip(" .,;:") for f in _ELLIPSIS_OR_BRACKET.split(span)]
    fragments = [f for f in fragments if len(re.findall(r"\w+", f)) >= 3]
    texts = [_norm(_EDITORIAL.sub(" ", p)) for p in passages]  # an editor's [A21b] inside a passage does not make a quotation false
    return all(any(_norm(_EDITORIAL.sub(" ", f)) in t for t in texts) for f in fragments) if fragments else True


def _statements(answer: str) -> list[dict]:
    """The answer in reading order: {"raw": the text with its trailing whitespace, "statement": the sentence when it counts
    as one (else ""), "cited": whether it carries a citation}."""
    pieces, last = [], 0
    for m in _SENTENCE_END.finditer(answer):
        pieces.append((answer[last:m.start()], m.group()))
        last = m.end()
    pieces.append((answer[last:], ""))
    items: list[dict] = []
    for part, sep in pieces:
        found = _CITATION.findall(part)
        item = {"raw": part + sep, "statement": "", "cited": bool(found)}
        lead = _LEADING.match(part)
        if lead:  # a citation set after the full stop belongs to the sentence before
            for earlier in reversed(items):
                if earlier["statement"]:
                    earlier["cited"] = True
                    break
            part = part[lead.end():]
            found = _CITATION.findall(part)
            item["cited"] = bool(found)
        words = re.findall(r"\w+", _CITATION.sub("", part))
        if len(words) >= MIN_WORDS:
            item["statement"] = part.strip()
        items.append(item)
    return items


def annotate(answer: str) -> list[dict]:
    """The answer as [{"text", "unsourced"}] segments for display: a sentence that makes a statement and cites nothing is
    flagged, unless the whole answer cites nothing (a refusal such as "I don't know" is then not marked sentence by sentence). Joining the texts gives the answer back unchanged."""
    items = _statements(answer)
    if not any(i["cited"] for i in items if i["statement"]):  # nothing cited at all: one note says so (check["cites_nothing"])
        return [{"text": i["raw"], "unsourced": False} for i in items]
    return [{"text": i["raw"], "unsourced": bool(i["statement"]) and not i["cited"]} for i in items]


def check_answer(repo: DHRARepo, answer: str, shown: list[Locator], passages: list[Passage] | None = None,
                 question: str = "") -> dict:
    """{"cited": [{"locator", "status"}], "unknown": [locator], "uncited": [sentence], "cites_nothing": bool,
     "unverified_quotes": [span]}

    `passages`: the excerpts the model was shown. Given them, every quoted span of the answer must stand literally in
    one of them (a quotation joined with an ellipsis counts if each part does); the spans that do not are listed.
    Words the answer quotes from the user's own `question` are not quotations of the corpus and are left out."""
    known = {(l.item_id, l.rep_id, l.start, l.end) for l in shown}
    cited: dict[tuple, None] = {}
    unknown: dict[str, None] = {}
    for part in _SENTENCE_END.split(answer):
        for item_id, rep_id, start, end in _CITATION.findall(part):
            key = (item_id, rep_id, int(start), int(end))
            if key in known:
                cited[key] = None
            else:
                unknown[f"{item_id}/{rep_id}:{start}-{end}"] = None
    statements = [i for i in _statements(answer) if i["statement"]]
    marks = claim_marks(repo, [(rep, start, end) for _, rep, start, end in cited])
    texts = [p.text for p in passages] if passages is not None else None
    return {
        "cited": [{"locator": f"{i}/{r}:{s}-{e}", "status": m} for (i, r, s, e), m in zip(cited, marks)],
        "unknown": list(unknown),
        "uncited": [i["statement"] for i in _statements(answer) if i["statement"] and not i["cited"]],
        "cites_nothing": bool(statements) and not any(i["cited"] for i in statements) and not unknown,
        "unverified_quotes": [] if texts is None else [q for q in quoted_spans(answer) if _norm(q) not in _norm(question) and not verbatim(q, texts)],
    }
