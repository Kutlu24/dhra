"""High-level, ergonomic entry point over blobs + events -- ties together
DHRA_BUILD_SPEC.md sections 4 and 5 for callers (tests, and later the
tool layer). Every mutating method appends exactly one event; nothing
here mutates state outside the event log.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from dhra.corpus import CorpusVersion, corpus_version_at
from dhra.independence import DescentCluster, DescentSignal, IndependenceVerdict, PairVerdict, cluster_by_descent, dedupe_by_descent, rule
from dhra.models import ExclusionReason, Locator, Quality, ResolvedPassage
from dhra.transmission import transmission_chains
from dhra.status import ClaimAssessment, Status, assess_claim, check_monotonicity
from dhra.store.blobs import BlobStore
from dhra.store.events import EventLog
from dhra.store.projection import Projection, fold
from dhra.transcribe import (
    ManualTranscriber,
    PdfToTextTranscriber,
    TeiTranscriber,
    TesseractTranscriber,
    Transcriber,
)
from dhra.ulid import new_ulid


MAX_GROUNDS_CHARS = 4000


def _earliest_date(projection: Projection, item_id: str) -> str:
    dates = [projection.assertions[a].value for a in projection.assertions_by_item.get(item_id, [])
             if projection.assertions[a].predicate == "date"]
    return min((d for d in dates if d[:4].isdigit()), default="")


def _metadata_descent(projection: Projection, item_ids: list[str]) -> dict:
    """Signal 5: one item's provenance names the other, or both come from one record or file."""
    found = {}
    for n, a in enumerate(item_ids):
        for b in item_ids[n + 1:]:
            x, y = projection.items[a], projection.items[b]
            ref_x, ref_y = x.acquisition.original_reference or "", y.acquisition.original_reference or ""
            detail = ""
            if x.blob_sha256 == y.blob_sha256:
                detail = "both were acquired from the identical file"
            elif ref_x and ref_x == ref_y:
                detail = f"both derive from one record: {ref_x[:120]!r}"
            elif b in ref_x or a in ref_y or any(
                    other in projection.assertions[i].value
                    for own, other in ((a, b), (b, a)) for i in projection.assertions_by_item.get(own, [])):
                detail = "the provenance of one source names the other"
            if detail:
                found[frozenset((a, b))] = (DescentSignal(kind="metadata_descent", detail=detail, strength=1),)
    return found


