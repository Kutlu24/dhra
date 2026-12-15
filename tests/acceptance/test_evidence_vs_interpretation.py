"""D: model text is a proposal, never a source passage; a catalogue record is not a read document. Synthetic text."""

import json

import pytest

from dhra.drafting import approve_draft, create_draft
from dhra.export import export_corpus
from dhra.interchange import standards
from dhra.models import Locator
from dhra.repo import DHRARepo

MARK = "ZEBRAMODELTEXT"


@pytest.fixture
def repo(tmp_path):
    r = DHRARepo(tmp_path / "s")
    r.ingest_text("The bridge at Tokat was repaired in spring.", source_id="s")
    return r


def approved_draft(repo):
    draft_id = create_draft(repo, kind="research_questions", text=f"Perhaps the bridge was repaired twice. {MARK}", actor="model")
    approve_draft(repo, draft_id=draft_id, actor="ada")
    return draft_id


def test_approving_a_draft_does_not_make_it_exportable_evidence(repo, tmp_path):
    approved_draft(repo)
    shared = export_corpus(repo.root, tmp_path / "shared", shareable=True)
    assert MARK not in "".join(p.read_text(errors="ignore") for p in shared.rglob("*") if p.is_file())
    full = export_corpus(repo.root, tmp_path / "full")  # a backup of the whole store: the draft stays a draft event
    for path in (p for p in full.rglob("*") if p.is_file()):
        for line in path.read_text(errors="ignore").splitlines():
            if MARK in line:
                assert json.loads(line)["type"] == "draft.created"
    assert MARK not in standards.prov_jsonld(repo) and MARK not in standards.dublin_core(repo)


def test_a_draft_id_or_a_made_up_place_cannot_be_cited_as_evidence(repo):
    draft_id = approved_draft(repo)
    for bad in (Locator(draft_id, draft_id, 0, 5), Locator("nope", "nope", 0, 1)):
        with pytest.raises(ValueError, match="does not resolve"):
            repo.assess_claim(claim_id="c", claim_text="x", supporting=[bad])
    assert not repo.projection().claims


def test_an_out_of_range_span_is_refused_at_the_library_layer_too(repo):
    item = next(iter(repo.projection().items))
    rep = repo.projection().reps_by_item[item][-1]
    with pytest.raises(ValueError, match="does not resolve"):
        repo.assess_claim(claim_id="c", claim_text="x", supporting=[Locator(item, rep, 0, 10_000)])


def test_a_catalogue_record_is_not_a_read_document(repo):
    from dhra.models import Quality
    item = next(iter(repo.projection().items))
    rec = repo.create_representation(item_id=item, kind="bibliographic_record", producer="catalogue", producer_version="1",
                                     text="Tokat bridges, a catalogue entry.")
    with pytest.raises(ValueError, match="bibliographic"):
        repo.assess_claim(claim_id="c", claim_text="x", supporting=[Locator(item, rec, 0, 5)])


def test_no_model_assisted_path_assigns_a_status(repo):
    from dhra.disconfirm import propose_and_run_disconfirmation
    from dhra.llm import LLMClient, LLMConfig

    class Model(LLMClient):
        def __init__(self):
            super().__init__(LLMConfig("http://x/v1", "k", "fake"))

        def complete(self, messages, **kw):
            return "bridge repaired\nE1 supported"

    propose_and_run_disconfirmation(repo, Model(), claim_text="The bridge was repaired", actor="r")
    assert not repo.projection().claims and not [e for e in repo.events.read_all() if e["type"] == "claim.assessed"]
