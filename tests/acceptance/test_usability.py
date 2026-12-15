"""L (the part that needs no people and no network): step states, one-screen summary, four-part messages."""

import pytest

from dhra import usability
from dhra.discovery import Record, review
from dhra.discovery.saved import save
from dhra.repo import DHRARepo
from dhra.web.i18n import TRANSLATIONS


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "s")


def states(repo, **kw):
    return {s["step"]: s["state"] for s in usability.first_run_steps(repo, **kw)}


def test_an_empty_store_has_every_step_waiting_except_screening_which_is_skipped(repo):
    got = states(repo)
    assert list(got) == list(usability.STEPS) and got["screening"] == usability.SKIPPED
    assert {v for k, v in got.items() if k != "screening"} == {usability.WAITING}


def test_steps_move_to_done_from_what_was_recorded_and_unchecked_citations_stay_waiting(repo):
    repo.ingest_text("The bridge at Tokat was repaired.", source_id="s")
    rec = Record.from_dict({"title": "On bridges", "authors": ["Kaya"], "year": 1999, "doi": "10.1234/abc"})
    save(repo, rec, actor="r")
    got = states(repo, topic_chosen=True)
    assert got["topic_and_language"] == got["add_sources"] == usability.DONE
    assert got["screening"] == usability.WAITING and got["citation_check"] == usability.WAITING
    review.screen(repo, rec.record_id, "include", reason="on topic", actor="r")
    assert states(repo)["screening"] == usability.DONE


def test_the_one_screen_summary_is_read_from_recorded_decisions(repo):
    ids = []
    for n in range(3):
        rec = Record.from_dict({"title": f"On bridges {n}", "authors": ["Kaya"], "year": 1990 + n, "doi": f"10.1234/abc{n}"})
        save(repo, rec, actor="r")
        ids.append(rec.record_id)
    review.screen(repo, ids[0], "exclude", reason="off topic", actor="r")
    review.screen(repo, ids[1], "include", reason="on topic", actor="r")
    assert usability.status_summary(repo) == {"sources_processed": 0, "decisions_waiting": 1, "records_rejected": 1}


def test_a_message_needs_all_four_parts():
    ok = usability.message("This sentence is cited, but its support was not assessed.", "doi:10.1234/abc", "item 1, representation 2, 10-40",
                           "Run the support check or remove the sentence.")
    assert set(ok) == {"what", "source", "location", "next"}
    with pytest.raises(ValueError, match="four parts"):
        usability.message("Not found.", "", "p. 3", "Try again.")


def test_every_language_has_every_key_the_english_interface_has():
    english = set(TRANSLATIONS["en"])
    for language in ("de", "fr", "it"):
        assert english - set(TRANSLATIONS[language]) == set(), language
