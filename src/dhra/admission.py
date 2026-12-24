"""One decision about model-written text: may it count as sourced, and may it leave as evidence. Pure and deterministic:
no model, no network, no score. The same recorded inputs give the same answer every time (`RULE_VERSION` names the rule).

What this decides is narrow. Model sentences are never evidence: they are drafts. A draft with a valid place is a draft
with a place a person can open. Only a researcher's decision about that sentence and that place (`citation_support`) makes
it supported, and it stays so only while the place is as it was. Whether a passage supports a sentence, and what it means
historically, is not decided here; the code says so instead of guessing (`undecided`). Satire, a repeated report, a
secondary summary or a transcription are roles a person records; without a role nothing is concluded from the words.
"""

from __future__ import annotations

import re

from dhra.citation_support import approval_state, human_decisions
from dhra.citations import _CITATION, _statements, check_answer, locator_problem, short_claims
from dhra import relations, source_roles
from dhra.models import Locator, Passage
from dhra.repo import DHRARepo

RULE_VERSION = "admission-4"  # 2: roles of sources told apart; 3: relation flags; 4: claims without a quotation, a model that declined

# states of a sentence
HUMAN_APPROVED = "human_approved"      # a person confirmed this sentence against this place, and the place is as it was
HUMAN_REJECTED = "human_rejected"      # a person said it does not support
REVIEW_STALE = "review_stale"          # a decision exists but no longer carries; look again
DRAFT_CITED = "draft_cited"            # model text with a valid place; support not confirmed
DRAFT_INVALID = "draft_invalid_citation"  # model text whose place is not valid (reason code in `reasons`)
DRAFT_ROLE_LIMITED = "draft_role_limited"  # model text whose every valid place is in a source a person recorded as satire,
#                                            a repeated report, a secondary summary or a transcription: not first-hand support
DRAFT_UNCITED = "draft_uncited"        # model text that cites nothing
DRAFT_SHORT = "draft_short"            # too short to be a statement; shown as a draft, undecided

# states of a chat turn, apart from an answer
NOT_RUN = "not_run"            # no model was asked: only passages
NO_RESULTS = "no_results"      # the search ran and found nothing: that says something about the search, not the sources
SEARCH_ERROR = "search_error"  # the search itself failed
MODEL_ERROR = "model_error"    # the model was asked and failed
DRAFT = "draft"                # a model answer: always a draft


def sentence_state(*, valid: bool, problem: str = "", approval: tuple[str, str] = ("", ""), short: bool = False, cited: bool = True,
                   roles: tuple[str, ...] = ()) -> dict:
    """The state of one sentence from facts already established. `approval` is `citation_support.approval_state`."""
    kind, why = approval
    if kind == "approved":
        return {"state": HUMAN_APPROVED, "evidence_eligible": True, "reasons": []}
    if kind == "stale":
        return {"state": REVIEW_STALE, "evidence_eligible": False, "reasons": [why]}
    if kind == "rejected":
        return {"state": HUMAN_REJECTED, "evidence_eligible": False, "reasons": ["person_decided_no_support"]}
    if cited and not valid:
        return {"state": DRAFT_INVALID, "evidence_eligible": False, "reasons": [problem or "invalid_place"]}
    if valid and roles:  # `roles`: given only when every valid place is in a source with a recorded role
        return {"state": DRAFT_ROLE_LIMITED, "evidence_eligible": False,
                "reasons": ["support_unconfirmed", *(f"rests_only_on_{r}" for r in roles)]}
    if valid:
        return {"state": DRAFT_CITED, "evidence_eligible": False, "reasons": ["support_unconfirmed"]}
    if short:
        return {"state": DRAFT_SHORT, "evidence_eligible": False, "reasons": ["short_undecided"]}
    return {"state": DRAFT_UNCITED, "evidence_eligible": False, "reasons": ["no_place"]}


def answer_decision(check: dict) -> dict:
    """The decision about a whole model answer from its `check_answer` result: always a draft, never evidence, with the
    reason codes that a person (or a log) can read. Reason codes only; no text of the answer or of any source."""
    reasons = []
    if check.get("no_valid_citation"):
        reasons.append("no_valid_place")
    if check.get("unknown"):
        reasons += sorted({f"place_{r}" for r in (check.get("unknown_reasons") or {}).values()}) or ["place_invalid"]
    if check.get("uncited"):
        reasons.append("uncited_statements")
    if check.get("short_claims") and check.get("no_valid_citation"):
        reasons.append("short_claims_without_place")
    if check.get("unverified_quotes"):
        reasons.append("quote_not_in_cited_passage")
    if check.get("without_quote"):
        reasons.append("claim_without_quote")
    reasons += sorted({f"rests_only_on_{r}" for rl in check.get("role_limited") or [] for r in rl["roles"]})
    reasons += sorted({f"relation_{f}" for rf in check.get("relation_flagged") or [] for f in rf["flags"]})
    return {"rule_version": RULE_VERSION, "state": DRAFT, "evidence_eligible": False, "reasons": reasons,
            "declined": bool(check.get("declined")), "needs_review": bool(reasons)}


