"""Teaching material built from assessed claims, with their status kept
(addendum A2-9). No model is involved: the wording is the claim's own or the
instructor's, and it is refused when it says more than the status allows."""

from __future__ import annotations

import io
from dataclasses import dataclass

from pptx import Presentation
from pptx.util import Pt

from dhra.drafting import create_draft
from dhra.labels import claim_labels, locked_items
from dhra.needs_review import needs_review
from dhra.repo import DHRARepo
from dhra.status import Status, lint_certainty, lint_e6_text

MARKS = {
    "E1": "attested in a source", "E2": "corroborated by independent sources", "E3": "inferred from stated premises",
    "E4": "CONTESTED: the sources disagree", "E5": "single witness only", "E6": "not found in the searched corpus",
    "E7": "a source states it did not occur", "E8": "outside what this corpus can address",
}


@dataclass(frozen=True)
class Statement:
    claim_id: str
    text: str = ""  # empty: the claim's own wording (E6: its scoped absence note)
    simplification: str = ""  # set for a pedagogical simplification: what it leaves out


@dataclass(frozen=True)
class Slide:
    claim_id: str
    status: str
    text: str
    mark: str
    simplification: str
    locators: tuple[str, ...]
    flags: tuple[str, ...]


def build_slides(repo: DHRARepo, statements: list[Statement]) -> list[Slide]:
    if not statements:
        raise ValueError("Choose at least one assessed claim.")
    projection = repo.projection()
    flagged = needs_review(repo)["claims"]
    locked = locked_items(repo)
    labels = claim_labels(repo)
    slides = []
    for s in statements:
        claim = projection.claims.get(s.claim_id)
        if claim is None:
            raise ValueError(f"No assessed claim has the id {s.claim_id!r}.")
        cited = (*claim.supporting, *claim.contradicting, *claim.negating)
        if labels.get(s.claim_id) in ("restricted", "community-protocol") and (locked & {l.item_id for l in cited} or not cited):
            raise ValueError(f"Claim {s.claim_id!r} rests on restricted material. Unlock the source first, with a justification.")
        text = s.text.strip() or (claim.note if claim.status == Status.UNSUPPORTED else claim.claim_text)
        if claim.status == Status.UNSUPPORTED:
            lint_e6_text(text)
            lint_e6_text(s.simplification)
        lint_certainty(text, claim.status)
        lint_certainty(s.simplification, claim.status)
        locators = tuple(f"{role} {l.item_id}/{l.rep_id}:{l.start}-{l.end}"
                         for role, group in (("supports", claim.supporting), ("contradicts", claim.contradicting), ("negates", claim.negating))
                         for l in group) + tuple(f"premise {p}" for p in claim.premises)
        slides.append(Slide(s.claim_id, claim.status.value, text, MARKS[claim.status.value], s.simplification.strip(), locators,
                            tuple(flagged.get(s.claim_id, ()))))
    return slides


def as_markdown(title: str, slides: list[Slide], corpus_version: str) -> str:
    lines = [f"# {title}", "", f"Built from assessed claims; corpus version {corpus_version[:12]}.", ""]
    for slide in slides:
        lines += [f"## [{slide.status} - {slide.mark}] {slide.text}", f"Claim: {slide.claim_id}"]
        if slide.simplification:
            lines.append(f"Pedagogical simplification; it leaves out: {slide.simplification}")
        if slide.flags:
            lines.append(f"NEEDS REVIEW: {'; '.join(slide.flags)}")
        lines += [f"- {l}" for l in slide.locators] + [""]
    return "\n".join(lines)


def as_pptx(title: str, slides: list[Slide], corpus_version: str) -> bytes:
    deck = Presentation()
    first = deck.slides.add_slide(deck.slide_layouts[0])
    first.shapes.title.text = title
    first.placeholders[1].text = f"Built from assessed claims; corpus version {corpus_version[:12]}"
    for slide in slides:
        page = deck.slides.add_slide(deck.slide_layouts[1])
        page.shapes.title.text = f"{slide.status}: {slide.mark}"
        body = [slide.text, f"Claim {slide.claim_id}"]
        if slide.simplification:
            body.append(f"Simplified; leaves out: {slide.simplification}")
        if slide.flags:
            body.append("NEEDS REVIEW")
        page.placeholders[1].text = "\n".join(body)
        for paragraph in page.placeholders[1].text_frame.paragraphs:
            paragraph.font.size = Pt(20)
        page.notes_slide.notes_text_frame.text = "\n".join([*slide.locators, *slide.flags])
    out = io.BytesIO()
    deck.save(out)
    return out.getvalue()


def make(repo: DHRARepo, *, title: str, statements: list[Statement], actor: str) -> tuple[str, list[Slide]]:
    """Records the deck as a draft that depends on its claims; returns (draft_id, slides)."""
    slides = build_slides(repo, statements)
    text = as_markdown(title.strip() or "Seminar", slides, repo.corpus_version().manifest_hash)
    draft_id = create_draft(repo, kind="claim_deck", text=text, actor=actor, depends_on=[s.claim_id for s in slides])
    return draft_id, slides
