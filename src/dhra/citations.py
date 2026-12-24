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

_DASH = "\u2010\u2011\u2012\u2013\u2014\u2212"  # some models write a place as 12\u201134; the place is the same
_CITATION = re.compile(rf"([0-9A-Za-z_-]+)/([0-9A-Za-z_-]+):(\d+)[-{_DASH}](\d+)")
_SENTENCE_END = re.compile(r"(?<=[.!?。！？؟])\s+|\n+")
_LEADING = re.compile(r"^\s*(?:\[[^\]]*\d+[-\u2010-\u2014\u2212]\d+[^\]]*\]\s*[.,;]?\s*)+")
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
          re.compile(r"\u00bb([^\u00ab\u00bb]+)\u00ab"), re.compile(r"\u201e([^\u201e\u201c\u201d]+)[\u201c\u201d]"),
          # single marks: an opening mark never follows a letter and a closing one is never followed by one, so the
          # apostrophes of "don't" and "the king's men" open and close nothing; '75 is a year, not a quotation
          re.compile(r"(?<!\w)\u2018(?=\S)((?:[^\u2018\u2019\n]|(?<=\w)\u2019(?=\w))+)\u2019(?!\w)"),
          re.compile(r"\u201a(?=\S)((?:[^\u201a\u2018\u2019\n]|(?<=\w)\u2019(?=\w))+)[\u2018\u2019](?!\w)"),
          re.compile(r"\u2039([^\u2039\u203a\n]+)\u203a"),
          re.compile(r"(?<!\w)'(?=[^\s\d'])((?:[^'\n]|(?<=\w)'(?=\w))+)(?<=[^\s])'(?!\w)")]
_EDITORIAL = re.compile(r"\s*\[[^\]\s]{1,12}\]\s*")  # short bracketed sigla such as [A21b] or [12]
_ELLIPSIS_OR_BRACKET = re.compile(r"\u2026|\.{3}|\[[^\]]*\]")


def _norm(text: str) -> str:
    """For comparing words: white space, letter case and the typographer's choices (kind of dash and of quotation mark, soft
    hyphens) do not make a quotation false. Every letter, digit and other mark still counts."""
    text = re.sub(r"[\u00ad\u200b\u2060]", "", text)
    text = re.sub(r"[\u2018\u2019\u201a\u201b]", "'", text)
    text = re.sub(r"[\u201c\u201d\u201e\u00ab\u00bb]", '"', text)
    text = re.sub(r"\s*[\u2013\u2014]\s*|\s+--?\s+|--", " - ", text)
    text = re.sub(r"[\u2010\u2011\u2012\u2212]", "-", text)
    return re.sub(r"\s+", " ", text).casefold()


def _quotes(text: str, least: int = MIN_WORDS, most: int | None = None) -> list[tuple[str, int]]:
    """(quoted words, position in `text`) for every quotation of `least` to `most` words; `text` has no markdown stress."""
    found: list[tuple[str, int]] = []
    for pair in _PAIRS:
        found += [(m.group(1), m.start(1)) for m in pair.finditer(text)]
    straight = text.split('"')
    if len(straight) % 2 == 1:  # an even number of straight marks: the odd segments are quoted
        offset = 0
        for n, segment in enumerate(straight):
            if n % 2 == 1:
                found.append((segment, offset))
            offset += len(segment) + 1
    spans = []
    for raw, pos in found:
        inner = _CITATION.sub("", raw).strip(" .,;:")
        if least <= len(re.findall(r"\w+", inner)) <= (most or 10**9):
            spans.append((inner, pos))
    return spans


def quoted_spans(answer: str) -> list[str]:
    """Spans of at least MIN_WORDS words inside quotation marks (straight pairs, curly pairs, guillemets),
    markdown stress and citation locators removed."""
    return [inner for inner, _pos in _quotes(answer.replace("**", "").replace("__", ""))]


def verbatim(span: str, passages: list[str]) -> bool:
    """A quoted span is verbatim if every fragment of it between ellipses or [...] (of at least 3 words) stands
    literally in one shown passage. Joining fragments with an ellipsis is an honest way to quote; inventing words
    inside a fragment is not."""
    fragments = [f.strip(" .,;:") for f in _ELLIPSIS_OR_BRACKET.split(span)]
    # connecting words of one or two between ellipses are let through, unless the quotation has nothing longer
    fragments = [f for f in fragments if len(re.findall(r"\w+", f)) >= 3] or [f for f in fragments if re.search(r"\w", f)]
    texts = [_norm(_EDITORIAL.sub(" ", p)) for p in passages]  # an editor's [A21b] inside a passage does not make a quotation false
    return all(any(_norm(_EDITORIAL.sub(" ", f)) in t for t in texts) for f in fragments) if fragments else True


