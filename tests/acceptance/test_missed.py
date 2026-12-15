"""I: what a literal search misses and a hybrid search finds, and the other way round. No claim status comes from it."""

import re
from pathlib import Path

import numpy as np
import pytest

from dhra.missed import STATEMENT, miss_audit
from dhra.repo import DHRARepo


class Meaning:
    class config:
        model = "fake_model"

    def embed(self, texts):
        return np.array([[1.0, 0.0] if ("price" in t or "cost" in t) else [0.0, 1.0] for t in texts], dtype=np.float32)


@pytest.fixture
def repo(tmp_path):
    r = DHRARepo(tmp_path / "s")
    r.ingest_text("Grain prices rose in Tokat during the spring.", source_id="s")
    r.ingest_text("The cost of bread climbed in the market of Amasya.", source_id="s")
    r.ingest_text("The mill at Sivas burned in autumn.", source_id="s")
    return r


def test_a_query_the_words_miss_but_meaning_finds_is_shown_as_hybrid_only(repo):
    result = miss_audit(repo, "prices rose", embedder=Meaning())
    assert len(result["both"]) == 1 and result["both"][0]["literal"]["text"] == "prices rose"
    assert any("cost of bread" in r["text"] for r in result["only_hybrid"])
    assert result["difference_count"] == len(result["only_literal"]) + len(result["only_hybrid"])
    assert result["statement"] == STATEMENT and not result["neither"]


def test_two_methods_that_agree_leave_the_difference_empty(repo):
    result = miss_audit(repo, "mill")
    assert result["only_literal"] == [] and result["only_hybrid"] == [] and len(result["both"]) == 1 and result["difference_count"] == 0


def test_a_query_nobody_finds_is_neither_and_is_not_worded_as_absence(repo):
    result = miss_audit(repo, "zzzzqq")
    assert result["neither"] is True and "not evidence" in result["statement"]
    assert not re.search(r"no evidence|did not happen|never", result["statement"].replace("is not evidence", ""), re.I)


def test_the_audit_is_read_only_and_the_same_input_gives_the_same_output(repo):
    first = miss_audit(repo, "prices rose", embedder=Meaning())
    events = len(list(repo.events.read_all()))
    again = miss_audit(repo, "prices rose", embedder=Meaning())
    assert first == again
    assert not repo.projection().claims and not [e for e in repo.events.read_all() if e["type"] == "claim.assessed"]
    assert len(list(repo.events.read_all())) - events <= 4  # only the search tool records


def test_the_difference_count_is_not_an_input_to_any_decision():
    src = Path(__file__).resolve().parents[2] / "src" / "dhra"
    for name in ("repo.py", "status.py", "agent.py", "claim_compare.py", "flow.py", "disconfirm.py"):
        assert "difference_count" not in (src / name).read_text() and "miss_audit" not in (src / name).read_text()
