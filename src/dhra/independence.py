"""Independence testing and descent clustering -- DHRA_BUILD_SPEC.md
section 7.3, the hardest and most important component of the epistemic
engine. Eleven provincial newspapers printing the same wire dispatch are
one witness, not eleven -- corroboration (E2) is the level most easily
awarded in error, and this module is what stands between "similar" and
"actually independent".

Pipeline (section 7.3): shingle similarity (recall-oriented candidate
generation) -> pairwise alignment -> descent signal extraction -> cluster
formation -> verdict.

Deviation from spec section 16 ("datasketch MinHash for candidate
generation"): this implements exact Jaccard similarity over word
3-shingles instead of MinHash. At the corpus sizes a single researcher
works with interactively, MinHash's approximation is solving a problem
(sketch a huge set cheaply) this project doesn't have yet; exact Jaccard
is simpler, exactly reproducible, and adding `datasketch` as a
dependency for no accuracy gain at this scale would be premature. Revisit
if/when candidate-generation cost actually matters (see OPEN_QUESTIONS.md).
"""

from __future__ import annotations

import difflib
import os
import re
from dataclasses import dataclass
from enum import StrEnum

from dhra.lexicon import COMMON_WORDS

TOKEN_RE = re.compile(r"[^\W\d_]+", re.UNICODE)


class IndependenceVerdict(StrEnum):
    INDEPENDENT = "independent"
    SHARED_DESCENT = "shared_descent"
    UNDETERMINED = "undetermined"


@dataclass(frozen=True)
class DescentSignal:
    kind: str  # "shared_error" | "shared_phrasing" | "shared_cut" | "shared_antecedent" | "metadata_descent"
    detail: str
    strength: int  # higher = stronger evidence, section 7.3's descending order


@dataclass(frozen=True)
class PairVerdict:
    a: str
    b: str
    verdict: IndependenceVerdict
    similarity: float
    signals: tuple[DescentSignal, ...]


@dataclass(frozen=True)
class DescentCluster:
    members: tuple[str, ...]  # ids (e.g. item_id), all sharing descent
    representative: str
    signals: tuple[DescentSignal, ...]