class DHRARepo:

    visitors_only = False  # set for the read-only demo

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.blobs = BlobStore(self.root / "blobs")
        self.events = EventLog(self.root / "events.jsonl")

    # --- writes: each appends exactly one event -----------------------------

    def acquire_item(
        self,
        data: bytes,
        *,
        source_id: str,
        method: str,
        access_basis: str,
        media_type: str,
        licence_id: str | None = None,
        redistributable: bool | None = None,
        original_reference: str | None = None,
        request: dict | None = None,
        item_id: str | None = None,
        task: str | None = None,
    ) -> str:
        sha256 = self.blobs.put(data)
        item_id = item_id or new_ulid()
        self.events.append(
            "item.acquired",
            item_id=item_id,
            blob_sha256=sha256,
            media_type=media_type,
            byte_length=len(data),
            source_id=source_id,
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            method=method,
            request=request,
            access_basis=access_basis,
            licence_id=licence_id,
            redistributable=redistributable,
            original_reference=original_reference,
            task=task,
        )
        return item_id

    def create_representation(
        self,
        *,
        item_id: str,
        kind: str,
        producer: str,
        producer_version: str,
        text: str,
        parent_rep_id: str | None = None,
        parameters: dict | None = None,
        quality: Quality | None = None,
        rep_id: str | None = None,
        task: str | None = None,
    ) -> str:
        if not producer_version:
            raise ValueError("producer_version is mandatory (unversioned transformations are rejected at write time)")
        rep_id = rep_id or new_ulid()
        quality_dict = None
        if quality is not None:
            quality_dict = {
                "mean_char_confidence": quality.mean_char_confidence,
                "per_span_confidence": [list(span) for span in quality.per_span_confidence],
                "script": quality.script,
                "manually_corrected": quality.manually_corrected,
                "notes": quality.notes,
            }
        self.events.append(
            "representation.created",
            rep_id=rep_id,
            item_id=item_id,
            parent_rep_id=parent_rep_id,
            kind=kind,
            producer=producer,
            producer_version=producer_version,
            parameters=parameters or {},
            created_at=datetime.now(timezone.utc).isoformat(),
            text=text,
            quality=quality_dict,
            task=task,
        )
        return rep_id

    def add_assertion(
        self,
        *,
        subject_item_id: str,
        predicate: str,
        value: str,
        original_expression: str,
        asserted_by: str,
        confidence: str,
        evidence_locator: Locator | None = None,
        assertion_id: str | None = None,
        task: str | None = None,
    ) -> str:
        assertion_id = assertion_id or new_ulid()
        locator_dict = None
        if evidence_locator is not None:
            locator_dict = {
                "item_id": evidence_locator.item_id,
                "rep_id": evidence_locator.rep_id,
                "start": evidence_locator.start,
                "end": evidence_locator.end,
                "page": evidence_locator.page,
                "iiif_region": evidence_locator.iiif_region,
            }
        self.events.append(
            "assertion.added",
            assertion_id=assertion_id,
            subject_item_id=subject_item_id,
            predicate=predicate,
            value=value,
            original_expression=original_expression,
            asserted_by=asserted_by,
            asserted_at=datetime.now(timezone.utc).isoformat(),
            confidence=confidence,
            evidence_locator=locator_dict,
            task=task,
        )
        return assertion_id

    def set_assertion_preference(self, *, item_id: str, predicate: str, assertion_id: str, task: str | None = None) -> None:
        self.events.append(
            "assertion.preference_set",
            item_id=item_id,
            predicate=predicate,
            assertion_id=assertion_id,
            task=task,
        )

    def exclude_item(
        self,
        *,
        item_id: str,
        reason: ExclusionReason,
        actor: str,
        threshold: float | None = None,
        observed: float | None = None,
        task: str | None = None,
    ) -> None:
        self.events.append(
            "item.excluded",
            item_id=item_id,
            reason=ExclusionReason(reason).value,
            actor=actor,
            threshold=threshold,
            observed=observed,
            reversible=True,
            task=task,
        )

    def restore_item(self, *, item_id: str, actor: str, task: str | None = None) -> None:
        """Single-action reversal (I5). Emits a compensating event; the
        excluding event is never edited or removed (I4)."""
        self.events.append("item.restored", item_id=item_id, actor=actor, task=task)

    # --- ingestion: acquire + transcribe in one call (section 6, Phase 1) ---

    def _ingest(
        self,
        data: bytes,
        *,
        transcriber: Transcriber,
        media_type: str,
        source_id: str,
        method: str,
        access_basis: str,
        licence_id: str | None = None,
        redistributable: bool | None = None,
        original_reference: str | None = None,
        task: str | None = None,
    ) -> tuple[str, str]:
        result = transcriber.transcribe(data)  # first: a file nothing can read leaves nothing behind
        item_id = self.acquire_item(
            data,
            source_id=source_id,
            method=method,
            access_basis=access_basis,
            media_type=media_type,
            licence_id=licence_id,
            redistributable=redistributable,
            original_reference=original_reference,
            task=task,
        )
        rep_id = self.create_representation(
            item_id=item_id,
            kind="transcription",
            producer=result.producer,
            producer_version=result.producer_version,
            text=result.text,
            quality=result.quality,
            task=task,
        )
        return item_id, rep_id

    def ingest_text(
        self,
        text: str,
        *,
        source_id: str,
        access_basis: str = "public_domain",
        licence_id: str | None = None,
        redistributable: bool | None = None,
        original_reference: str | None = None,
        task: str | None = None,
    ) -> tuple[str, str]:
        return self._ingest(
            text.encode("utf-8"),
            transcriber=ManualTranscriber(),
            media_type="text/plain",
            source_id=source_id,
            method="manual_upload",
            access_basis=access_basis,
            licence_id=licence_id,
            redistributable=redistributable,
            original_reference=original_reference,
            task=task,
        )

    def ingest_pdf(
        self,
        data: bytes,
        *,
        source_id: str,
        access_basis: str = "public_domain",
        licence_id: str | None = None,
        redistributable: bool | None = None,
        original_reference: str | None = None,
        task: str | None = None,
    ) -> tuple[str, str]:
        return self._ingest(
            data,
            transcriber=PdfToTextTranscriber(),
            media_type="application/pdf",
            source_id=source_id,
            method="download",
            access_basis=access_basis,
            licence_id=licence_id,
            redistributable=redistributable,
            original_reference=original_reference,
            task=task,
        )

    def ingest_tei(
        self,
        data: bytes,
        *,
        source_id: str,
        access_basis: str = "public_domain",
        licence_id: str | None = None,
        redistributable: bool | None = None,
        original_reference: str | None = None,
        task: str | None = None,
    ) -> tuple[str, str]:
        return self._ingest(
            data,
            transcriber=TeiTranscriber(),
            media_type="application/tei+xml",
            source_id=source_id,
            method="download",
            access_basis=access_basis,
            licence_id=licence_id,
            redistributable=redistributable,
            original_reference=original_reference,
            task=task,
        )

    def ingest_image(
        self,
        data: bytes,
        *,
        source_id: str,
        media_type: str = "image/png",
        lang: str = "eng",
        access_basis: str = "public_domain",
        licence_id: str | None = None,
        redistributable: bool | None = None,
        original_reference: str | None = None,
        task: str | None = None,
        transcriber: Transcriber | None = None,
    ) -> tuple[str, str]:
        """OCR via the real system `tesseract` binary (or `transcriber`, e.g.
        a registry HTR model, when given -- its producer/version is what gets
        recorded as provenance). `lang` must be one
        of `tesseract --list-langs`; only `eng` is installed in this
        environment (see OPEN_QUESTIONS.md #6 -- manuscript-script OCR
        needs its own trained data, not assumed present)."""
        return self._ingest(
            data,
            transcriber=transcriber or TesseractTranscriber(lang=lang),
            media_type=media_type,
            source_id=source_id,
            method="manual_upload",
            access_basis=access_basis,
            licence_id=licence_id,
            redistributable=redistributable,
            original_reference=original_reference,
            task=task,
        )

    # --- epistemic status (section 7) ----------------------------------------

    def assess_claim(
        self,
        *,
        claim_id: str,
        claim_text: str,
        supporting: list[Locator] | None = None,
        contradicting: list[Locator] | None = None,
        negating: list[Locator] | None = None,
        out_of_scope: bool = False,
        search_scope: str = "",
        independence_confirmed: bool = False,
        independence_note: str = "",
        independence_undetermined: bool = False,
        new_grounds: bool = False,
        actor: str | None = None,
        basis: dict | None = None,
        before_write: Callable[[], None] | None = None,
        removal_reason: str = "",
        about_literature: bool = False,
        task: str | None = None,
    ) -> ClaimAssessment:
        """Status is assigned per claim, never per document (rule 1), by
        deterministic code over evidence the caller has already decided
        on -- the model may propose candidates but never assigns status
        itself (section 10). Rejects a status rise that isn't backed by
        strictly new evidence (rule 2); a fall is always allowed (rule 3).

        `independence_confirmed` must only be set by a caller that has
        actually run the descent-clustering pipeline over `supporting`
        (see `assess_claim_with_independence` below) -- passing it
        without doing that check is how I6 gets violated."""
        for locator in [*(supporting or []), *(contradicting or []), *(negating or [])]:
            self.resolve(locator)  # evidence must be a real passage of a stored representation, never an id made up or taken from a draft
        if not about_literature:
            self._refuse_bibliographic([*(supporting or []), *(contradicting or []), *(negating or [])])
        version = self.corpus_version()
        previous = self.get_claim_assessment(claim_id)
        new = assess_claim(
            claim_id=claim_id,
            claim_text=claim_text,
            corpus_version=version.manifest_hash,
            supporting=supporting,
            contradicting=contradicting,
            negating=negating,
            out_of_scope=out_of_scope,
            search_scope=search_scope,
            independence_confirmed=independence_confirmed,
            independence_note=independence_note,
            independence_undetermined=independence_undetermined,
        )
        if about_literature:
            new = replace(new, about_literature=True, note=f"A claim about the scholarly literature, not about the past. {new.note}".strip())
        if new_grounds and new.status == Status.CORROBORATED:
            new_grounds = self._grounds_are_recorded(claim_id, previous, new, basis)
        else:
            new_grounds = False
        check_monotonicity(previous, new, new_grounds=new_grounds)
        removal_reason = removal_reason.strip()
        removed = previous is not None and not (
            set(previous.contradicting) <= set(new.contradicting) and set(previous.negating) <= set(new.negating))
        if removed and not removal_reason:
            raise ValueError("This leaves out contradicting or negating passages recorded before. Give the reason for removing them.")
        if len(removal_reason) > MAX_GROUNDS_CHARS:
            raise ValueError(f"The reason is limited to {MAX_GROUNDS_CHARS} characters.")
        if before_write is not None:  # changes that only go with an assessment that is not refused
            before_write()
            new = replace(new, corpus_version=self.corpus_version().manifest_hash)

        self._append_assessment(new, actor=actor, basis=basis, removal_reason=removal_reason if removed else None, task=task)
        return new

    def _grounds_are_recorded(self, claim_id: str, previous: ClaimAssessment | None, new: ClaimAssessment, basis: dict | None) -> bool:
        """A flag is not a reason. A rise to E2 without new passages needs a standing independence judgement,
        recorded after the previous assessment, that covers at least two of the supporting sources; the claim
        must never have been contested and must keep all earlier evidence. Checked here, in the one layer every
        write goes through. Nothing is recorded by this check."""
        if previous is None:
            return False
        ids = set((basis or {}).get("judgements") or [])
        if not ids:
            return False
        events = list(self.events.read_all())
        previous_at = max((i for i, e in enumerate(events) if e["type"] == "claim.assessed" and e["claim_id"] == claim_id), default=-1)
        sources = {loc.item_id for loc in new.supporting}
        covering = [e for i, e in self._standing_judgements(events)
                    if e["judgement_id"] in ids and i > previous_at and len(sources & set(e["item_ids"])) >= 2]
        if not covering:
            return False
        keeps_evidence = (set(previous.supporting) <= set(new.supporting) and set(previous.contradicting) <= set(new.contradicting)
                          and set(previous.negating) <= set(new.negating))
        never_contested = not any(h.contradicting or h.negating for h in self.claim_history(claim_id))
        return keeps_evidence and never_contested

    def _append_assessment(self, new: ClaimAssessment, *, actor, basis=None, removal_reason=None, task=None) -> None:
        def _loc_dicts(locs: tuple[Locator, ...]) -> list[dict]:
            return [
                {
                    "item_id": loc.item_id,
                    "rep_id": loc.rep_id,
                    "start": loc.start,
                    "end": loc.end,
                    "page": loc.page,
                    "iiif_region": loc.iiif_region,
                }
                for loc in locs
            ]

        extra = {}
        if new.premises:
            extra["premises"] = list(new.premises)
        if new.about_literature:
            extra["about_literature"] = True
        self.events.append(
            "claim.assessed",
            claim_id=new.claim_id,
            claim_text=new.claim_text,
            status=new.status.value,
            supporting=_loc_dicts(new.supporting),
            contradicting=_loc_dicts(new.contradicting),
            negating=_loc_dicts(new.negating),
            note=new.note,
            corpus_version=new.corpus_version,
            actor=actor,
            basis=basis,
            removal_reason=removal_reason,
            task=task,
            **extra,
        )

    def _refuse_bibliographic(self, locators: list[Locator]) -> None:
        """A catalogue record or an abstract is no witness of the past (addendum A2-25)."""
        if not locators:
            return
        projection = self.projection()
        for loc in locators:
            rep = projection.representations.get(loc.rep_id)
            item = projection.items.get(loc.item_id)
            if (rep is not None and rep.kind == "bibliographic_record") or (
                    item is not None and item.acquisition.source_id == "zotero" and rep is not None and rep.kind == "transcription"):
                raise ValueError("This passage is from a bibliographic record or abstract. It can only support a claim about the scholarly literature.")

    # --- inferences (section 7.2 rule 5, addendum A2-7) ----------------------

    MAX_CHAIN = 3

    def _chain_depth(self, claim_id: str, claims: dict, seen: frozenset = frozenset()) -> int:
        if claim_id in seen:
            raise ValueError("The premises form a circle.")
        claim = claims.get(claim_id)
        if claim is None or not claim.premises:
            return 0
        below = [self._chain_depth(p[6:], claims, seen | {claim_id}) for p in claim.premises if p.startswith("claim:")]
        return 1 + max(below, default=0)

    def assess_inference(self, *, claim_id: str, claim_text: str, premise_claims: list[str] | None = None,
                         premise_locators: list[Locator] | None = None, actor: str, task: str | None = None) -> ClaimAssessment:
        """E3 with an explicit premise list; never stronger than its weakest premise."""
        premise_claims = list(dict.fromkeys(premise_claims or []))
        locators = list(premise_locators or [])
        if not claim_text.strip() or not (premise_claims or locators):
            raise ValueError("An inference needs its wording and at least one premise.")
        self._refuse_bibliographic(locators)
        for loc in locators:
            self.resolve(loc)
        claims = dict(self.projection().claims)
        status = Status.INFERRED
        for premise in premise_claims:
            found = claims.get(premise)
            if premise == claim_id or found is None:
                raise ValueError(f"Premise {premise!r} is not another assessed claim.")
            if found.status in (Status.UNSUPPORTED, Status.NEGATIVE, Status.OUT_OF_SCOPE):
                raise ValueError(f"Premise {premise!r} has status {found.status.value}; nothing can be inferred from it here.")
            if found.status in (Status.CONTESTED, Status.SINGLE_WITNESS):
                status = Status.CONTESTED if Status.CONTESTED in (status, found.status) else Status.SINGLE_WITNESS
        premises = tuple([f"claim:{c}" for c in premise_claims] + [f"{l.item_id},{l.rep_id},{l.start},{l.end}" for l in locators])
        new = ClaimAssessment(claim_id=claim_id, claim_text=claim_text, status=status, supporting=tuple(locators), contradicting=(),
                              negating=(), corpus_version=self.corpus_version().manifest_hash, premises=premises,
                              note=f"Inferred from {len(premises)} stated premise(s); no stronger than the weakest of them.")
        claims[claim_id] = new
        if self._chain_depth(claim_id, claims) > self.MAX_CHAIN:
            raise ValueError(f"This chain would be longer than {self.MAX_CHAIN} steps. Break it into separately assessed claims.")
        previous = self.get_claim_assessment(claim_id)
        if previous is not None and not previous.premises:
            raise ValueError("That claim id already holds a claim assessed from sources; give the inference its own id.")
        self._append_assessment(new, actor=actor, task=task)
        return new

    def get_claim_assessment(self, claim_id: str) -> ClaimAssessment | None:
        return self.projection().claims.get(claim_id)

    def claim_history(self, claim_id: str) -> list[ClaimAssessment]:
        return list(self.projection().claim_history.get(claim_id, []))

    # --- independence / descent clustering (section 7.3, Phase 2) -----------

    def assess_claim_with_independence(
        self,
        *,
        claim_id: str,
        claim_text: str,
        supporting: list[Locator],
        contradicting: list[Locator] | None = None,
        negating: list[Locator] | None = None,
        preferred: set[str] | None = None,
        actor: str = "independence_engine",
        before_write: Callable[[], None] | None = None,
        removal_reason: str = "",
        task: str | None = None,
    ) -> tuple[ClaimAssessment, list[DescentCluster], list[PairVerdict]]:
        """Runs descent clustering over `supporting` before assessing the claim:
        a reprint family counts once (section 18). Nothing is excluded here --
        the clusters are recorded as a proposal and the researcher picks the
        representative (`confirm_descent_cluster`). E2 needs every remaining
        pair covered by a standing independence judgement (`assert_independence`);
        little textual similarity alone leaves a pair undetermined (section 7.3).
        A judgement lets a status rise only over the same passages (or more) of
        a claim that was never contested: it can not make evidence disappear.
        `preferred`: item ids to use as representative of their cluster."""
        projection = self.projection()
        texts: dict[str, str] = {}
        for loc in supporting:
            texts[loc.item_id] = projection.representations[loc.rep_id].text
        others = [projection.representations[r].text for item, reps in projection.reps_by_item.items() if item not in texts for r in reps]
        independence_rule = rule()
        clusters, verdicts = cluster_by_descent(sorted(texts.items()), reference_texts=others,
                                                known=_metadata_descent(projection, sorted(texts)), independence_rule=independence_rule)
        wanted = preferred or set()
        dates = {item: _earliest_date(projection, item) for item in texts}
        clusters = [
            replace(c, representative=min(c.members, key=lambda m: (
                m not in wanted, m in projection.active_exclusions, dates[m] or "\uffff", -len(texts[m]), m)))
            for c in clusters
        ]
        rationales = {
            c.representative: ("chosen by the researcher" if c.representative in wanted else
                               f"proposed as the earliest dated member ({dates[c.representative]})" if dates[c.representative] else
                               "proposed as the longest transcription; no member is dated")
            for c in clusters
        }
        # locators of the representative first, so dedupe keeps one of its passages
        representatives = {c.representative for c in clusters}
        deduped = dedupe_by_descent(sorted(supporting, key=lambda l: l.item_id not in representatives), clusters)
        distinct_items = sorted({loc.item_id for loc in deduped})

        witness = {item_id: {item_id} for item_id in distinct_items}
        for cluster in clusters:
            witness[cluster.representative] = set(cluster.members)

        events = list(self.events.read_all())
        previous_at = max((i for i, e in enumerate(events)
                           if e["type"] == "claim.assessed" and e["claim_id"] == claim_id), default=-1)
        standing = self._standing_judgements(events)
        used: dict[str, tuple[int, dict]] = {}
        unresolved = False
        for n, a in enumerate(distinct_items):
            for b in distinct_items[n + 1:]:
                match = next(((i, e) for i, e in reversed(standing)
                              if witness[a] & set(e["item_ids"]) and witness[b] & set(e["item_ids"])), None)
                if match is None:
                    unresolved = True
                else:
                    used[match[1]["judgement_id"]] = match
                    verdicts = [
                        replace(v, verdict=IndependenceVerdict.INDEPENDENT)
                        if {v.a, v.b} == {a, b} and v.verdict == IndependenceVerdict.UNDETERMINED else v
                        for v in verdicts
                    ]
        several = len(distinct_items) > 1
        by_legacy = independence_rule == "legacy" and several and all(
            v.verdict == IndependenceVerdict.INDEPENDENT for v in verdicts if {v.a, v.b} <= set(distinct_items))
        if by_legacy:
            unresolved = False
        # the note points to the judgements; their wording stays in one place, which erasure and export can reach
        note = " ".join(f"Independence judged by {e['actor']} (judgement {j[:8]})." for j, (_, e) in sorted(used.items()))
        if by_legacy:
            note = "LEGACY BASELINE RULE (evaluation only): independence assumed from little shared wording."

        previous = self.get_claim_assessment(claim_id)
        same_evidence_or_more = previous is None or (
            set(previous.supporting) <= set(supporting)
            and set(previous.contradicting) <= set(contradicting or [])
            and set(previous.negating) <= set(negating or [])
        )
        never_contested = not any(h.contradicting or h.negating for h in self.claim_history(claim_id))
        rests_on = set(texts).union(*(e["item_ids"] for _, e in used.values()))
        assessment = self.assess_claim(
            claim_id=claim_id,
            claim_text=claim_text,
            supporting=deduped,
            contradicting=contradicting,
            negating=negating,
            independence_confirmed=several and not unresolved,
            independence_note=note,
            independence_undetermined=several and unresolved,
            new_grounds=same_evidence_or_more and never_contested and any(i > previous_at for i, _ in used.values()),
            actor=actor,
            basis={"items": sorted(rests_on), "judgements": sorted(used), "rule": independence_rule,
                   "chains": transmission_chains(projection, sorted(texts)),
                   "pairs": [{"a": v.a, "b": v.b, "verdict": v.verdict.value, "similarity": round(v.similarity, 3),
                              "signals": [s.kind for s in v.signals]} for v in verdicts]},
            before_write=before_write,
            removal_reason=removal_reason,
            task=task,
        )
        if clusters:  # after the assessment, so that a refused run leaves nothing behind
            self.events.append(
                "descent.proposed", claim_id=claim_id, task=task, actor=actor,
                clusters=[{"members": list(c.members), "representative": c.representative, "rationale": rationales[c.representative],
                           "signals": [s.detail for s in c.signals]} for c in clusters],
                supporting=[{"item_id": l.item_id, "rep_id": l.rep_id, "start": l.start, "end": l.end,
                             "page": l.page, "iiif_region": l.iiif_region} for l in supporting],
            )
        return assessment, clusters, verdicts

    @staticmethod
    def _standing_judgements(events: list[dict]) -> list[tuple[int, dict]]:
        withdrawn = {e["judgement_id"] for e in events if e["type"] == "independence.withdrawn"}
        return [(i, e) for i, e in enumerate(events)
                if e["type"] == "independence.asserted" and e["judgement_id"] not in withdrawn]

    def assert_independence(self, *, item_ids: list[str], grounds: str, actor: str, task: str | None = None) -> str:
        """The researcher's judgement that these sources do not descend from one
        another, with the reason. It never overrides a detected shared descent."""
        ids = sorted(set(item_ids))
        known = self.projection().items
        if len(ids) < 2 or any(i not in known for i in ids):
            raise ValueError("An independence judgement needs at least two existing sources.")
        if not grounds.strip():
            raise ValueError("An independence judgement needs its grounds.")
        if len(grounds) > MAX_GROUNDS_CHARS:
            raise ValueError(f"The grounds are limited to {MAX_GROUNDS_CHARS} characters.")
        judgement_id = uuid.uuid4().hex
        self.events.append("independence.asserted", judgement_id=judgement_id, item_ids=ids, grounds=grounds.strip(),
                           actor=actor, task=task)
        return judgement_id

    def check_judgement_can_count(self, claim_id: str) -> None:
        """Refuses, before anything is recorded, a judgement meant for a claim
        that it could not raise: one whose contradiction was removed."""
        history = self.claim_history(claim_id)
        if history and not (history[-1].contradicting or history[-1].negating) and any(h.contradicting or h.negating for h in history):
            raise ValueError("This claim was contested before, so an independence judgement cannot raise it. Nothing was recorded.")

    def withdraw_independence(self, *, judgement_id: str, reason: str, actor: str, task: str | None = None) -> list[str]:
        """Takes a judgement back (nothing is deleted) and reassesses every
        claim that currently rests on it. Returns those claims' ids."""
        events = list(self.events.read_all())
        found = [e["judgement_id"] for _, e in self._standing_judgements(events) if e["judgement_id"].startswith(judgement_id)]
        if len(judgement_id) < 8 or len(found) != 1:
            raise ValueError("No standing independence judgement has that id.")
        if not reason.strip() or len(reason) > MAX_GROUNDS_CHARS:
            raise ValueError(f"A withdrawal needs a reason of at most {MAX_GROUNDS_CHARS} characters.")
        affected = sorted(c for c, e in self._latest_assessments(events).items()
                          if found[0] in (e.get("basis") or {}).get("judgements", []))
        inputs = {c: self.independence_inputs(c) for c in affected}
        self.events.append("independence.withdrawn", judgement_id=found[0], withdrawal_reason=reason.strip(), actor=actor, task=task)
        for claim_id in affected:
            current = self.get_claim_assessment(claim_id)
            self.assess_claim_with_independence(
                claim_id=claim_id, claim_text=current.claim_text, supporting=inputs[claim_id],
                contradicting=list(current.contradicting), negating=list(current.negating), actor=actor, task=task)
        return affected

    @staticmethod
    def _latest_assessments(events: list[dict]) -> dict[str, dict]:
        return {e["claim_id"]: e for e in events if e["type"] == "claim.assessed"}

    def claim_judgements(self, claim_id: str) -> list[dict]:
        """The independence judgements the current assessment rests on."""
        events = list(self.events.read_all())
        latest = self._latest_assessments(events).get(claim_id) or {}
        ids = set((latest.get("basis") or {}).get("judgements", []))
        return [e for _, e in self._standing_judgements(events) if e["judgement_id"] in ids]

    def claims_needing_reassessment(self) -> set[str]:
        """E2 claims without a standing judgement behind them, such as those
        assessed when little textual similarity still counted as independence."""
        events = list(self.events.read_all())
        standing = {e["judgement_id"] for _, e in self._standing_judgements(events)}
        stale = set()
        for claim_id, e in self._latest_assessments(events).items():
            used = (e.get("basis") or {}).get("judgements", [])
            if e["status"] == Status.CORROBORATED.value and (not used or not set(used) <= standing):
                stale.add(claim_id)
        return stale

    def descent_proposal(self, claim_id: str) -> dict | None:
        """The clusters found by the independence run behind the claim's
        current assessment; any later assessment makes them obsolete."""
        found = None
        for event in self.events.read_all():
            if event.get("claim_id") != claim_id:
                continue
            if event["type"] == "claim.assessed":
                found = None
            elif event["type"] == "descent.proposed":
                found = event
        return found

    def independence_inputs(self, claim_id: str) -> list[Locator]:
        """The supporting passages to run independence over again: those of the
        run behind the current assessment, else the current ones. Passages a
        later assessment dropped stay dropped."""
        current = self.get_claim_assessment(claim_id)
        if current is None:
            raise ValueError("no such claim")
        proposal = self.descent_proposal(claim_id)
        if proposal:
            return [Locator(**loc) for loc in proposal["supporting"]]
        return list(current.supporting)

    def confirm_descent_cluster(self, *, claim_id: str, representative: str, actor: str, task: str | None = None) -> ClaimAssessment:
        """The researcher chooses which member of a proposed cluster stands for
        it; the others are excluded, each restorable in one action (I5)."""
        proposal = self.descent_proposal(claim_id)
        cluster = next((c for c in (proposal or {}).get("clusters", []) if representative in c["members"]), None)
        current = self.get_claim_assessment(claim_id)
        if cluster is None or current is None:
            raise ValueError("No current proposal of this claim contains that source; run independence again.")
        excluded = self.projection().active_exclusions.get(representative)
        if excluded is not None and excluded.reason != ExclusionReason.DESCENT_CLUSTER_MEMBER:
            raise ValueError("That source is excluded; restore it before choosing it.")

        def exclude_others() -> None:
            if excluded is not None:  # changing the representative is one action
                self.restore_item(item_id=representative, actor=actor, task=task)
            for member in cluster["members"]:
                if member != representative and member not in self.projection().active_exclusions:
                    self.exclude_item(item_id=member, reason=ExclusionReason.DESCENT_CLUSTER_MEMBER, actor=actor, task=task)

        assessment, _, _ = self.assess_claim_with_independence(
            claim_id=claim_id, claim_text=current.claim_text,
            supporting=[Locator(**loc) for loc in proposal["supporting"]],  # as supplied
            contradicting=list(current.contradicting), negating=list(current.negating),
            preferred={representative}, actor=actor, before_write=exclude_others, task=task,
        )
        return assessment

    # --- access failures (section 11.4 methods export; bias reporting) ------

    def record_access_failure(self, *, source_id: str, reason: str, request: dict | None = None, task: str | None = None) -> None:
        """Section 9.2/11.4: "where terms prohibit automated access, the
        correct behaviour is to say so ... never to route around it."
        This records that a source was tried and refused/failed -- no
        item exists (nothing was acquired), so there is no blob to
        store; the failure itself is the event."""
        self.events.append("access.failed", source_id=source_id, reason=reason, request=request, task=task)

    # --- tool-layer approvals (section 9.1) ----------------------------------

    def grant_approval(self, *, tool: str, summary: str, details: dict | None = None, actor: str, task: str | None = None) -> None:
        """Scoped to this exact (tool, summary) action, never to the
        session (section 9.1); consumed on first matching use."""
        self.events.append("approval.granted", tool=tool, summary=summary, details=details or {}, actor=actor, task=task)

    def deny_approval(self, *, tool: str, summary: str, reason: str, actor: str, task: str | None = None) -> None:
        self.events.append("approval.denied", tool=tool, summary=summary, reason=reason, actor=actor, task=task)

    def log_tool_invocation(self, *, tool: str, purpose: str, parameters: dict | None = None, task: str | None = None) -> None:
        """READ-class tools take no approval checkpoint but are still
        "fully logged" (section 9.1) -- this is that log. Also what
        section 11.4's methods export means by "the full query set"."""
        if self.visitors_only:  # the public demo: one visitor's query must not show up in the next one's trace
            return
        self.events.append("tool.invoked", tool=tool, purpose=purpose, parameters=parameters or {}, task=task)

    def log_model_invocation(self, *, model: str, purpose: str, prompt_sha256: str | None = None, parameters: dict | None = None, task: str | None = None) -> None:
        """Section 5.1: "Every model.invoked event records model identity,
        version, purpose, prompt hash and parameters -- this is what makes
        the disclosure in the methods statement honest." Called by every
        real LLM call site via `dhra.llm.log_and_complete` (chat, research
        assistant, disconfirmation, teaching, peer review) -- not a stub."""
        self.events.append("model.invoked", model=model, purpose=purpose, prompt_sha256=prompt_sha256, parameters=parameters or {}, task=task)

    # --- reads ---------------------------------------------------------------

    def projection(self, seq: int | None = None) -> Projection:
        events = self.events.read_up_to(seq) if seq is not None else self.events.read_all()
        return fold(events)

    def corpus_version(self, seq: int | None = None) -> CorpusVersion:
        return corpus_version_at(self.events, seq)

    def resolve(self, locator: Locator) -> ResolvedPassage:
        """A Locator that does not resolve is a bug, not a degraded result (section 4.6)."""
        projection = self.projection()
        rep = projection.representations.get(locator.rep_id)
        if rep is None or rep.item_id != locator.item_id:
            raise ValueError(f"Locator does not resolve: rep {locator.rep_id} not found on item {locator.item_id}")
        if not (0 <= locator.start <= locator.end <= len(rep.text)):
            raise ValueError(f"Locator does not resolve: [{locator.start}:{locator.end}] out of range for rep {rep.rep_id}")
        return ResolvedPassage(
            item_id=locator.item_id,
            rep_id=locator.rep_id,
            text=rep.text[locator.start : locator.end],
            page=locator.page,
            iiif_region=locator.iiif_region,
        )
