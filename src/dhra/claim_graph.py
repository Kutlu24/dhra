"""Evidence and claim graph (Master section 4): inspectable source -> passage -> claim edges.

A read-only view over the event log. Nothing here searches, judges or changes a
status: every edge is one a researcher or a deterministic check already recorded.
The one thing a person can add is a review of a passage-claim edge
(`edge.reviewed`), which is shown beside the edge and never alters the claim.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from dhra import labels
from dhra.models import Locator
from dhra.needs_review import needs_review
from dhra.repo import DHRARepo
from dhra.status import ClaimAssessment, Status

RELATIONS = ("supports", "contradicts", "negates")
_FIELDS = (("supports", "supporting"), ("contradicts", "contradicting"), ("negates", "negating"))
VERDICTS = ("holds", "disputed")
MAX_NOTE = 4000


@dataclass(frozen=True)
class Review:
    verdict: str  # "holds" | "disputed"
    note: str
    actor: str
    ts: str
    earlier_wording: bool  # the claim has been reworded since


@dataclass(frozen=True)
class Passage:
    key: str  # "item,rep,start,end", the locator format of the claim form
    locator: Locator
    source_id: str
    text: str  # verbatim; empty if it no longer resolves
    kind: str  # of the representation: transcription, translation, ...
    excluded: str  # reason, or ""
    label: str  # classification, or ""


@dataclass(frozen=True)
class Edge:
    relation: str  # "supports" | "contradicts" | "negates"
    passage: str  # Passage.key
    claim_id: str
    reviews: tuple[Review, ...] = ()  # the latest of each reviewer

    @property
    def disputed(self) -> bool:
        return any(r.verdict == "disputed" for r in self.reviews)


@dataclass(frozen=True)
class Premise:
    claim_id: str  # the inference
    premise: str  # "claim:<id>" or a Passage.key


@dataclass(frozen=True)
class SourceLink:
    kind: str  # "shared_descent" | "judged_independent"
    items: tuple[str, ...]
    detail: str


@dataclass(frozen=True)
class ClaimNode:
    assessment: ClaimAssessment
    statement_type: str  # translation key suffix, ADR 0001
    witnesses: tuple[tuple[str, ...], ...]  # supporting sources, texts that descend from one another counted once
    review_reasons: tuple[str, ...]
    removed_evidence: tuple[str, ...]  # reasons given when counter-evidence was left out
    edges: int = 0
    unreviewed: int = 0
    disputed: int = 0


@dataclass(frozen=True)
class Graph:
    claims: dict[str, ClaimNode] = field(default_factory=dict)
    passages: dict[str, Passage] = field(default_factory=dict)
    edges: tuple[Edge, ...] = ()
    premises: tuple[Premise, ...] = ()
    source_links: tuple[SourceLink, ...] = ()
    corpus_version: str = ""


def key_of(locator: Locator) -> str:
    return f"{locator.item_id},{locator.rep_id},{locator.start},{locator.end}"


def statement_type(assessment: ClaimAssessment) -> str:
    """ADR 0001: the distinctions of Master section 4, expressed with E-codes and statement types."""
    if assessment.about_literature:
        return "literature"
    if assessment.premises:
        return "hypothesis"
    return {
        Status.ATTESTED: "supported", Status.CORROBORATED: "supported", Status.SINGLE_WITNESS: "supported",
        Status.INFERRED: "hypothesis", Status.CONTESTED: "contradicted", Status.NEGATIVE: "contradicted",
        Status.UNSUPPORTED: "unsupported", Status.OUT_OF_SCOPE: "outside",
    }[assessment.status]


def _closure(claim_id: str, claims: dict[str, ClaimAssessment]) -> list[str]:
    """The claim and every claim it is inferred from."""
    wanted, queue = [], [claim_id]
    while queue:
        current = queue.pop(0)
        if current in claims and current not in wanted:
            wanted.append(current)
            queue += [p[6:] for p in claims[current].premises if p.startswith("claim:")]
    return wanted


def _locator(key: str) -> Locator:
    item_id, rep_id, start, end = key.split(",")
    return Locator(item_id=item_id, rep_id=rep_id, start=int(start), end=int(end))


def _reviews(events: list[dict], claims: dict[str, ClaimAssessment]) -> dict[tuple[str, str, str], tuple[Review, ...]]:
    latest: dict[tuple[str, str, str], dict[str, Review]] = {}
    for e in events:
        if e["type"] != "edge.reviewed" or e["claim_id"] not in claims:
            continue
        at = (e["claim_id"], e["relation"], e["passage"])
        latest.setdefault(at, {})[e["actor"]] = Review(
            e["verdict"], e["note"], e["actor"], e["ts"], earlier_wording=e.get("claim_text") != claims[e["claim_id"]].claim_text)
    return {at: tuple(by_actor.values()) for at, by_actor in latest.items()}


def _witnesses(assessment: ClaimAssessment, proposal: dict | None) -> tuple[tuple[str, ...], ...]:
    supplied = [l.item_id for l in assessment.supporting]
    if proposal:
        supplied += [l["item_id"] for l in proposal["supporting"]]
    groups: list[set[str]] = [{i} for i in dict.fromkeys(supplied)]
    for cluster in (proposal or {}).get("clusters", []):
        touching = [g for g in groups if g & set(cluster["members"])]
        merged = set(cluster["members"]).union(*touching)
        groups = [g for g in groups if g not in touching] + [merged]
    return tuple(sorted(tuple(sorted(g)) for g in groups))


def build(repo: DHRARepo, claim_id: str = "") -> Graph:
    """The whole corpus, or one claim with the claims it rests on."""
    projection = repo.projection()
    claims = dict(projection.claims)
    if claim_id:
        if claim_id not in claims:
            raise ValueError("no such claim")
        wanted = _closure(claim_id, claims)
    else:
        wanted = sorted(claims)
    events = list(repo.events.read_all())
    reviews = _reviews(events, claims)
    flags = needs_review(repo)["claims"]
    by_item = labels.item_labels(repo)

    passages: dict[str, Passage] = {}

    def add(locator: Locator) -> str:
        key = key_of(locator)
        if key not in passages:
            item = projection.items.get(locator.item_id)
            rep = projection.representations.get(locator.rep_id)
            try:
                text = repo.resolve(locator).text
            except (ValueError, KeyError):
                text = ""
            excluded = projection.active_exclusions.get(locator.item_id)
            passages[key] = Passage(key, locator, item.acquisition.source_id if item else "", text, rep.kind if rep else "",
                                    excluded.reason.value if excluded else "", by_item.get(locator.item_id, ""))
        return key

    edges: list[Edge] = []
    premises: list[Premise] = []
    nodes: dict[str, ClaimNode] = {}
    links: dict[tuple, SourceLink] = {}
    standing = {e["judgement_id"]: e for _, e in repo._standing_judgements(events)}
    for current in wanted:
        assessment = claims[current]
        own: list[Edge] = []
        for relation, name in _FIELDS:
            for locator in getattr(assessment, name):
                key = add(locator)
                own.append(Edge(relation, key, current, reviews.get((current, relation, key), ())))
        edges += own
        for premise in assessment.premises:
            if premise.startswith("claim:"):
                premises.append(Premise(current, premise))
            else:
                premises.append(Premise(current, add(_locator(premise))))
        proposal = repo.descent_proposal(current)
        for cluster in (proposal or {}).get("clusters", []):
            if len(cluster["members"]) > 1:
                items = tuple(sorted(cluster["members"]))
                links[("shared_descent", items)] = SourceLink("shared_descent", items, "; ".join(cluster.get("signals", [])))
        for judgement in repo.claim_judgements(current):
            if judgement["judgement_id"] in standing:
                items = tuple(sorted(judgement["item_ids"]))
                links[("judged_independent", items)] = SourceLink("judged_independent", items,
                                                                  f"{judgement['actor']}: {judgement['grounds']}")
        removed = tuple(f"{e.get('actor') or ''}: {e['removal_reason']}".lstrip(": ") for e in events
                        if e["type"] == "claim.assessed" and e["claim_id"] == current and e.get("removal_reason"))
        nodes[current] = ClaimNode(
            assessment, statement_type(assessment), _witnesses(assessment, proposal), tuple(flags.get(current, ())), removed,
            edges=len(own), unreviewed=sum(not any(not r.earlier_wording for r in e.reviews) for e in own),
            disputed=sum(e.disputed for e in own))
    return Graph(nodes, passages, tuple(edges), tuple(premises), tuple(links.values()), repo.corpus_version().manifest_hash)


def review_edge(repo: DHRARepo, *, claim_id: str, relation: str, passage: str, verdict: str, note: str, actor: str) -> None:
    """A person's check of one edge. It stays beside the edge; the claim's status is untouched."""
    claim = repo.get_claim_assessment(claim_id)
    if claim is None or relation not in RELATIONS:
        raise ValueError("No such claim or relation.")
    if passage not in {key_of(l) for l in getattr(claim, dict(_FIELDS)[relation])}:
        raise ValueError("That passage does not stand in this relation to the claim.")
    if verdict not in VERDICTS:
        raise ValueError(f"A review says: {' or '.join(VERDICTS)}.")
    note = note.strip()
    if verdict == "disputed" and not note:
        raise ValueError("Say why you dispute this link.")
    if len(note) > MAX_NOTE:
        raise ValueError(f"The note is limited to {MAX_NOTE} characters.")
    repo.events.append("edge.reviewed", claim_id=claim_id, claim_text=claim.claim_text, relation=relation, passage=passage,
                       item_id=passage.split(",")[0], verdict=verdict, note=note, actor=actor)


def as_dict(graph: Graph, locked: frozenset[str] | set[str] = frozenset()) -> dict:
    """Nodes and typed edges, for download and for tools outside DHRA. For sources
    in `locked` (restricted zones, build spec 9.3) only ids and structure leave:
    no text, and no wording of claims or notes that touch them."""
    hidden_passages = {k for k, p in graph.passages.items() if p.locator.item_id in locked}
    hidden = {e.claim_id for e in graph.edges if e.passage in hidden_passages}
    hidden |= {p.claim_id for p in graph.premises if p.premise in hidden_passages}
    for _ in graph.claims:  # an inference may repeat what its premises say
        hidden |= {p.claim_id for p in graph.premises if p.premise.startswith("claim:") and p.premise[6:] in hidden}
    data = {
        "corpus_version": graph.corpus_version,
        "claims": [{"claim_id": c, "text": n.assessment.claim_text, "status": n.assessment.status.value,
                    "statement_type": n.statement_type, "independent_witness_groups": [list(g) for g in n.witnesses],
                    "needs_review": list(n.review_reasons), "counter_evidence_removed": list(n.removed_evidence)}
                   for c, n in graph.claims.items()],
        "passages": [{"passage": p.key, "item_id": p.locator.item_id, "source_id": p.source_id, "representation_kind": p.kind,
                      "text": p.text, "excluded": p.excluded, "classification": p.label} for p in graph.passages.values()],
        "edges": [{"from": e.passage, "relation": e.relation, "to": e.claim_id,
                   "reviews": [{"verdict": r.verdict, "note": r.note, "actor": r.actor, "ts": r.ts,
                                "made_on_earlier_wording": r.earlier_wording} for r in e.reviews]} for e in graph.edges],
        "premises": [{"inference": p.claim_id, "rests_on": p.premise} for p in graph.premises],
        "source_links": [{"kind": l.kind, "items": list(l.items), "detail": l.detail} for l in graph.source_links],
    }
    for claim in data["claims"]:
        if claim["claim_id"] in hidden:
            claim.update(text="", counter_evidence_removed=[], content_withheld=True)
    for passage in data["passages"]:
        if passage["passage"] in hidden_passages:
            passage.update(text="", content_withheld=True)
    for edge in data["edges"]:
        if edge["to"] in hidden or edge["from"] in hidden_passages:
            for review in edge["reviews"]:
                review["note"] = ""
    for link in data["source_links"]:
        if set(link["items"]) & set(locked):
            link["detail"] = ""
    return data


# --- drawing ------------------------------------------------------------------

MAX_DRAWN = 60  # passages; beyond this the picture says nothing and the table is the view


def layout(graph: Graph) -> dict | None:
    """Positions for a three-column drawing: sources, passages, claims. None if too large to draw."""
    if not graph.claims or len(graph.passages) > MAX_DRAWN:
        return None
    row = 56
    passages = sorted(graph.passages.values(), key=lambda p: (p.locator.item_id, p.locator.start, p.key))
    items = list(dict.fromkeys([p.locator.item_id for p in passages] + [i for l in graph.source_links for i in l.items]))
    claims = list(graph.claims)
    height = row * max(len(passages), len(items), len(claims), 1) + 16

    def spread(keys: list[str]) -> dict[str, int]:
        step = (height - 16) / max(len(keys), 1)
        return {k: int(8 + step * n + step / 2) for n, k in enumerate(keys)}

    at_item, at_passage, at_claim = spread(items), spread([p.key for p in passages]), spread(claims)
    lines = [{"kind": "from", "x1": 190, "y1": at_item[p.locator.item_id], "x2": 300, "y2": at_passage[p.key]} for p in passages]
    lines += [{"kind": "disputed" if e.disputed else e.relation, "x1": 560, "y1": at_passage[e.passage], "x2": 680, "y2": at_claim[e.claim_id]}
              for e in graph.edges]
    arcs = []
    for p in graph.premises:
        if p.premise.startswith("claim:") and p.premise[6:] in at_claim:
            arcs.append({"kind": "premise", "x": 940, "y1": at_claim[p.premise[6:]], "y2": at_claim[p.claim_id], "bend": 975})
        elif p.premise in at_passage:
            lines.append({"kind": "premise", "x1": 560, "y1": at_passage[p.premise], "x2": 680, "y2": at_claim[p.claim_id]})
    for link in graph.source_links:
        present = sorted((at_item[i] for i in link.items if i in at_item))
        arcs += [{"kind": link.kind, "x": 30, "y1": a, "y2": b, "bend": 2} for a, b in zip(present, present[1:])]
    short = lambda s, n: s if len(s) <= n else s[: n - 1] + "…"
    return {
        "height": height,
        "items": [{"y": y, "name": short(i, 20), "item_id": i} for i, y in at_item.items()],
        "passages": [{"y": at_passage[p.key], "text": short(" ".join(p.text.split()) or p.key, 36), "p": p} for p in passages],
        "claims": [{"y": at_claim[c], "text": short(graph.claims[c].assessment.claim_text, 34), "claim_id": c,
                    "status": graph.claims[c].assessment.status} for c in claims],
        "lines": lines,
        "arcs": arcs,
    }
