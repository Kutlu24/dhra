"""J: cells are bound to source places; empty is 'not recorded'; model proposals stay out until approved."""

import pytest

from dhra import extraction_table as table
from dhra.erasure import erase_item
from dhra.models import Locator
from dhra.repo import DHRARepo

TEXT = "Written at Tokat in 1849 by the governor."


@pytest.fixture
def repo(tmp_path):
    r = DHRARepo(tmp_path / "s")
    r.item, rep = r.ingest_text(TEXT, source_id="s")
    r.where = lambda a, b: Locator(r.item, rep, a, b)
    table.define(r, {"date": "date", "place": "text"}, actor="ada")
    return r


def test_a_cell_without_a_source_place_is_refused(repo):
    with pytest.raises(ValueError, match="source place"):
        table.set_cell(repo, item_id=repo.item, column="place", value="Tokat", locator=None, actor="ada")
    with pytest.raises(ValueError, match="does not resolve"):
        table.set_cell(repo, item_id=repo.item, column="place", value="Tokat", locator=Locator(repo.item, "nope", 0, 3), actor="ada")
    with pytest.raises(ValueError, match="source place"):
        table.set_cell(repo, item_id=repo.item, column="place", value="Tokat", locator=Locator("other", "r", 0, 1), actor="ada")


def test_an_empty_cell_is_not_recorded_and_nothing_is_guessed(repo):
    table.set_cell(repo, item_id=repo.item, column="place", value="Tokat", locator=repo.where(11, 16), actor="ada")
    csv_text = table.export_csv(repo)
    assert "not recorded" in csv_text.splitlines()[1]  # the date cell was never filled
    assert table.rows(repo)[0]["date"] is None
    with pytest.raises(ValueError, match="leave the cell empty"):
        table.set_cell(repo, item_id=repo.item, column="place", value="  ", locator=repo.where(11, 16), actor="ada")


def test_dates_are_checked_by_a_rule_and_the_model_does_not_replace_it(repo):
    for bad in ("1849-13-01", "spring 1849", "1849-02-30"):
        with pytest.raises(ValueError, match="YYYY"):
            table.set_cell(repo, item_id=repo.item, column="date", value=bad, locator=repo.where(20, 24), actor="model", proposed_by_model=True)
    table.set_cell(repo, item_id=repo.item, column="date", value="1849", locator=repo.where(20, 24), actor="ada")


def test_a_model_proposal_is_marked_and_is_not_exported_until_a_person_approves_that_value(repo):
    cell = table.set_cell(repo, item_id=repo.item, column="date", value="1849", locator=repo.where(20, 24), actor="model", proposed_by_model=True)
    assert table.cells(repo)[cell]["origin"] == "model_proposal"
    assert "1849" not in table.export_csv(repo)
    table.approve_cell(repo, cell, actor="ada")
    exported = table.export_csv(repo)
    assert "1849" in exported and "model proposal, approved by ada" in exported
    table.set_cell(repo, item_id=repo.item, column="date", value="1850", locator=repo.where(20, 24), actor="model", proposed_by_model=True)
    assert "1850" not in table.export_csv(repo) and "1849" not in table.export_csv(repo)  # the approval was for the earlier value


def test_a_researchers_own_value_needs_no_approval_and_formulas_are_neutralised(repo):
    table.set_cell(repo, item_id=repo.item, column="place", value="=1+1", locator=repo.where(11, 16), actor="ada")
    assert "'=1+1" in table.export_csv(repo)


def test_an_erased_source_leaves_no_cell_and_is_not_exported(repo):
    table.set_cell(repo, item_id=repo.item, column="place", value="Tokat", locator=repo.where(11, 16), actor="ada")
    erase_item(repo, item_id=repo.item, actor="ada")
    assert table.cells(repo) == {} and table.rows(repo) == [] and "Tokat" not in table.export_csv(repo)
    assert "Tokat" not in repo.events.path.read_text()


def test_a_locked_source_is_left_out_of_the_export(repo):
    table.set_cell(repo, item_id=repo.item, column="place", value="Tokat", locator=repo.where(11, 16), actor="ada")
    repo.events.append("classification.set", target_id=repo.item, label="restricted", actor="ada")
    assert "Tokat" not in table.export_csv(repo)
