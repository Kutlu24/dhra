"""Evidence and claim graph (Master section 4) and historical source criticism (section 5)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from dhra import claim_graph, labels, source_criticism
from dhra.agent import describe_sources
from dhra.erasure import erase_item
from dhra.export import export_corpus
from dhra.llm import ClassificationError, LLMClient, LLMConfig
from dhra.methods_export import build_methods_statement
from dhra.methods_export import _corroborations
from dhra.methods_document import to_docx, to_html
from dhra.models import ExclusionReason, Locator
from dhra.repo import DHRARepo
from dhra.status import Status
from dhra.web.app import build_app

REPORT = "The governor of Tokat reported on the third of May that the grain store had burned during the night."
CLERK = "The grain store stood unharmed all summer, according to the toll clerk."


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "store")


def add(repo, text):
    item, rep = repo.ingest_text(text, source_id="synthetic")
    return Locator(item_id=item, rep_id=rep, start=0, end=len(text))


def contested(repo):
    a, b = add(repo, REPORT), add(repo, CLERK)
    repo.assess_claim(claim_id="fire", claim_text="The grain store burned.", supporting=[a], contradicting=[b])
    return a, b


class Model:
    def __init__(self, answer):
        self.answer, self.sent = answer, []

    def post(self, url, **kwargs):
        self.sent.append(kwargs["json"])
        answer = self.answer

        class Reply:
            def raise_for_status(self):
                pass

            def json(self):
                return {"choices": [{"message": {"content": answer}}]}

        return Reply()


def client_for(answer, base_url="http://127.0.0.1:1/v1"):
    session = Model(answer)
    return LLMClient(LLMConfig(base_url, "k", "test-model"), session=session), session


# --- graph -------------------------------------------------------------------


def test_graph_links_sources_passages_and_claims_with_counter_evidence(repo):
    a, b = contested(repo)
    graph = claim_graph.build(repo)
    assert {(e.relation, e.passage) for e in graph.edges} == {("supports", claim_graph.key_of(a)), ("contradicts", claim_graph.key_of(b))}
    assert graph.passages[claim_graph.key_of(b)].text == CLERK
    node = graph.claims["fire"]
    assert node.statement_type == "contradicted" and node.unreviewed == 2 and node.witnesses == ((a.item_id,),)


def test_copies_count_as_one_witness(repo):
    a, b = add(repo, REPORT), add(repo, REPORT + " Further news follows.")
    repo.assess_claim_with_independence(claim_id="c", claim_text="The store burned.", supporting=[a, b])
    graph = claim_graph.build(repo)
    assert graph.claims["c"].witnesses == (tuple(sorted((a.item_id, b.item_id))),)
    assert [l.kind for l in graph.source_links] == ["shared_descent"]


def test_review_is_shown_and_never_changes_the_status(repo):
    a, _ = contested(repo)
    key = claim_graph.key_of(a)
    with pytest.raises(ValueError):
        claim_graph.review_edge(repo, claim_id="fire", relation="supports", passage=key, verdict="disputed", note=" ", actor="r")
    with pytest.raises(ValueError):
        claim_graph.review_edge(repo, claim_id="fire", relation="contradicts", passage=key, verdict="holds", note="", actor="r")
    claim_graph.review_edge(repo, claim_id="fire", relation="supports", passage=key, verdict="disputed", note="hearsay", actor="r")
    node = claim_graph.build(repo).claims["fire"]
    assert node.disputed == 1 and node.unreviewed == 1 and node.assessment.status == Status.CONTESTED
    repo.assess_claim(claim_id="fire", claim_text="The store burned down.", supporting=[a], contradicting=[claim_graph.build(repo).passages[p].locator
                      for p in [e.passage for e in claim_graph.build(repo).edges if e.relation == "contradicts"]])
    assert claim_graph.build(repo).claims["fire"].unreviewed == 2  # reviews of the old wording no longer count
    assert build_methods_statement(repo.events).to_dict()["edge_reviews"][0]["verdict"] == "disputed"


def test_inference_brings_its_premises_and_flags_excluded_sources(repo):
    a, _ = contested(repo)
    repo.assess_claim(claim_id="one", claim_text="A report arrived.", supporting=[a])
    repo.assess_inference(claim_id="then", claim_text="News travelled.", premise_claims=["one"], actor="r")
    repo.exclude_item(item_id=a.item_id, reason=ExclusionReason.RESEARCHER_EXCLUDED, actor="r")
    graph = claim_graph.build(repo, "then")
    assert set(graph.claims) == {"then", "one"} and graph.claims["then"].statement_type == "hypothesis"
    assert graph.premises[0].premise == "claim:one" and graph.passages[claim_graph.key_of(a)].excluded
    assert graph.claims["one"].review_reasons
    with pytest.raises(ValueError):
        claim_graph.build(repo, "nothing")


def test_download_keeps_restricted_text_back(repo):
    a, b = contested(repo)
    labels.set_label(repo, target_id=b.item_id, label="restricted", actor="r")
    data = claim_graph.as_dict(claim_graph.build(repo), labels.locked_items(repo))
    text = json.dumps(data)
    assert CLERK not in text and "The grain store burned." not in text and REPORT in text


def test_graph_pages(repo):
    a, _ = contested(repo)
    client = TestClient(build_app(repo))
    page = client.get("/claim-graph?claim=fire")
    assert page.status_code == 200 and "<svg" in page.text and "toll clerk" in page.text
    assert client.get("/claim-graph?claim=none").status_code == 404
    assert client.get("/claim-graph.json").json()["edges"]
    sent = client.post("/claim-graph/review", data={"claim_id": "fire", "relation": "supports", "passage": claim_graph.key_of(a),
                       "verdict": "holds", "only": "fire"}, follow_redirects=False)
    assert sent.status_code == 303 and sent.headers["location"] == "/claim-graph?claim=fire"
    for lang in ("en", "de", "fr", "it"):
        client.cookies.set("dhra_lang", lang)
        text = client.get("/claim-graph").text
        assert "graph." not in text.split("<main>")[1].replace("claim-graph.", "")


def test_exports_withhold_notes_on_any_link_of_a_touched_claim(repo, tmp_path):
    a, b = contested(repo)
    claim_graph.review_edge(repo, claim_id="fire", relation="supports", passage=claim_graph.key_of(a), verdict="disputed",
                            note="NOTE-QUOTING-THE-CLERK", actor="r")
    repo.assess_inference(claim_id="then", claim_text="INFERRED-FROM-THE-CLERK", premise_claims=["fire"], actor="r")
    labels.set_label(repo, target_id=b.item_id, label="restricted", actor="r")
    statement = build_methods_statement(repo.events, withheld=labels.locked_items(repo)).to_dict()
    assert statement["edge_reviews"][0]["note"] == ""
    out = export_corpus(repo.root, tmp_path / "out")
    everything = "".join(p.read_text(errors="ignore") for p in out.rglob("*.json*"))
    assert "NOTE-QUOTING-THE-CLERK" not in everything and "INFERRED-FROM-THE-CLERK" not in everything


def test_corroboration_grounds_follow_claim_history_and_judgement_sources():
    events = [
        {"type": "claim.assessed", "claim_id": "c", "status": "E1", "supporting": [{"item_id": "restricted"}]},
        {"type": "independence.asserted", "judgement_id": "j", "item_ids": ["a", "b"],
         "grounds": "QUOTED-RESTRICTED-SOURCE", "actor": "r"},
        {"type": "claim.assessed", "claim_id": "c", "status": "E2",
         "basis": {"items": ["a", "b"], "judgements": ["j"], "rule": "reviewed", "pairs": []}},
    ]
    entry = _corroborations(events, None, {"restricted"})[0]
    assert entry["judgements"][0]["grounds"] == ""

    events[0] = {"type": "claim.assessed", "claim_id": "unrelated", "status": "E1", "supporting": []}
    events[1]["item_ids"] = ["a", "restricted"]
    entry = _corroborations(events, None, {"restricted"})[0]
    assert entry["judgements"][0]["grounds"] == ""


def test_methods_documents_show_criticism_and_link_reviews(repo):
    a, _ = contested(repo)
    source_criticism.record(repo, item_id=a.item_id, field="bias", text="Official perspective.", actor="historian")
    claim_graph.review_edge(repo, claim_id="fire", relation="supports", passage=claim_graph.key_of(a),
                            verdict="disputed", note="Compare the register.", actor="historian")
    statement = build_methods_statement(repo.events)
    html = to_html(statement)
    from io import BytesIO
    from docx import Document
    word = " ".join(cell.text for table in Document(BytesIO(to_docx(statement))).tables for row in table.rows for cell in row.cells)
    for content in (html, word):
        assert "Official perspective." in content
        assert "Compare the register." in content


# --- source criticism ---------------------------------------------------------


def test_researcher_entries_stand_side_by_side_and_can_be_withdrawn(repo):
    a = add(repo, REPORT)
    assert "no source criticism recorded" in describe_sources(repo, [a.item_id])[0]["gaps"]
    first = source_criticism.record(repo, item_id=a.item_id, field="bias", text="Writes to excuse himself.", actor="r")
    source_criticism.record(repo, item_id=a.item_id, field="bias", text="No motive visible.", actor="s")
    with pytest.raises(ValueError):
        source_criticism.record(repo, item_id=a.item_id, field="reliability_score", text="7/10", actor="r")
    with pytest.raises(ValueError):
        source_criticism.record(repo, item_id=a.item_id, field="source_class", text="for the fire", actor="r")
    assert len(source_criticism.of_item(repo, a.item_id).entries) == 2
    source_criticism.withdraw(repo, item_id=a.item_id, criticism_id=first, reason="misread", actor="r")
    found = source_criticism.of_item(repo, a.item_id)
    assert [e.actor for e in found.entries] == ["s"] and found.withdrawn == 1
    assert repo.projection().assertions == {}  # criticism never becomes metadata


def test_model_suggestions_need_a_verbatim_quote_and_a_person(repo):
    a = add(repo, REPORT)
    client, session = client_for(json.dumps([
        {"field": "perspective", "text": "An official reporting upward.", "quote": "The governor of Tokat reported"},
        {"field": "bias", "text": "Invented.", "quote": "the governor lied"},
        {"field": "score", "text": "9", "quote": "grain"},
    ]))
    assert source_criticism.suggest(repo, client, item_id=a.item_id, actor="r") == (1, 2)
    assert "<material>" in session.sent[0]["messages"][1]["content"]
    found = source_criticism.of_item(repo, a.item_id)
    assert not found.entries and repo.resolve(found.open_suggestions[0].evidence).text == "The governor of Tokat reported"
    assert build_methods_statement(repo.events).to_dict()["source_criticism"] == []
    source_criticism.decide(repo, item_id=a.item_id, criticism_id=found.open_suggestions[0].criticism_id, decision="accept", actor="k")
    entry = source_criticism.of_item(repo, a.item_id).entries[0]
    assert entry.actor == "k" and entry.model == "test-model"
    assert build_methods_statement(repo.events).to_dict()["source_criticism"][0]["suggested_by_model"] == "test-model"


def test_restricted_source_is_not_sent_to_an_external_model(repo):
    a = add(repo, REPORT)
    labels.set_label(repo, target_id=a.item_id, label="restricted", actor="r")
    client, session = client_for("[]", base_url="https://models.example.com/v1")
    with pytest.raises(ClassificationError):
        source_criticism.suggest(repo, client, item_id=a.item_id, actor="r")
    assert session.sent == []


def test_shared_export_and_erasure_cover_criticism_and_reviews(repo, tmp_path):
    a, _ = contested(repo)
    source_criticism.record(repo, item_id=a.item_id, field="bias", text="SECRET-OBSERVATION", actor="r")
    claim_graph.review_edge(repo, claim_id="fire", relation="supports", passage=claim_graph.key_of(a), verdict="disputed",
                            note="SECRET-NOTE", actor="r")
    out = export_corpus(repo.root, tmp_path / "out", shareable=True)
    everything = "".join(p.read_text(errors="ignore") for p in out.rglob("*.json*"))
    assert "SECRET-OBSERVATION" not in everything and "SECRET-NOTE" not in everything
    erase_item(repo, item_id=a.item_id, actor="r")
    log = repo.events.path.read_text()
    assert "SECRET-OBSERVATION" not in log and "SECRET-NOTE" not in log


def test_criticism_pages(repo):
    a, _ = contested(repo)
    client = TestClient(build_app(repo))
    assert a.item_id in client.get("/criticism").text
    sent = client.post("/criticism/record", data={"item_id": a.item_id, "field": "genre", "text": "An official report."},
                       follow_redirects=False)
    assert sent.status_code == 303
    page = client.get(f"/criticism?item={a.item_id}").text
    assert "An official report." in page and "fire" in page  # the contradiction is read off the claim
    assert client.get("/criticism?item=nothing").status_code == 404
    assert client.post("/criticism/record", data={"item_id": a.item_id, "field": "x", "text": "y"}).status_code == 400
    assert client.post("/criticism/suggest", data={"item_id": a.item_id}).status_code in (409, 503)