def _shingles(text: str, n: int = 3) -> set[str]:
    tokens = [t.lower() for t in TOKEN_RE.findall(text)]
    if len(tokens) < n:
        return {" ".join(tokens)} if tokens else set()
    return {" ".join(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def jaccard(text_a: str, text_b: str) -> float:
    sa, sb = _shingles(text_a), _shingles(text_b)
    if not sa and not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def rule() -> str:
    """"strict" (default), or "legacy": little shared wording counts as independence.
    The legacy rule exists only as a baseline for evaluation (addendum A2-1, A2-17)."""
    return "legacy" if os.environ.get("DHRA_INDEPENDENCE_RULE", "").strip().lower() == "legacy" else "strict"


def _find_shared_error(text_a: str, text_b: str, outside_texts: list[str], reference_texts: list[str] | None = None) -> DescentSignal | None:
    """Signal 1 (strongest, section 7.3): tokens that are (a) rare/absent
    from the reference lexicon, (b) identical across the pair, (c) at
    positions where texts outside the group differ (or the token is
    simply absent from every outside text)."""
    if not outside_texts and not reference_texts:
        return None  # "absent from every text outside" says nothing when there is no outside to compare with
    tokens_a = [t.lower() for t in TOKEN_RE.findall(text_a)]
    tokens_b = set(t.lower() for t in TOKEN_RE.findall(text_b))
    outside_tokens: set[str] = set()
    for t in outside_texts:
        outside_tokens |= set(x.lower() for x in TOKEN_RE.findall(t))
    # a name spelled the same way elsewhere in the corpus is an ordinary spelling, not a common mistake
    for t in reference_texts or []:
        outside_tokens |= set(x.lower() for x in TOKEN_RE.findall(t))

    for token in tokens_a:
        if len(token) < 4 or token in COMMON_WORDS:
            continue
        if token in tokens_b and token not in outside_tokens:
            return DescentSignal(
                kind="shared_error",
                detail=f"shared rare token {token!r}, absent from every text outside this pair",
                strength=5,
            )
    return None


def _find_shared_phrasing(text_a: str, text_b: str) -> DescentSignal | None:
    """Signal 2: rare n-grams (long matching blocks) shared beyond chance."""
    matcher = difflib.SequenceMatcher(a=text_a.lower(), b=text_b.lower())
    ratio = matcher.ratio()
    if ratio >= 0.6:
        longest = max(matcher.get_matching_blocks(), key=lambda m: m.size, default=None)
        detail = f"overall alignment ratio {ratio:.2f}"
        if longest and longest.size > 20:
            detail += f"; longest shared run: {text_a[longest.a: longest.a + longest.size]!r}"
        return DescentSignal(kind="shared_phrasing", detail=detail, strength=3)
    return None


_ANTECEDENT_RE = re.compile(
    r"(?i:reprinted from|quoted from|taken from|copied from|zitiert nach|übernommen aus|nachgedruckt aus|reproduit de|repris de|(?:'|\u2019)dan alıntı)"
    r"\s+(?i:the |der |dem |den |le |la |l['\u2019])?([A-ZÄÖÜÉÇŞİ][\w-]+(?: [A-ZÄÖÜÉÇŞİ][\w-]+){0,4})")


def _find_shared_antecedent(text_a: str, text_b: str) -> DescentSignal | None:
    """Signal 4: both say they took the text from the same third source."""
    a = {m.casefold(): m for m in _ANTECEDENT_RE.findall(text_a)}
    common = sorted(set(a) & {m.casefold() for m in _ANTECEDENT_RE.findall(text_b)})
    if common:
        return DescentSignal(kind="shared_antecedent", detail=f"both cite the same antecedent: {a[common[0]]!r}", strength=2)
    return None


MIN_CUT_WORDS = 6


def _deletions(full: list[str], other: list[str]) -> list[tuple[int, int]]:
    ops = difflib.SequenceMatcher(a=full, b=other, autojunk=False).get_opcodes()
    return [(i1, i2) for tag, i1, i2, _j1, _j2 in ops if tag == "delete" and i2 - i1 >= MIN_CUT_WORDS]


def find_shared_cut(text_a: str, text_b: str, fuller: list[str]) -> DescentSignal | None:
    """Signal 3: both omit the same passage that a third, closely related text has."""
    a, b = (TOKEN_RE.findall(t.lower()) for t in (text_a, text_b))
    for text in fuller:
        c = TOKEN_RE.findall(text.lower())
        if any(difflib.SequenceMatcher(a=c, b=x, autojunk=False).ratio() < 0.5 for x in (a, b)):
            continue
        cuts_b = _deletions(c, b)
        for i1, i2 in _deletions(c, a):
            for k1, k2 in cuts_b:
                if min(i2, k2) - max(i1, k1) >= MIN_CUT_WORDS:
                    return DescentSignal(kind="shared_cut", strength=3,
                                         detail=f"both omit the same passage: {' '.join(c[max(i1, k1):min(i2, k2)])[:120]!r}")
    return None


def check_pair(id_a: str, text_a: str, id_b: str, text_b: str, outside_texts: list[str], *, recall_threshold: float = 0.08,
               reference_texts: list[str] | None = None, fuller_texts: list[str] | None = None,
               known: tuple[DescentSignal, ...] = (), independence_rule: str = "") -> PairVerdict:
    """`outside_texts` should be every OTHER candidate group's texts --
    section 7.3 signal 1 needs the shared token absent from texts
    "outside the group", not merely outside this one pair (a token
    every member of an 11-way reprint family shares is not "outside"
    any single pair within that family). `cluster_by_descent` supplies
    group-level outside texts; a caller checking one isolated pair with
    no broader group should pass `[]` and rely on shared_phrasing alone,
    or accept that shared_error can only be confirmed within a group."""
    similarity = jaccard(text_a, text_b)
    # explicit statements of descent hold whatever the wording shares (signals 4 and 5)
    signals = list(known)
    if antecedent := _find_shared_antecedent(text_a, text_b):
        signals.append(antecedent)
    if similarity >= recall_threshold:
        found = (_find_shared_error(text_a, text_b, outside_texts, reference_texts), _find_shared_phrasing(text_a, text_b),
                 find_shared_cut(text_a, text_b, fuller_texts or []))
        signals = [s for s in found if s] + signals

    if signals:
        verdict = IndependenceVerdict.SHARED_DESCENT
    elif similarity < recall_threshold and (independence_rule or rule()) == "legacy":
        verdict = IndependenceVerdict.INDEPENDENT
    else:
        # Little shared wording proves nothing: a translation, a paraphrase or two
        # reports from one informant look exactly like this (sections 0.4, 7.3).
        verdict = IndependenceVerdict.UNDETERMINED
    return PairVerdict(a=id_a, b=id_b, verdict=verdict, similarity=similarity, signals=tuple(signals))


def _union_find_groups(ids: list[str], pairs_to_union: list[tuple[str, str]]) -> dict[str, list[str]]:
    parent = {i: i for i in ids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs_to_union:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    groups: dict[str, list[str]] = {}
    for i in ids:
        groups.setdefault(find(i), []).append(i)
    return groups


def cluster_by_descent(candidates: list[tuple[str, str]], *, recall_threshold: float = 0.08, reference_texts: list[str] | None = None,
                       known: dict[frozenset, tuple[DescentSignal, ...]] | None = None,
                       independence_rule: str = "") -> tuple[list[DescentCluster], list[PairVerdict]]:
    """candidates: [(id, text), ...]. Two phases per the spec's pipeline
    (section 7.3): (1) recall-oriented shingle similarity forms broad
    candidate groups -- cheap, deliberately permissive; (2) within each
    group, descent signals are extracted with "outside the group" as the
    reference set (not "outside this one pair"), so a token every member
    of an 11-way reprint family shares still counts as absent from
    outside -- then only the pairs actually carrying a signal are merged
    into the final descent cluster. Returns the final clusters plus
    every pairwise verdict computed, for display (section 7.3: "surface
    it explicitly in the output")."""
    ids = [c[0] for c in candidates]
    texts = {c[0]: c[1] for c in candidates}

    recall_pairs = [
        (ids[i], ids[j])
        for i in range(len(ids))
        for j in range(i + 1, len(ids))
        if jaccard(texts[ids[i]], texts[ids[j]]) >= recall_threshold or (known or {}).get(frozenset((ids[i], ids[j])))
    ]
    candidate_groups = _union_find_groups(ids, recall_pairs)

    all_verdicts: list[PairVerdict] = []
    descent_pairs: list[tuple[str, str]] = []
    cluster_signals: dict[str, list[DescentSignal]] = {}

    for group_ids in candidate_groups.values():
        if len(group_ids) < 2:
            continue
        group_set = set(group_ids)
        outside_texts = [texts[i] for i in ids if i not in group_set]
        for i in range(len(group_ids)):
            for j in range(i + 1, len(group_ids)):
                id_a, id_b = group_ids[i], group_ids[j]
                verdict = check_pair(id_a, texts[id_a], id_b, texts[id_b], outside_texts, recall_threshold=recall_threshold,
                                     reference_texts=reference_texts, independence_rule=independence_rule,
                                     fuller_texts=[texts[x] for x in group_ids if x not in (id_a, id_b)],
                                     known=(known or {}).get(frozenset((id_a, id_b)), ()))
                all_verdicts.append(verdict)
                if verdict.verdict == IndependenceVerdict.SHARED_DESCENT:
                    descent_pairs.append((id_a, id_b))

    # Pairs that never shared a candidate group still get a verdict.
    checked = {(v.a, v.b) for v in all_verdicts} | {(v.b, v.a) for v in all_verdicts}
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            id_a, id_b = ids[i], ids[j]
            if (id_a, id_b) not in checked:
                verdict = check_pair(id_a, texts[id_a], id_b, texts[id_b], [], recall_threshold=2.0, independence_rule=independence_rule)
                all_verdicts.append(verdict)
                if verdict.verdict == IndependenceVerdict.SHARED_DESCENT:
                    descent_pairs.append((id_a, id_b))

    final_groups = _union_find_groups(ids, descent_pairs)
    for root, members in final_groups.items():
        if len(members) <= 1:
            continue
        member_set = set(members)
        signals: list[DescentSignal] = []
        for v in all_verdicts:
            if v.a in member_set and v.b in member_set:
                for s in v.signals:
                    if s not in signals:
                        signals.append(s)
        cluster_signals[root] = signals

    clusters = [
        DescentCluster(
            members=tuple(sorted(members)),
            representative=sorted(members)[0],
            signals=tuple(cluster_signals.get(root, [])),
        )
        for root, members in final_groups.items()
        if len(members) > 1
    ]
    return clusters, all_verdicts


def dedupe_by_descent(locators: list, clusters: list[DescentCluster]):
    """Given supporting locators for a claim and the descent clusters
    found among their item ids, keep only the representative locator per
    cluster (plus every locator whose item wasn't clustered at all) --
    this is the "37 passages, 11 share a descent, count as one" collapse
    (section 18)."""
    member_to_root: dict[str, str] = {}
    for cluster in clusters:
        for member in cluster.members:
            member_to_root[member] = cluster.representative

    seen_roots: set[str] = set()
    kept = []
    for loc in locators:
        root = member_to_root.get(loc.item_id)
        if root is None:
            kept.append(loc)
            continue
        if root not in seen_roots:
            seen_roots.add(root)
            kept.append(loc)
    return kept
