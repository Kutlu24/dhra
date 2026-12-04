"""The epistemic engine -- DHRA_BUILD_SPEC.md section 7.

Section 10 is explicit: the model may not "assign epistemic status" or
"resolve a contradiction between sources". Every function here is
deterministic code over explicit, already-decided evidence sets
(locators a researcher, or a verified deterministic comparison, marked
as supporting/contradicting/negating a claim) -- never a freeform model
judgement. Phase 1 has no independence engine yet (that is Phase 2), so
nothing here can ever produce E2 -- I6 is satisfied by omission, not by
a stub that fakes an independence check.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from dhra.models import Locator


class Status(StrEnum):
    ATTESTED = "E1"  # explicitly stated in a source in the corpus
    CORROBORATED = "E2"  # attested in >= 2 sources that PASSED independence -- Phase 2 only
    INFERRED = "E3"  # follows from E1/E2 by a stated chain
    CONTESTED = "E4"  # sources in the corpus disagree
    SINGLE_WITNESS = "E5"  # one source, reliability unestablished
    UNSUPPORTED = "E6"  # not found; scope of search stated
    NEGATIVE = "E7"  # a source positively asserts non-occurrence
    OUT_OF_SCOPE = "E8"  # corpus cannot in principle address this


# Used only to detect an attempted *rise* without new evidence (rule 2).
# E4/E7/E8 are not "weak"/"strong" so much as *disqualifying* for a clean
# rise -- any transition into or out of them always requires a fresh
# assess_claim() call with an explicit evidence-set change, never an
# implicit reinterpretation of the same evidence.
_RANK = {
    Status.UNSUPPORTED: 0,
    Status.OUT_OF_SCOPE: 0,
    Status.NEGATIVE: 0,
    Status.SINGLE_WITNESS: 1,
    Status.CONTESTED: 1,
    Status.ATTESTED: 2,
    Status.INFERRED: 3,
    Status.CORROBORATED: 4,
}


def rank(status: Status) -> int:
    return _RANK[status]


def weakest(statuses: list[Status]) -> Status:
    """Aggregates inherit the weakest constituent status (rule 6)."""
    if not statuses:
        raise ValueError("weakest() requires at least one status")
    return min(statuses, key=rank)


# --- E6 -- never rendered, phrased, or summarised as denial (I7, rule 4) ---

E6_TEMPLATE = "Not found in corpus version {version}. Searched: {scope}. This is not evidence of non-occurrence."

_DENIAL_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bthere (?:was|were|is|are) no\b",
        r"\bdid not occur\b",
        r"\bdidn't occur\b",
        r"\bnever happened\b",
        r"\bnever occurred\b",
        r"\bdoes not exist\b",
        r"\bdid not happen\b",
        # German
        r"\bes gab (?:kein|keine|keinen|nie)\b",
        r"\bes gibt (?:kein|keine|keinen)\b",
        r"\b(?:hat|haben) (?:nie|niemals) (?:statt ?gefunden|existiert)\b",
        r"\b(?:fand|fanden) (?:nie|niemals|nicht) statt\b",
        r"\bexistiert(?:e|en|)? (?:nicht|nie|niemals)\b",
        r"\b(?:ist|sind) (?:nie|niemals|nicht) (?:geschehen|passiert|vorgekommen)\b",
        # French
        r"\bil n['\u2019]y a (?:pas|jamais|aucun)",
        r"\bil n['\u2019]y (?:eut|avait) (?:pas|jamais|aucun)",
        r"\bn['\u2019]a (?:pas|jamais) (?:eu lieu|exist\u00e9)",
        r"\bn['\u2019]existe (?:pas|aucun)",
        r"\bne s['\u2019]est (?:pas|jamais) (?:produit|pass\u00e9)",
        # Turkish (Latin script, including transliterated Ottoman research notes)
        r"\bhi\u00e7 ?(?:olmad\u0131|ya\u015fanmad\u0131|ger\u00e7ekle\u015fmedi)\b",
        r"\bger\u00e7ekle\u015fmemi\u015ftir\b",
        r"\bger\u00e7ekle\u015fmedi\b",
        r"\bvar olmam\u0131\u015ft\u0131r\b",
        r"\bmevcut de\u011fil(?:dir|di)?\b",
        r"\b(?:ya\u015fanmam\u0131\u015f|olmam\u0131\u015f|meydana gelmemi\u015f|vuku bulmam\u0131\u015f)(?:t\u0131r|tir)?\b",
        r"\b(?:ya\u015fanmad\u0131|meydana gelmedi|vuku bulmad\u0131)\b",
        r"\byoktur\b",
        # Italian
        r"\bnon (?:c['\u2019]\u00e8|c['\u2019]era|ci fu|ci furono|ci sono|vi fu|vi furono)\b",
        r"\bnon (?:\u00e8|era) mai (?:accadut|avvenut|success|esistit)\w*",
        r"\bnon (?:ebbe|ha avuto) (?:mai )?luogo\b",
        r"\bnon (?:esiste|esisteva|esistette|\u00e8 mai esistit\w*)\b",
        # Spanish
        r"\bno (?:hubo|hay|hab\u00eda|ha habido)\b",
        r"\b(?:nunca|jam\u00e1s) (?:ocurri\u00f3|sucedi\u00f3|existi\u00f3|tuvo lugar|hubo)(?!\w)",
        r"\bno (?:ocurri\u00f3|sucedi\u00f3|existi\u00f3|existe|tuvo lugar)(?!\w)",
        # Russian
        r"\bне было\b",
        r"\b(?:никогда )?не (?:происходил|произош[её]л|случал|случил|существовал|состоял)\w*",
        r"\bне существует\b",
        # Chinese, simplified and traditional (no word boundaries)
        r"(?:从未|從未|并未|並未|没有|沒有)(?:发生|發生|存在|出现过|出現過)",
        r"(?:根本)?不存在",
        r"(?:并无|並無)此",
    )
]

# --- certainty language over claims that cannot carry it (build spec 12) ------

_CERTAINTY_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\b(?:confirm(?:s|ed)?|prove[sdn]?|proof|establish(?:es|ed)?|demonstrat(?:es|ed)|undoubtedly|certainly|definitely|beyond doubt|it is a fact)\b",
        r"\b(?:best\u00e4tigt\w*|beweist|bewiesen\w*|belegt eindeutig|nachgewiesen\w*|zweifellos|eindeutig|steht fest|erwiesen\w*)\b",
        r"\b(?:confirm\u00e9e?s?|prouv(?:e|ent|\u00e9e?s?)|\u00e9tabli(?:t|e|es|s)?|d\u00e9montr(?:e|ent|\u00e9e?s?)|sans aucun doute|incontestablement|certainement)",
        r"(?:\bkan\u0131tl(?:an\w+|\u0131yor|ar)\b|\bdo\u011frulan\w+|\bkesin(?:dir|likle)\b|\bispatlan\w+|\b\u015f\u00fcphesiz\b)",
        # Italian
        r"\b(?:confermat[oaie]|conferma(?:no)?|dimostra(?:no|t[oaie])?|prova(?:no|t[oaie]) che|accertat[oaie]|senza (?:alcun )?dubbio|indubbiamente|certamente|sicuramente)\b",
        # Spanish
        r"\b(?:confirmad[oa]s?|confirma(?:n)?|demuestra(?:n)?|demostrad[oa]s?|comprobad[oa]s?|prueba(?:n)? que|sin (?:lugar a )?dudas?|indudablemente|ciertamente)(?!\w)",
        # Russian
        r"\b(?:подтвержда\w+|подтвержд[её]н\w*|подтвердил\w*|доказыва\w+|доказан\w*|установлено|несомненно|бесспорно|безусловно|достоверно)\b",
        # Chinese; "未经证实", "无法证明" and the like are not claims of certainty
        r"(?<![未不无無法能經经])(?:证实|證實|证明|證明|确认|確認|确定无疑|確定無疑)",
        r"(?:毫无疑问|毫無疑問|无可置疑|無可置疑|确凿|確鑿|肯定是)",
    )
]

UNCERTAIN_STATUSES = frozenset({Status.CONTESTED, Status.SINGLE_WITNESS, Status.UNSUPPORTED, Status.OUT_OF_SCOPE})


def lint_certainty(text: str, status: "Status") -> None:
    """Rejects wording that implies certainty about an E4, E5, E6 or E8 claim. Raises, does not warn."""
    if status not in UNCERTAIN_STATUSES:
        return
    for pattern in _CERTAINTY_PATTERNS:
        if found := pattern.search(text):
            raise ValueError(f"A claim with status {status.value} may not be worded as certain ({found.group(0)!r}): {text!r}")


def render_e6(*, corpus_version: str, scope: str) -> str:
    return E6_TEMPLATE.format(version=corpus_version, scope=scope)


def lint_e6_text(text: str) -> None:
    """Rejects E6 payloads phrased as denial (I7). Raises, does not warn."""
    for pattern in _DENIAL_PATTERNS:
        if pattern.search(text):
            raise ValueError(f"E6 text contains a denial construction ({pattern.pattern!r}): {text!r}")


# --- Claim assessment --------------------------------------------------------


@dataclass(frozen=True)
class ClaimAssessment:
    claim_id: str
    claim_text: str
    status: Status
    supporting: tuple[Locator, ...]
    contradicting: tuple[Locator, ...]
    negating: tuple[Locator, ...]
    note: str
    corpus_version: str
    premises: tuple[str, ...] = ()  # E3 and weaker inferences: "claim:<id>" or "item,rep,start,end"
    about_literature: bool = False  # a claim about what scholarship says, not about the past


def assess_claim(
    *,
    claim_id: str,
    claim_text: str,
    corpus_version: str,
    supporting: list[Locator] | None = None,
    contradicting: list[Locator] | None = None,
    negating: list[Locator] | None = None,
    out_of_scope: bool = False,
    search_scope: str = "",
    independence_confirmed: bool = False,
    independence_note: str = "",
    independence_undetermined: bool = False,
) -> ClaimAssessment:
    """Pure function: evidence sets in, status out. No search, no I/O.

    Assignment rules (section 7.2), in the order applied:
      1. out_of_scope -> E8, unconditionally (rule: corpus cannot in
         principle address this).
      2. Any contradicting locator -> E4 (sources disagree). Checked
         before negating/supporting because disagreement is itself the
         finding, regardless of what else was found.
      3. No contradicting, but a negating locator -> E7 (a source
         positively asserts non-occurrence) -- never phrased as absence.
      4. No supporting/contradicting/negating locators at all -> E6,
         rendered through the fixed template and linted against denial
         constructions (I7).
      5. Supporting locators from exactly one item -> E5 (single
         witness; count is unambiguous without running independence).
      6. Supporting locators from >1 item, `independence_confirmed=True`
         -> E2 (corroborated). The caller (dhra.independence, Phase 2)
         must have actually run the descent-clustering pipeline over
         these exact supporting locators and found every pair
         INDEPENDENT before passing this flag -- assess_claim itself
         does no checking, it only records the argument (section 7.3:
         "the independence argument is attached to the claim and
         displayed with it").
      7. Supporting locators from >1 item, independence not confirmed
         -> E1 (attested). Never E2 by default (I6).
    """
    supporting = list(supporting or [])
    contradicting = list(contradicting or [])
    negating = list(negating or [])

    if out_of_scope:
        return ClaimAssessment(
            claim_id=claim_id,
            claim_text=claim_text,
            status=Status.OUT_OF_SCOPE,
            supporting=(),
            contradicting=(),
            negating=(),
            note="This corpus cannot in principle address this claim.",
            corpus_version=corpus_version,
        )

    if contradicting:
        return ClaimAssessment(
            claim_id=claim_id,
            claim_text=claim_text,
            status=Status.CONTESTED,
            supporting=tuple(supporting),
            contradicting=tuple(contradicting),
            negating=tuple(negating),
            note=f"{len(contradicting)} source(s) in the corpus disagree with this claim.",
            corpus_version=corpus_version,
        )

    if negating:
        return ClaimAssessment(
            claim_id=claim_id,
            claim_text=claim_text,
            status=Status.NEGATIVE,
            supporting=tuple(supporting),
            contradicting=(),
            negating=tuple(negating),
            note="A source in the corpus positively asserts this did not occur.",
            corpus_version=corpus_version,
        )

    if not supporting:
        note = render_e6(corpus_version=corpus_version, scope=search_scope)
        lint_e6_text(note)
        return ClaimAssessment(
            claim_id=claim_id,
            claim_text=claim_text,
            status=Status.UNSUPPORTED,
            supporting=(),
            contradicting=(),
            negating=(),
            note=note,
            corpus_version=corpus_version,
        )

    distinct_items = {loc.item_id for loc in supporting}
    if len(distinct_items) == 1:
        status = Status.SINGLE_WITNESS
        note = "One source in the corpus attests this claim; reliability unestablished."
    elif independence_confirmed:
        status = Status.CORROBORATED
        note = (
            f"Corroborated by {len(distinct_items)} source(s), checked pairwise "
            f"and found independent (no shared descent). {independence_note}".strip()
        )
    elif independence_undetermined:
        # section 7.3: "UNDETERMINED -> E5 with a note, never an optimistic E2"
        status = Status.SINGLE_WITNESS
        note = (
            f"{len(distinct_items)} sources attest this claim, but their independence from one another "
            "is undetermined, so they are not counted as separate witnesses. Record the grounds for "
            "independence to have it assessed as corroborated."
        )
    else:
        status = Status.ATTESTED
        note = (
            f"Attested by {len(distinct_items)} source(s) in the corpus. "
            "Not assigned as corroborated (E2): independence between these "
            "sources has not been checked."
        )

    return ClaimAssessment(
        claim_id=claim_id,
        claim_text=claim_text,
        status=status,
        supporting=tuple(supporting),
        contradicting=(),
        negating=(),
        note=note,
        corpus_version=corpus_version,
    )


def check_monotonicity(previous: ClaimAssessment | None, new: ClaimAssessment, *, new_grounds: bool = False) -> None:
    """Status never rises without new evidence (rule 2). Raises if a rise
    is attempted without the supporting/contradicting/negating locator
    sets actually growing.

    A rise IS allowed only when the new evidence set is a strict superset
    of the old one (new locators were actually added) -- not merely
    because the same evidence was re-submitted or rephrased.

    `new_grounds`: a researcher's independence judgement recorded since the
    previous assessment is itself new evidence about the same passages.
    """
    if previous is None or new_grounds:
        return
    if rank(new.status) <= rank(previous.status):
        return  # falling or staying is always allowed (rule 3)

    old_evidence = set(previous.supporting) | set(previous.contradicting) | set(previous.negating)
    new_evidence = set(new.supporting) | set(new.contradicting) | set(new.negating)
    if not new_evidence > old_evidence:
        raise ValueError(
            f"Monotonicity violation: claim {new.claim_id!r} status would rise "
            f"{previous.status.value} -> {new.status.value} without new evidence "
            "(re-asking or rephrasing cannot upgrade status)."
        )
