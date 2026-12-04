"""The guided demonstration (Master section 24): who fired first at Lexington
on 19 April 1775, in two eighteenth-century narratives.

Everything marked "computed" is done by DHRA's own deterministic functions
when the demonstration is built. Everything marked "prepared" was written in
advance by hand (with an AI assistant, not reviewed by a historian). No model
is called. The demonstration lives in a temporary store of its own; it never
touches anybody's corpus.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dhra.agent import describe_sources
from dhra.citations import check_answer
from dhra.disconfirm import disconfirm_search
from dhra.evidence import search
from dhra.models import Locator
from dhra.presentation import Excerpt, build_pptx
from dhra.repo import DHRARepo
from dhra.trace import audit_narrative

DATA = Path(__file__).with_name("demo_data") / "lexington.json"
CLAIM_ID = "lexington-first-shot"
CLAIM = "At Lexington on 19 April 1775 the King's troops fired first."
QUESTION = "Who fired first at Lexington, and what can these two texts actually establish?"
# (source, exact words, role)
EVIDENCE = [
    ("register", "the firing both at Lexington and Concord was commenced by the troops", "supporting"),
    ("warren", "he, with wanton precipitation, ordered his troops to fire", "supporting"),
    ("register", "It was said in the Gazette, that the troops were first fired upon from some neighbouring houses", "contradicting"),
]
OPEN = ("register", "some scattering shots were first fired")


@dataclass(frozen=True)
class Demo:
    repo: DHRARepo
    sources: list[dict]  # data of each source plus item_id, rep_id, sha256
    evidence: list[dict]
    search_hits: list
    counter: list[tuple[str, list]]
    criticism: list[dict]
    verified: list[dict]
    synthesis: str
    check: dict
    audit: list
    claim: object


def _locate(repo: DHRARepo, source: dict, words: str) -> Locator:
    text = repo.projection().representations[source["rep_id"]].text
    start = text.index(words)  # a quotation that is not in the text is a bug in this file
    return Locator(source["item_id"], source["rep_id"], start, start + len(words))


def build(root: Path) -> Demo:
    repo = DHRARepo(root)
    sources = []
    for source in json.loads(DATA.read_text(encoding="utf-8"))["sources"]:
        item_id, rep_id = repo.ingest_text(source["text"], source_id=source["source_id"], access_basis="public_domain",
                                           redistributable=True, original_reference=f"{source['url']} (revision {source['revision']})")
        for predicate in ("title", "creator", "date", "place", "language"):
            repo.add_assertion(subject_item_id=item_id, predicate=predicate, value=source[predicate],
                               original_expression=source[predicate], asserted_by="demonstration", confidence="stated")
        sources.append({**source, "item_id": item_id, "rep_id": rep_id,
                        "sha256": repo.projection().items[item_id].blob_sha256})
    by_key = {s["key"]: s for s in sources}
    evidence = [{"source": by_key[k], "words": words, "role": role, "locator": _locate(repo, by_key[k], words)}
                for k, words, role in EVIDENCE]
    repo.assess_claim(claim_id=CLAIM_ID, claim_text=CLAIM, actor="demonstration",
                      supporting=[e["locator"] for e in evidence if e["role"] == "supporting"],
                      contradicting=[e["locator"] for e in evidence if e["role"] == "contradicting"])
    hits = search(repo, "first").evidence
    outcomes = disconfirm_search(repo, CLAIM, ["fired upon", "obscurity", "provincials fired first"]).outcomes
    counter = [(o.query, o.response.evidence) for o in outcomes]
    verified = []
    for e in evidence:
        resolved = repo.resolve(e["locator"])
        verified.append({**e, "matches": resolved.text == e["words"]})
    unnamed = _locate(repo, by_key[OPEN[0]], OPEN[1])
    refs = [f"[{l.item_id}/{l.rep_id}:{l.start}-{l.end}]" for l in [*(e["locator"] for e in evidence), unnamed]]
    synthesis = (
        f"The Annual Register concludes from depositions and prisoners' evidence that the troops began the firing {refs[0]}. "
        f"Warren, writing thirty years later, attributes an order to fire to the British commander {refs[1]}. "
        f"The Register also reports a contrary statement printed in the Gazette {refs[2]}. "
        f"Its own narrative of the moment names no one who fired the first shots {refs[3]}. "
        "Two narratives that may draw on the same depositions are not shown to be independent witnesses."
    )
    check = check_answer(repo, synthesis, [*(e["locator"] for e in evidence), unnamed])
    return Demo(repo, sources, evidence, list(hits), counter, describe_sources(repo, [s["item_id"] for s in sources]),
                verified, synthesis, check, audit_narrative(repo.events), repo.projection().claims[CLAIM_ID])


@lru_cache(maxsize=1)
def instance() -> Demo:
    """One per process. The directory lives as long as the process."""
    holder = tempfile.TemporaryDirectory(prefix="dhra-demo-")
    demo = build(Path(holder.name))
    demo.repo.visitors_only = True  # a visitor's search is not written down for the next visitor
    _KEEP.append(holder)
    return demo


_KEEP: list = []

SEMINAR = [
    "Before reading: what would you need to know about each text to weigh it? (author, date, purpose, sources)",
    "Mark every sentence in the two texts that says who fired. Which are observation, report of others, or conclusion?",
    "The Register reports the Gazette's statement and then argues against it. Reconstruct the argument. What does it assume?",
    "Warren names an order that the Register does not mention. What would corroborate it, and where would you look?",
    "Write two sentences these texts support and one popular sentence about Lexington that they do not.",
]


def presentation(demo: Demo) -> bytes:
    passages = [Excerpt(e["locator"], e["words"], e["locator"].start) for e in demo.evidence]
    outline = {"title": "Who fired first at Lexington?", "subtitle": "Two eighteenth-century narratives; prepared demonstration",
               "slides": [
                   {"title": "The question", "bullets": [QUESTION], "notes": "", "sources": []},
                   {"title": "The Register's conclusion", "bullets": ["It weighs depositions and concludes the troops began."], "notes": "", "sources": [1]},
                   {"title": "Warren's account", "bullets": ["An order to fire, told thirty years later."], "notes": "", "sources": [2]},
                   {"title": "The contrary statement", "bullets": ["Reported from the Gazette, and disputed by the Register."], "notes": "", "sources": [3]},
                   {"title": "What stays open", "bullets": ["Contested in these texts.", "Independence of the two accounts is not shown."], "notes": "", "sources": []},
               ]}
    return build_pptx(outline, passages, lang="en", topic=CLAIM, corpus_version=demo.repo.corpus_version().manifest_hash)
