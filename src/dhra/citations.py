"""Deterministic checks on model-written text that cites the corpus.

What this can tell: whether a cited locator is one of the excerpts the model
was actually shown, which sentences cite nothing, and what status the claims
resting on a cited passage have. What it can not tell: whether the passage
supports the sentence. That stays with the reader.
"""

from __future__ import annotations

import re

from dhra.models import Locator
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


def check_answer(repo: DHRARepo, answer: str, shown: list[Locator]) -> dict:
    """{"cited": [{"locator", "status"}], "unknown": [locator], "uncited": [sentence]}"""
    known = {(l.item_id, l.rep_id, l.start, l.end) for l in shown}
    cited: dict[tuple, None] = {}
    unknown: dict[str, None] = {}
    statements: list[list] = []  # [sentence, has a citation]
    for part in _SENTENCE_END.split(answer):
        found = _CITATION.findall(part)
        for item_id, rep_id, start, end in found:
            key = (item_id, rep_id, int(start), int(end))
            if key in known:
                cited[key] = None
            else:
                unknown[f"{item_id}/{rep_id}:{start}-{end}"] = None
        lead = _LEADING.match(part)
        if lead and statements:  # a citation set after the full stop belongs to the sentence before
            statements[-1][1] = True
            part = part[lead.end():]
            found = _CITATION.findall(part)
        words = re.findall(r"\w+", _CITATION.sub("", part))
        if len(words) >= MIN_WORDS:
            statements.append([part.strip(), bool(found)])
    marks = claim_marks(repo, [(rep, start, end) for _, rep, start, end in cited])
    return {
        "cited": [{"locator": f"{i}/{r}:{s}-{e}", "status": m} for (i, r, s, e), m in zip(cited, marks)],
        "unknown": list(unknown),
        "uncited": [s for s, ok in statements if not ok],
    }
