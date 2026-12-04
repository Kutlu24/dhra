"""Methods-statement export -- DHRA_BUILD_SPEC.md section 11.4 and the
Phase 4 exit test: "A generated methods statement contains everything
Section 11.4 requires and round-trips through the export test."

Section 11.4 requires: corpus definition and version hash; acquisition
sources with dates, access conditions and licence basis; the
transformation chain with tool versions; selection criteria with counts
at each stage; exclusion summary by reason; the full query set; model
identities and versions used, with purposes; and a statement of known
limitations drawn from the bias report (including access failures).

Every field here is read from real event-log state -- nothing is
templated prose. `model_invocations` is real and (truthfully) empty in
this repo: no LLM-calling layer exists yet to emit `model.invoked`
events (OPEN_QUESTIONS.md #7/#11/#14) -- an empty list is the honest
answer, not a gap to paper over.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from dhra.erasure import claims_touching
from dhra.lexicon import LEXICON_SOURCE, LEXICON_VERSION
from dhra.bias import BiasReport, compute_bias_report
from dhra.corpus import CorpusVersion, corpus_version_from_projection
from dhra.store.events import EventLog
from dhra.store.projection import Projection, fold


@dataclass(frozen=True)
class SourceSummary:
    source_id: str
    item_count: int
    access_basis: tuple[str, ...]  # distinct values seen
    licence_ids: tuple[str, ...]  # distinct, non-null
    earliest_retrieved_at: str
    latest_retrieved_at: str


@dataclass(frozen=True)
class TransformationSummary:
    producer: str
    producer_version: str
    kind: str
    count: int


@dataclass(frozen=True)
class QueryRecord:
    query: str
    variants: tuple[str, ...]
    ts: str


@dataclass(frozen=True)
class ModelInvocationRecord:
    model: str
    purpose: str
    ts: str
    prompt_sha256: str = ""
    parameters: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ExternalSearchRecord:
    """Searches outside the evidence channel: outside services and candidates by meaning."""
    tool: str
    query: str
    ts: str


# what may appear in a published statement; anything else in a call's parameters stays in the log
_PUBLIC_PARAMETERS = ("profile", "location", "temperature", "max_tokens", "passages_embedded")
_EXTERNAL_SEARCH_TOOLS = ("literature_search", "literature_watch", "web_search", "search_by_meaning")


@dataclass(frozen=True)
class MethodsStatement:
    corpus_version: str
    corpus_item_count: int
    generated_at: str
    acquisition_sources: tuple[SourceSummary, ...]
    transformation_chain: tuple[TransformationSummary, ...]
    selection_criteria: dict
    exclusion_summary: tuple[dict, ...]
    query_set: tuple[QueryRecord, ...]
    model_invocations: tuple[ModelInvocationRecord, ...]
    limitations: tuple[str, ...]
    bias_report: BiasReport
    external_searches: tuple[ExternalSearchRecord, ...] = ()
    corroborations: tuple[dict, ...] = ()  # the grounds of every E2
    erasures: tuple[dict, ...] = ()  # content-free: that the record is incomplete, and since when
    source_criticism: tuple[dict, ...] = ()
    edge_reviews: tuple[dict, ...] = ()
    model_responses: tuple[dict, ...] = ()
    lexicon: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "corpus_version": self.corpus_version,
            "corpus_item_count": self.corpus_item_count,
            "generated_at": self.generated_at,
            "acquisition_sources": [
                {
                    "source_id": s.source_id,
                    "item_count": s.item_count,
                    "access_basis": list(s.access_basis),
                    "licence_ids": list(s.licence_ids),
                    "earliest_retrieved_at": s.earliest_retrieved_at,
                    "latest_retrieved_at": s.latest_retrieved_at,
                }
                for s in self.acquisition_sources
            ],
            "transformation_chain": [
                {"producer": t.producer, "producer_version": t.producer_version, "kind": t.kind, "count": t.count}
                for t in self.transformation_chain
            ],
            "selection_criteria": self.selection_criteria,
            "exclusion_summary": list(self.exclusion_summary),
            "query_set": [{"query": q.query, "variants": list(q.variants), "ts": q.ts} for q in self.query_set],
            "model_invocations": [{"model": m.model, "purpose": m.purpose, "ts": m.ts, "prompt_sha256": m.prompt_sha256,
                                   "parameters": m.parameters} for m in self.model_invocations],
            "corroborations": list(self.corroborations),
            "erasures": list(self.erasures),
            "source_criticism": list(self.source_criticism),
            "edge_reviews": list(self.edge_reviews),
            "model_responses": list(self.model_responses),
            "lexicon": self.lexicon,
            "external_searches": [{"tool": s.tool, "query": s.query, "ts": s.ts} for s in self.external_searches],
            "limitations": list(self.limitations),
            "bias_report": {
                "total_items": self.bias_report.total_items,
                "warnings": list(self.bias_report.warnings),
                "dominant_source_warning": self.bias_report.dominant_source_warning,
                "period_gap_warning": self.bias_report.period_gap_warning,
                "missing_languages": list(self.bias_report.missing_languages),
                "access_failure_count": self.bias_report.access_failure_count,
            },
        }


def _corroborations(events: list[dict], projection, withheld: set[str]) -> tuple[dict, ...]:
    judgements = {e["judgement_id"]: e for e in events if e["type"] == "independence.asserted"}
    latest = {e["claim_id"]: e for e in events if e["type"] == "claim.assessed"}
    hidden_claims = claims_touching(events, withheld)
    found = []
    for claim_id, e in sorted(latest.items()):
        if e["status"] != "E2":
            continue
        basis = e.get("basis") or {}
        hidden = claim_id in hidden_claims or bool(withheld & set(basis.get("items", [])))
        found.append({
            "claim_id": claim_id, "rule": basis.get("rule", ""), "pairs": basis.get("pairs", []),
            "judgements": [{"judgement_id": j, "actor": judgements[j].get("actor"), "items": judgements[j].get("item_ids"),
                            "grounds": "" if hidden or withheld & set(judgements[j].get("item_ids") or [])
                            else judgements[j].get("grounds", "")}
                           for j in basis.get("judgements", []) if j in judgements],
        })
    return tuple(found)


def _criticism(events: list[dict], withheld: set[str]) -> tuple[dict, ...]:
    """Standing source criticism: who stands for it, and whether a model suggested it."""
    standing: dict[str, dict] = {}
    proposed = {e["criticism_id"]: e for e in events if e["type"] == "criticism.proposed"}
    for e in events:
        if e["type"] == "criticism.recorded":
            standing[e["criticism_id"]] = {**e, "model": ""}
        elif e["type"] == "criticism.decided" and e["decision"] == "accept" and e["criticism_id"] in proposed:
            standing[e["criticism_id"]] = {**proposed[e["criticism_id"]], "actor": e["actor"], "ts": e["ts"]}
        elif e["type"] == "criticism.withdrawn":
            standing.pop(e["criticism_id"], None)
    return tuple({"item_id": e["item_id"], "field": e["field"],
                  "text": "" if withheld & {e["item_id"], (e.get("evidence") or {}).get("item_id")} else e["text"],
                  "source_class": e.get("source_class", ""), "actor": e["actor"], "ts": e["ts"], "suggested_by_model": e.get("model", "")}
                 for e in standing.values())


def _edge_reviews(events: list[dict], withheld: set[str]) -> tuple[dict, ...]:
    """The latest check each person made of each passage-claim link."""
    latest = {(e["claim_id"], e["relation"], e["passage"], e["actor"]): e for e in events if e["type"] == "edge.reviewed"}
    hidden = claims_touching(events, withheld)  # a note on one passage may repeat another, withheld one
    return tuple({"claim_id": e["claim_id"], "relation": e["relation"], "passage": e["passage"], "verdict": e["verdict"],
                  "note": "" if e["item_id"] in withheld or e["claim_id"] in hidden else e["note"], "actor": e["actor"], "ts": e["ts"]}
                 for e in latest.values())


def _responses(events: list[dict]) -> tuple[dict, ...]:
    """Per answered call: what was asked (hashes), where it went, what came back."""
    asked = {(e.get("prompt_sha256"), e["model"]): e.get("parameters") or {} for e in events if e["type"] == "model.invoked"}
    return tuple(
        {**{k: e.get(k) for k in ("model", "purpose", "ts", "prompt_sha256", "response_sha256", "latency_ms")},
         **{k: asked.get((e.get("prompt_sha256"), e["model"]), {}).get(k, "") for k in ("destination", "label", "template_sha256")}}
        for e in events if e["type"] == "model.completed")


def build_methods_statement(event_log: EventLog, *, expected_languages: set[str] | None = None, seq: int | None = None,
                            withheld: set[str] | None = None) -> MethodsStatement:
    events = list(event_log.read_up_to(seq) if seq is not None else event_log.read_all())
    projection = fold(events)
    version = corpus_version_from_projection(projection)
    bias_report = compute_bias_report(projection, expected_languages=expected_languages)

    by_source: dict[str, list] = {}
    for item_id in version.item_ids:
        item = projection.items[item_id]
        by_source.setdefault(item.acquisition.source_id, []).append(item)
    acquisition_sources = tuple(
        SourceSummary(
            source_id=source_id,
            item_count=len(items),
            access_basis=tuple(sorted({i.acquisition.access_basis for i in items})),
            licence_ids=tuple(sorted({i.acquisition.licence_id for i in items if i.acquisition.licence_id})),
            earliest_retrieved_at=min(i.acquisition.retrieved_at for i in items).isoformat(),
            latest_retrieved_at=max(i.acquisition.retrieved_at for i in items).isoformat(),
        )
        for source_id, items in sorted(by_source.items())
    )

    by_transform: dict[tuple[str, str, str], int] = {}
    for rep in projection.representations.values():
        key = (rep.producer, rep.producer_version, rep.kind)
        by_transform[key] = by_transform.get(key, 0) + 1
    transformation_chain = tuple(
        TransformationSummary(producer=p, producer_version=v, kind=k, count=c)
        for (p, v, k), c in sorted(by_transform.items())
    )

    total_acquired = len(projection.items)
    total_included = len(version.item_ids)
    total_excluded = total_acquired - total_included
    selection_criteria = {
        "total_acquired": total_acquired,
        "total_excluded": total_excluded,
        "total_included": total_included,
    }

    exclusion_counts: dict[str, int] = {}
    for excl in projection.active_exclusions.values():
        exclusion_counts[excl.reason.value] = exclusion_counts.get(excl.reason.value, 0) + 1
    exclusion_summary = tuple({"reason": r, "count": c} for r, c in sorted(exclusion_counts.items()))

    query_events = [e for e in events if e["type"] == "tool.invoked" and e.get("tool") == "search_evidence"]
    query_set = tuple(
        QueryRecord(
            query=e["parameters"]["query"],
            variants=tuple(e["parameters"].get("variants") or ()),
            ts=e["ts"],
        )
        for e in query_events
    )

    model_events = [e for e in events if e["type"] == "model.invoked"]
    model_invocations = tuple(
        ModelInvocationRecord(
            model=e["model"], purpose=e["purpose"], ts=e["ts"], prompt_sha256=e.get("prompt_sha256") or "",
            parameters={k: v for k, v in (e.get("parameters") or {}).items() if k in _PUBLIC_PARAMETERS},
        )
        for e in model_events
    )
    external_searches = tuple(
        ExternalSearchRecord(tool=e["tool"], query=(e.get("parameters") or {}).get("query", ""), ts=e["ts"])
        for e in events
        if e["type"] == "tool.invoked" and e.get("tool") in _EXTERNAL_SEARCH_TOOLS
    )

    return MethodsStatement(
        corpus_version=version.manifest_hash,
        corpus_item_count=total_included,
        generated_at=datetime.now(timezone.utc).isoformat(),
        acquisition_sources=acquisition_sources,
        transformation_chain=transformation_chain,
        selection_criteria=selection_criteria,
        exclusion_summary=exclusion_summary,
        query_set=query_set,
        model_invocations=model_invocations,
        external_searches=external_searches,
        corroborations=_corroborations(events, projection, withheld or set()),
        erasures=tuple({"date": e["ts"][:10], "affected_claims": e.get("affected_claims")} for e in events if e["type"] == "item.erased"),
        model_responses=_responses(events),
        source_criticism=_criticism(events, withheld or set()),
        edge_reviews=_edge_reviews(events, withheld or set()),
        lexicon={"version": LEXICON_VERSION, "source": LEXICON_SOURCE},
        limitations=bias_report.warnings,
        bias_report=bias_report,
    )