def _quoted_ranges(text: str) -> list[tuple[int, int]]:
    """Where quotations in double marks stand, line by line (an unpaired mark reaches no further than its line)."""
    ranges = []
    for line in re.finditer(r"[^\n]+", text):
        for pattern in (r"\u201c[^\u201c\u201d]*\u201d", r"\u00ab[^\u00ab\u00bb]*\u00bb", r"\u201e[^\u201e\u201c\u201d]*[\u201c\u201d]",
                        *([r'"[^"]*"'] if line.group().count('"') % 2 == 0 else [])):
            ranges += [(line.start() + m.start(), line.start() + m.end()) for m in re.finditer(pattern, line.group())]
    return ranges


def _statements(answer: str) -> list[dict]:
    """The answer in reading order: {"raw": the text with its trailing whitespace, "statement": the sentence when it counts
    as one (else ""), "cited": whether it carries a citation, "locators": the (item, rep, start, end) strings it carries --
    its own, plus any set after the full stop that follows it, never those of another sentence}."""
    pieces, last = [], 0
    quoted = _quoted_ranges(answer)
    for m in _SENTENCE_END.finditer(answer):
        if "\n" not in m.group() and any(a < m.start() and m.end() < b for a, b in quoted):
            continue  # a full stop inside a quotation does not end the sentence that quotes
        pieces.append((answer[last:m.start()], m.group()))
        last = m.end()
    pieces.append((answer[last:], ""))
    items: list[dict] = []
    for part, sep in pieces:
        found = _CITATION.findall(part)
        item = {"raw": part + sep, "statement": "", "cited": bool(found), "locators": found}
        lead = _LEADING.match(part)
        if lead:  # a citation set after the full stop belongs to the sentence before
            for earlier in reversed(items):
                if earlier["statement"]:
                    earlier["cited"] = True
                    earlier["locators"] = earlier["locators"] + _CITATION.findall(part[:lead.end()])
                    break
            part = part[lead.end():]
            found = _CITATION.findall(part)
            item["cited"] = bool(found)
            item["locators"] = found
        words = re.findall(r"\w+", _CITATION.sub("", part))
        lead_in = part.rstrip().endswith((":", "\uff1a"))  # "The sources state the following:" announces a list; it claims nothing itself
        if len(words) >= MIN_WORDS and not lead_in:
            item["statement"] = part.strip()
        items.append(item)
    return items


def cited_statements(answer: str) -> list[tuple[str, list[str]]]:
    """[(sentence without its citations, [place])] for every statement that cites something."""
    return [(" ".join(re.sub(r"[\[\u3010]\s*[\]\u3011]", "", _CITATION.sub("", i["statement"])).split()), [f"{a}/{b}:{c}-{d}" for a, b, c, d in i["locators"]])
            for i in _statements(answer.replace("**", "").replace("__", "")) if i["statement"] and i["cited"]]


def annotate(answer: str) -> list[dict]:
    """The answer as [{"text", "unsourced"}] segments for display: a sentence that makes a statement and cites nothing is
    flagged, unless the whole answer cites nothing (a refusal such as "I don't know" is then not marked sentence by sentence). Joining the texts gives the answer back unchanged."""
    items = _statements(answer)
    if not any(i["cited"] for i in items if i["statement"]):  # nothing cited at all: one note says so (check["cites_nothing"])
        return [{"text": i["raw"], "unsourced": False} for i in items]
    return [{"text": i["raw"], "unsourced": bool(i["statement"]) and not i["cited"]} for i in items]


def locator_problem(repo: DHRARepo, key: tuple[str, str, int, int], shown: set[tuple[str, str, int, int]]) -> str:
    """"" when a cited place is one the model was shown and still resolves; else a reason code:
    reversed_or_empty, unknown_representation, wrong_item, out_of_range, item_excluded, not_shown."""
    item_id, rep_id, start, end = key
    if start >= end:
        return "reversed_or_empty"
    projection = repo.projection()
    rep = projection.representations.get(rep_id)
    if rep is None:
        return "unknown_representation"
    if rep.item_id != item_id:
        return "wrong_item"
    if end > len(rep.text):
        return "out_of_range"
    if item_id in projection.active_exclusions:
        return "item_excluded"
    return "" if key in shown else "not_shown"


