"""The checks keep noticing what they are said to notice (eval/mutation): correct answers, broken on purpose."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "eval" / "mutation" / "run.py"


@pytest.fixture(scope="module")
def results():
    if not SCRIPT.exists():
        pytest.skip("eval/ is not part of this installation")
    spec = importlib.util.spec_from_file_location("dhra_mutation_run", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.run(per_text=6)["results"]


def share(cell, *kinds):
    return sum(cell[k] for k in kinds) / cell["n"]


def test_unbroken_answers_are_left_alone(results):
    for style in ("prose", "claims"):
        assert share(results[style]["unbroken"], "flagged") == 0
        assert share(results[style]["unbroken"], "hinted") <= 0.05


@pytest.mark.parametrize("marks", ["double marks", "straight marks", "single marks", "straight single marks", "guillemets", "German marks"])
def test_an_altered_quotation_is_flagged_whatever_marks_it_stands_in(results, marks):
    assert share(results["prose"][f"quotation altered, {marks}"], "flagged") >= 0.95


def test_formal_faults_are_always_flagged(results):
    for name in ("place never shown", "no citation", "quotation given to the wrong passage"):
        assert share(results["prose"][name], "flagged") == 1
    for name in ("place never shown", "quotation altered", "wrong passage"):
        assert share(results["claims"][name], "flagged") == 1
    assert share(results["prose"]["short quotation altered"], "hinted", "flagged") == 1


def test_changed_numbers_and_denials_are_mostly_pointed_at(results):
    for style in ("prose", "claims"):
        assert share(results[style]["number changed"], "hinted", "flagged") >= 0.75
        assert share(results[style]["denial added"], "hinted", "flagged") >= 0.6


def test_what_the_checks_cannot_see_stays_on_record(results):
    """An invention with a valid place, and a real quotation that has nothing to do with the claim, are faults of meaning. If this
    ever fails because a check notices them, look twice at what that check claims to know."""
    assert share(results["claims"]["invention"], "flagged") == 0
    assert share(results["claims"]["wrong passage, quoted correctly"], "flagged") == 0