def turn_state(*, found: int, asked: bool, absence_note: str | None, llm_error: str | None, search_error: str | None = None) -> str:
    """Why a chat turn has no answer, or that it has a draft. Zero results, a failed search, a model that failed and
    a model that was never asked are four different things."""
    if search_error:
        return SEARCH_ERROR
    if not found:
        return NO_RESULTS
    if llm_error:
        return MODEL_ERROR
    return DRAFT if asked else NOT_RUN


def sentence_decisions(repo: DHRARepo, answer: str, shown: list[Locator], passages: list[Passage] | None = None,
                       question: str = "") -> list[dict]:
    """[{"sentence", "locators", "state", "evidence_eligible", "reasons"}] for each sentence of a model answer, in order.
    A sentence takes its own places only (a valid place in another sentence gives it nothing), and an earlier decision of
    a researcher only if it is about this very sentence and this very place."""
    known = {(l.item_id, l.rep_id, l.start, l.end) for l in shown}
    decisions = human_decisions(repo)
    shorts = set(short_claims(answer))
    recorded = source_roles.roles(repo)
    out = []
    for item in _statements(answer.replace("**", "").replace("__", "")):
        text = (item["statement"] or item["raw"]).strip()
        if not re.search(r"\w", _clean(text)):  # only a place left over from the sentence before
            continue
        places, problems, approval = [], [], ("", "")
        for item_id, rep_id, start, end in item["locators"]:
            key = (item_id, rep_id, int(start), int(end))
            problem = locator_problem(repo, key, known)
            got = approval_state(repo, _clean(text), Locator(*key), decisions) if key[2] < key[3] else ("", "")
            if got[0] == "approved" or (got[0] and not approval[0]):  # a person's earlier decision is shown even if the place is gone
                approval = got
            if problem:
                problems.append(problem)
                continue
            places.append(f"{item_id}/{rep_id}:{start}-{end}")
        used = [p.split("/", 1)[0] for p in places]
        flags = _relation_flags(repo, item["locators"], places)
        limited = tuple(sorted({recorded[i].role for i in used})) if used and all(i in recorded for i in used) else ()
        decided = sentence_state(valid=bool(places), roles=limited, problem=problems[0] if problems else "", approval=approval,
                                 short=any(text.rstrip() == s or _clean(text) == s for s in shorts), cited=bool(item["locators"]))
        out.append({"sentence": text, "locators": places, "roles": sorted({recorded[i].role for i in used if i in recorded}),
                    "relation_flags": flags, **decided})
    return out


def _relation_flags(repo: DHRARepo, cited: list, valid_places: list[str]) -> list[str]:
    """What the recorded relations say about the places one sentence cites: `mixed_events` when its places are, by what researchers
    recorded, about different events (the sentence joins things that are not about the same event), `relation_unverified` when a
    place has only a model's proposal. Nothing is read from the words; with no records there are no flags."""
    events, unverified = set(), False
    for item_id, rep_id, start, end in cited:
        loc = Locator(item_id, rep_id, int(start), int(end))
        if f"{item_id}/{rep_id}:{start}-{end}" not in valid_places:
            continue
        found, waiting = relations.at_place(repo, loc)
        events |= {r.occurrence_id for r in found if r.occurrence_id}
        unverified = unverified or (not found and waiting > 0)
    return [*(["mixed_events"] if len(events) > 1 else []), *(["relation_unverified"] if unverified else [])]


def relation_flagged(repo: DHRARepo, answer: str, shown: list[Locator]) -> list[dict]:
    """[{"sentence", "flags"}]: the sentences of a model answer whose places the recorded relations call into question."""
    return [{"sentence": d["sentence"], "flags": d["relation_flags"]} for d in sentence_decisions(repo, answer, shown) if d["relation_flags"]]


def role_limited(repo: DHRARepo, answer: str, shown: list[Locator]) -> list[dict]:
    """[{"sentence", "roles"}]: the sentences of a model answer that rest only on sources with a recorded role."""
    return [{"sentence": d["sentence"], "roles": d["roles"]} for d in sentence_decisions(repo, answer, shown)
            if d["state"] == DRAFT_ROLE_LIMITED]


def _clean(sentence: str) -> str:
    return " ".join(re.sub(r"\[\s*\]", "", _CITATION.sub("", sentence)).split())
