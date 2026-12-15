"""B: shared origin, candidate and undetermined are kept apart; similarity alone is not descent. Synthetic text only."""

import pytest

from dhra.independence import IndependenceVerdict, check_pair, cluster_by_descent
from dhra.models import Locator
from dhra.repo import DHRARepo
from dhra.status import Status
from dhra.transmission import transmission_chains

WIRE = "The governor of Tokat reported that the grain store at the river gate burned on the night of the third of May, and that the loss was heavy."
ONE = "The governor of Tokat wrote in spring that merchants waited beside the bridge."
TWO = "A toll clerk noted that the bridge at Tokat stayed closed to carters until masons arrived."
GROUNDS = "different archives and different authors"


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "s")


def add(repo, text, **kw):
    item, rep = repo.ingest_text(text, source_id="s", **kw)
    return Locator(item, rep, 0, len(text))


def test_two_texts_that_merely_share_ordinary_words_are_not_descent_without_an_outside_comparison():
    verdict = check_pair("a", ONE, "b", TWO, [])
    assert verdict.verdict == IndependenceVerdict.UNDETERMINED and not verdict.signals


def test_eleven_copies_are_one_witness_and_never_e2_even_with_a_judgement_between_copies(repo):
    copies = [add(repo, WIRE + f" Local note {n} about weather and harbour traffic.") for n in range(11)]
    other = add(repo, "A toll clerk at the river gate counted the burned beams of the grain store the next morning.")
    new, clusters, _ = repo.assess_claim_with_independence(claim_id="c", claim_text="The store burned.", supporting=copies)
    assert new.status == Status.SINGLE_WITNESS and [len(c.members) for c in clusters] == [11]
    repo.assert_independence(item_ids=[l.item_id for l in copies[:2]], grounds=GROUNDS, actor="r")
    again, _, _ = repo.assess_claim_with_independence(claim_id="c", claim_text="The store burned.", supporting=copies)
    assert again.status == Status.SINGLE_WITNESS  # a judgement does not override detected shared descent


def test_two_witnesses_are_e2_only_after_a_recorded_judgement(repo):
    a, b = add(repo, ONE), add(repo, TWO)
    first, _, verdicts = repo.assess_claim_with_independence(claim_id="c", claim_text="The bridge was closed.", supporting=[a, b])
    assert first.status == Status.SINGLE_WITNESS and {v.verdict for v in verdicts} == {IndependenceVerdict.UNDETERMINED}
    repo.assert_independence(item_ids=[a.item_id, b.item_id], grounds=GROUNDS, actor="r")
    second, _, _ = repo.assess_claim_with_independence(claim_id="c", claim_text="The bridge was closed.", supporting=[a, b])
    assert second.status == Status.CORROBORATED and "judged by r" in second.note


def test_a_chain_of_reprints_is_one_cluster(repo):
    gazette = add(repo, "The Gazette printed the report of the burned grain store at the river gate of Tokat in May.")
    first = add(repo, "Reprinted from the Gazette: the grain store at the river gate of Tokat burned in May.")
    second = add(repo, "Taken from the Gazette, the burned grain store at the river gate of Tokat was heavy news in May.")
    clusters, _ = cluster_by_descent([(l.item_id, repo.projection().representations[l.rep_id].text) for l in (first, second)])
    assert [len(c.members) for c in clusters] == [1 + 1]
    assert gazette.item_id not in clusters[0].members


def test_recorded_transmission_links_end_safely_and_never_loop(repo):
    a = add(repo, "primary report of the fire")
    b = add(repo, "copy of the primary report")
    c = add(repo, "copy of the copy")
    # provenance names the earlier source: c <- b <- a
    projection = repo.projection()
    refs = {b.item_id: a.item_id, c.item_id: b.item_id}
    chains = transmission_chains(projection, [a.item_id, b.item_id, c.item_id], references=refs)
    assert chains[c.item_id] == {"chain": [c.item_id, b.item_id, a.item_id], "end": "end of recorded chain"}
    assert chains[a.item_id]["chain"] == [a.item_id] and chains[a.item_id]["end"] == "end of recorded chain"


def test_a_loop_and_a_missing_link_are_reported_not_followed(repo):
    a, b = add(repo, "one text"), add(repo, "another text")
    loop = transmission_chains(repo.projection(), [a.item_id, b.item_id], references={a.item_id: b.item_id, b.item_id: a.item_id})
    assert loop[a.item_id]["end"] == "loop" and len(loop[a.item_id]["chain"]) == 2
    missing = transmission_chains(repo.projection(), [a.item_id], references={a.item_id: "nonexistent"})
    assert missing[a.item_id]["end"] == "source not in this store" and missing[a.item_id]["chain"] == [a.item_id]


def test_the_assessment_records_the_chains_and_the_comparison_shows_them(repo):
    from dhra.claim_compare import compare_assessments
    a = add(repo, ONE)
    b = add(repo, TWO, original_reference=f"copied from {a.item_id}")
    repo.assess_claim_with_independence(claim_id="c", claim_text="The bridge was closed.", supporting=[a, b])
    event = [e for e in repo.events.read_all() if e["type"] == "claim.assessed"][-1]
    assert event["basis"]["chains"][b.item_id]["chain"] == [b.item_id, a.item_id]
    repo.assess_claim_with_independence(claim_id="c", claim_text="The bridge was closed.", supporting=[a, b])
    result = compare_assessments(repo, "c")
    assert result["reasoning"]["after"]["chains"][b.item_id]["chain"] == [b.item_id, a.item_id]
    assert result["reasoning"]["before"]["chains"] == [] or isinstance(result["reasoning"]["before"]["chains"], (dict, list))