def short_claims(answer: str) -> list[str]:
    """Sentences too short to count as statements (`MIN_WORDS`) that still end like a sentence: "Yes.", "All agreed.".
    Headings and list labels do not. They are listed so that a person can look; nothing is concluded from their words."""
    out = []
    for i in _statements(answer.replace("**", "").replace("__", "")):
        if i["statement"]:
            continue
        raw = _CITATION.sub("", i["raw"]).strip()
        words = re.findall(r"\w+", raw)
        if words and len(words) < MIN_WORDS and raw[-1] in ".!?。！？؟" and not raw.lstrip().startswith("#"):
            out.append(raw)
    return out


def check_answer(repo: DHRARepo, answer: str, shown: list[Locator], passages: list[Passage] | None = None,
                 question: str = "") -> dict:
    """{"cited": [{"locator", "status"}], "unknown": [locator], "uncited": [sentence], "cites_nothing": bool,
     "unverified_quotes": [span], "misplaced_quotes": [span], "short_quotes": [span], "unknown_reasons": {locator: reason}, "short_claims": [sentence],
     "no_valid_citation": bool}

    A cited place counts only if the model was shown it and it still resolves (`locator_problem`); every other one is
    `unknown`, with its reason in `unknown_reasons`. `no_valid_citation` is true when the answer, of whatever length,
    has no such place at all: then none of it is evidence, a one-word answer included.

    `passages`: the excerpts the model was shown. Given them, every quoted span of the answer must stand literally in
    the passage its own sentence cites (a quotation joined with an ellipsis counts if each part does); a quotation in a
    sentence that cites nothing may stand in any shown passage. The spans that do not are listed. Words the answer
    quotes from the user's own `question` are not quotations of the corpus and are left out. `misplaced_quotes` are those of
    them whose words do stand in another passage that was shown: the words are real, the source named for them is not.
    `short_quotes`: quoted words (two or three) that are not in the passage; often a term or a title, so only worth a look."""
    known = {(l.item_id, l.rep_id, l.start, l.end) for l in shown}
    cited: dict[tuple, None] = {}
    unknown: dict[str, str] = {}
    for part in _SENTENCE_END.split(answer):
        for item_id, rep_id, start, end in _CITATION.findall(part):
            key = (item_id, rep_id, int(start), int(end))
            problem = locator_problem(repo, key, known)
            if not problem:
                cited[key] = None
            else:
                unknown[f"{item_id}/{rep_id}:{start}-{end}"] = problem
    statements = [i for i in _statements(answer) if i["statement"]]
    marks = claim_marks(repo, [(rep, start, end) for _, rep, start, end in cited])
    unverified = [] if passages is None else _unverified_quotes(answer, passages, question, cited)
    return {
        "cited": [{"locator": f"{i}/{r}:{s}-{e}", "status": m} for (i, r, s, e), m in zip(cited, marks)],
        "unknown": list(unknown),
        "unknown_reasons": dict(unknown),
        "uncited": [i["statement"] for i in _statements(answer) if i["statement"] and not i["cited"]],
        "cites_nothing": bool(statements) and not any(i["cited"] for i in statements) and not unknown,
        "no_valid_citation": bool(answer.strip()) and not cited,
        "short_claims": short_claims(answer),
        "unverified_quotes": unverified,
        "misplaced_quotes": [q for q in unverified if verbatim(q, [p.text for p in passages or []])],
        "short_quotes": [] if passages is None else _unverified_quotes(answer, passages, question, cited, 2, MIN_WORDS - 1),
    }


def _unverified_quotes(answer: str, passages: list[Passage], question: str, cited: dict[tuple, None],
                       least: int = MIN_WORDS, most: int | None = None) -> list[str]:
    """Quotations that stand in no passage they may stand in: the passages their own sentence cites (cited and valid), or,
    where that sentence cites none, any shown passage."""
    clean = answer.replace("**", "").replace("__", "")
    by_key = {(p.locator.item_id, p.locator.rep_id, p.locator.start, p.locator.end): p.text for p in passages}
    everything = list(by_key.values())
    pieces, offset = [], 0
    for item in _statements(clean):
        pieces.append((offset, offset + len(item["raw"]), item["locators"]))
        offset += len(item["raw"])
    out = []
    for quote, pos in _quotes(clean, least, most):
        if _norm(quote) in _norm(question):
            continue
        end = pos + len(quote)
        keys = [(i, r, int(s), int(e)) for a, b, found in pieces if a < end and pos < b for i, r, s, e in found]
        own = [by_key[k] for k in keys if k in cited and k in by_key]
        if not verbatim(quote, own or everything):
            out.append(quote)
    return out
