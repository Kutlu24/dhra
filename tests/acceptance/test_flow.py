"""H: the flow summary is derived from the log, is consistent, and does not count erased records."""

import pytest

from dhra.erasure import erase_item
from dhra.evidence import search
from dhra.flow import FlowInconsistent, build_flow
from dhra.models import ExclusionReason, Locator
from dhra.repo import DHRARepo


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "s")


def three(repo):
    ids = [repo.ingest_text(f"Report number {n} about the grain market of Tokat.", source_id="s")[0] for n in range(3)]
    repo.exclude_item(item_id=ids[2], reason=ExclusionReason.RESEARCHER_EXCLUDED, actor="ada")
    repo.events.append("access.failed", source_id="catalogue", reason="forbidden", request={"q": "x"})
    return ids


def test_three_records_one_exclusion_one_access_issue_add_up(repo):
    three(repo)
    search(repo, "grain")
    flow = build_flow(repo)
    assert flow["identified"] == 4 and flow["included"] == 2 and flow["access_issues"] == 1
    assert flow["excluded"] == {"total": 1, "by_reason": {"researcher_excluded": 1}} and flow["queries"] == 1
    assert flow["identified"] == flow["included"] + flow["excluded"]["total"] + flow["access_issues"]


def test_an_erased_record_is_in_no_count_and_the_sums_still_hold(repo):
    ids = three(repo)
    erase_item(repo, item_id=ids[0], actor="ada")
    flow = build_flow(repo)
    assert flow["identified"] == 3 and flow["included"] == 1
    assert flow["identified"] == flow["included"] + flow["excluded"]["total"] + flow["access_issues"]


def test_a_log_that_contradicts_itself_gives_no_summary(repo):
    three(repo)
    repo.events.append("item.excluded", item_id="ghost", reason="researcher_excluded", actor="ada", threshold=None, observed=None,
                       reversible=True, task=None)
    with pytest.raises(FlowInconsistent, match="do not exist"):
        build_flow(repo)


def test_the_same_log_gives_the_same_summary_and_unrelated_events_change_nothing(repo):
    ids = three(repo)
    first = build_flow(repo)
    repo.events.append("run.planned", run_id="r1", objective="o", queries=["q"], counter_queries=[], limits={}, actor="r")
    assert build_flow(repo) == first == build_flow(repo)


def test_assessed_counts_records_cited_by_a_claim(repo):
    ids = three(repo)
    rep = repo.projection().reps_by_item[ids[0]][-1]
    text = repo.projection().representations[rep].text
    repo.assess_claim(claim_id="c", claim_text="x", supporting=[Locator(ids[0], rep, 0, len(text))], actor="a")
    assert build_flow(repo)["assessed"] == 1
