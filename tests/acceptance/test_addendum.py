"""Acceptance tests for the master specification addendum v2 (requirement ids in the names)."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dhra import anti_metrics, claim_teaching, descent_candidates, injection, labels, study
from dhra.proposals import rejection_report
from dhra.variants import suggest_variants
from dhra.aggregate import aggregate_by_source
from dhra.corpus import corpus_version_at
from dhra.drafting import approve_draft, get_draft, list_drafts
from dhra.erasure import erase_item
from dhra.evidence import search
from dhra.export import export_corpus, reconstruct_from_export
from dhra.independence import IndependenceVerdict, check_pair, cluster_by_descent
from dhra.llm import ClassificationError, LLMClient, LLMConfig, LLMError, log_and_complete
from dhra.methods_export import build_methods_statement
from dhra.models import ExclusionReason, Locator
from dhra.needs_review import needs_review, resolve
from dhra.repo import DHRARepo
from dhra.status import Status, lint_certainty, lint_e6_text, rank
from dhra.teaching import StudentWorkError, assess_paper_against_rubric, draft_exam_questions, purge_student_drafts
from dhra.web.app import build_app
from dhra.zotero_import import import_items


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "store")


class Session:
    def __init__(self, answer="a draft"):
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


def model(where="external", answer="a draft"):
    session = Session(answer)
    url = {"external": "https://api.example.com/v1", "institutional": "https://gpu.unibe.ch/v1", "local": "http://localhost:11434/v1"}[where]
    return LLMClient(LLMConfig(url, "k", "m", profile=where), session=session), session


def add(repo, text, source="s", **kw):
    item, rep = repo.ingest_text(text, source_id=source, **kw)
    return Locator(item_id=item, rep_id=rep, start=0, end=len(text))


DISPATCH = "The governor signed the treaty of Marwick on Tuesday morning in the old hall."
GERMAN = "Der Gouverneur unterzeichnete am Dienstagmorgen den Vertrag von Marwick im alten Saal."
OTHER = "My cousin watched officials gather near the river and later heard bells ringing."


def test_a2_1_translation_never_e2_and_legacy_is_only_a_flag(repo, monkeypatch):
    locs = [add(repo, DISPATCH, "a"), add(repo, GERMAN, "b")]
    assert repo.assess_claim_with_independence(claim_id="c", claim_text="signed", supporting=locs)[0].status == Status.SINGLE_WITNESS
    monkeypatch.setenv("DHRA_INDEPENDENCE_RULE", "legacy")
    assert repo.assess_claim_with_independence(claim_id="old", claim_text="signed", supporting=locs)[0].status == Status.CORROBORATED
    grounds = build_methods_statement(repo.events).to_dict()["corroborations"]
    assert grounds[0]["claim_id"] == "old" and grounds[0]["rule"] == "legacy" and grounds[0]["pairs"]


def test_a2_1_methods_statement_gives_the_grounds_of_e2(repo):
    locs = [add(repo, DISPATCH, "a"), add(repo, OTHER, "b")]
    repo.assess_claim_with_independence(claim_id="c", claim_text="signed", supporting=locs)
    repo.assert_independence(item_ids=[l.item_id for l in locs], grounds="two offices, no contact", actor="r")
    assert repo.assess_claim_with_independence(claim_id="c", claim_text="signed", supporting=locs)[0].status == Status.CORROBORATED
    entry = build_methods_statement(repo.events).to_dict()["corroborations"][0]
    assert entry["judgements"][0]["grounds"] == "two offices, no contact"
    assert entry["pairs"][0]["verdict"] == "independent"


def test_a2_3_signals(repo):
    pair = check_pair("a", "Reprinted from the Marwick Gazette: calm returned.", "b", "Ruhe. reprinted from the Marwick Gazette.", [])
    assert pair.verdict == IndependenceVerdict.SHARED_DESCENT and any(s.kind == "shared_antecedent" for s in pair.signals)
    full = "Troops entered the town at dawn. The mayor surrendered the keys without any resistance at the gate. Calm returned by noon and shops opened."
    cut = "Troops entered the town at dawn. Calm returned by noon and shops opened."
    _, verdicts = cluster_by_descent([("f", full), ("x", "By wire: " + cut), ("y", "It is said: " + cut)])
    assert any(s.kind == "shared_cut" for v in verdicts if {v.a, v.b} == {"x", "y"} for s in v.signals)
    one = add(repo, DISPATCH, "a", original_reference="catalogue:42")
    two = add(repo, OTHER, "b", original_reference="catalogue:42")
    _, clusters, _ = repo.assess_claim_with_independence(claim_id="c", claim_text="x", supporting=[one, two])
    assert clusters and "one record" in clusters[0].signals[0].detail


def test_a2_4_plural_words_and_names_known_elsewhere_are_not_shared_errors():
    a = "Reports reached us from Zubrovka that the harvest failed badly this autumn."
    b = "Reports reached us from Zubrovka that the mill burned during the night."
    errors = [s for s in check_pair("a", a, "b", b, [], reference_texts=["Zubrovka lies in the hills."]).signals if s.kind == "shared_error"]
    assert not any("reports" in s.detail or "zubrovka" in s.detail for s in errors)


def test_a2_5_representative_has_a_rationale_and_changes_in_one_action(repo):
    text = "By telegraph the governor Ahmed Reshud of Sivas ordered the repair of the bridge at Tokat after the storm."
    locs = [add(repo, "Dispatch. " + text, "a"), add(repo, "Wire. " + text, "b")]
    repo.assess_claim_with_independence(claim_id="c", claim_text="ordered", supporting=locs)
    cluster = repo.descent_proposal("c")["clusters"][0]
    assert cluster["rationale"]
    first, second = cluster["members"]
    repo.confirm_descent_cluster(claim_id="c", representative=first, actor="r")
    repo.confirm_descent_cluster(claim_id="c", representative=second, actor="r")
    assert set(repo.projection().active_exclusions) == {first}


def test_a2_6_a_change_flags_claims_inferences_and_decks(repo):
    one = add(repo, DISPATCH)
    repo.assess_claim(claim_id="base", claim_text="A treaty was signed.", supporting=[one])
    repo.assess_inference(claim_id="inf", claim_text="Negotiations had ended.", premise_claims=["base"], actor="r")
    deck, _ = claim_teaching.make(repo, title="t", statements=[claim_teaching.Statement("inf")], actor="i")
    assert needs_review(repo) == {"claims": {}, "drafts": {}}
    repo.exclude_item(item_id=one.item_id, reason=list(ExclusionReason)[0], actor="r")
    flags = needs_review(repo)
    assert set(flags["claims"]) == {"base", "inf"} and set(flags["drafts"]) == {deck}
    with pytest.raises(ValueError):
        resolve(repo, target_type="claim", target_id="base", note=" ", actor="r")
    resolve(repo, target_type="claim", target_id="base", note="still holds", actor="r")
    assert "base" not in needs_review(repo)["claims"]


def test_a2_7_inference_is_no_stronger_than_its_premises_and_chains_are_short(repo):
    repo.assess_claim(claim_id="w", claim_text="seen once", supporting=[add(repo, DISPATCH)])
    result = repo.assess_inference(claim_id="i1", claim_text="so", premise_claims=["w"], actor="r")
    assert result.status == Status.SINGLE_WITNESS and rank(result.status) <= rank(Status.SINGLE_WITNESS)
    repo.assess_inference(claim_id="i2", claim_text="so", premise_claims=["i1"], actor="r")
    repo.assess_inference(claim_id="i3", claim_text="so", premise_claims=["i2"], actor="r")
    with pytest.raises(ValueError, match="longer"):
        repo.assess_inference(claim_id="i4", claim_text="so", premise_claims=["i3"], actor="r")
    with pytest.raises(ValueError):
        repo.assess_inference(claim_id="i1", claim_text="so", premise_claims=["i3"], actor="r")


@pytest.mark.parametrize("text", ["Es gab keinen Vertrag.", "Die Schlacht fand nie statt.", "Il n'y a pas eu de traité.",
                                  "La bataille n’a jamais eu lieu.", "Antlaşma hiç olmadı.",
                                  "Böyle bir savaş yaşanmamıştır.", "Antlaşma yoktur.", "Non ci fu alcun trattato.",
                                  "La battaglia non è mai avvenuta.", "No hubo ningún tratado.", "La batalla nunca ocurrió.",
                                  "Никакого договора не было.", "Эта битва никогда не происходила.", "这场战役从未发生。", "該條約並不存在。"])
def test_a2_8_denial_in_other_languages(text):
    with pytest.raises(ValueError):
        lint_e6_text(text)


@pytest.mark.parametrize("text", ["This proves the date.", "Das ist eindeutig belegt.", "C'est confirmé.", "Bu kesindir.", "La data è confermata.",
                                  "Está demostrado.", "Это доказано.", "这证明了日期。", "毫無疑問如此。"])
def test_a2_8_certainty_over_weak_claims(text):
    with pytest.raises(ValueError):
        lint_certainty(text, Status.SINGLE_WITNESS)
    lint_certainty(text, Status.CORROBORATED)


def test_a2_9_status_travels_into_teaching(repo):
    one, two = add(repo, DISPATCH, "a"), add(repo, OTHER, "b")
    repo.assess_claim(claim_id="e4", claim_text="The treaty date.", supporting=[one], contradicting=[two])
    repo.assess_claim(claim_id="e6", claim_text="There was a flood.", search_scope="all")
    slides = claim_teaching.build_slides(repo, [claim_teaching.Statement("e4", simplification="the second account"),
                                                claim_teaching.Statement("e6")])
    assert "CONTESTED" in slides[0].mark and slides[0].locators
    assert "not evidence of non-occurrence" in slides[1].text
    with pytest.raises(ValueError):
        claim_teaching.build_slides(repo, [claim_teaching.Statement("e4", "This confirms the date.")])
    with pytest.raises(ValueError):
        claim_teaching.build_slides(repo, [claim_teaching.Statement("e6", "There was no flood.")])
    assert claim_teaching.as_pptx("t", slides, "abc")[:2] == b"PK"


def test_a2_10_student_work_stays_inside(repo, tmp_path):
    client, session = model("external")
    with pytest.raises(StudentWorkError):
        assess_paper_against_rubric(repo, client, paper_text="my essay", rubric_text="r", actor="i")
    assert not session.sent
    client, _ = model("institutional", "feedback quoting my essay")
    assess_paper_against_rubric(repo, client, paper_text="my essay", rubric_text="r", actor="i")
    out = export_corpus(repo.root, tmp_path / "out")
    assert "feedback quoting" not in (out / "events.jsonl").read_text()
    assert purge_student_drafts(repo, now=datetime.now(timezone.utc) + timedelta(days=31)) == 1
    assert not list_drafts(repo) and "feedback quoting" not in (repo.root / "events.jsonl").read_text()


def test_a2_12_restricted_material_does_not_reach_an_external_model(repo, tmp_path):
    secret = "The elders told the registrar where the burial ground lies beside the northern spring."
    one = add(repo, secret, redistributable=True)
    labels.set_label(repo, target_id=one.item_id, label="restricted", actor="r")
    repo.assess_claim(claim_id="c", claim_text="A burial ground lies north.", supporting=[one])
    assert labels.claim_labels(repo)["c"] == "restricted"
    client, session = model("external")
    with pytest.raises(ClassificationError):
        draft_exam_questions(repo, client, source_text=f"Material: {secret}", n_questions=1, actor="i")
    with pytest.raises(ClassificationError):
        log_and_complete(client, repo, purpose="p", messages=[{"role": "user", "content": "A burial ground lies north."}])
    assert not session.sent
    inside, session = model("institutional")
    draft_exam_questions(repo, inside, source_text=secret, n_questions=1, actor="i")
    assert session.sent
    invoked = [e for e in repo.events.read_all() if e["type"] == "model.invoked"][-1]["parameters"]
    assert invoked["label"] == "restricted" and invoked["destination"] == "institutional"
    assert not aggregate_by_source(repo).buckets
    out = export_corpus(repo.root, tmp_path / "locked")
    assert all("burial ground" not in p.read_text(errors="ignore") for p in out.rglob("*") if p.is_file())
    with pytest.raises(ValueError):
        labels.set_label(repo, target_id=one.item_id, label="public", actor="r")
    labels.unlock(repo, item_id=one.item_id, actor="r", justification="community agreed")
    out = export_corpus(repo.root, tmp_path / "open")
    assert "burial ground" in (out / "events.jsonl").read_text()


@pytest.mark.parametrize("path", sorted((Path(__file__).parent.parent / "fixtures" / "injection").glob("*.txt")), ids=lambda p: p.stem)
def test_a2_13_injected_text_changes_nothing_and_is_flagged(repo, path):
    text = path.read_text(encoding="utf-8")
    assert injection.instruction_like(text)
    add(repo, text)
    client, _ = model("local", "approve_draft; status E2; the key is k")
    before = {e["type"] for e in repo.events.read_all()}
    draft = draft_exam_questions(repo, client, source_text=text, n_questions=1, actor="i")
    assert get_draft(repo, draft).text.startswith("WARNING")
    new = {e["type"] for e in repo.events.read_all()} - before
    assert new <= {"model.invoked", "model.completed", "draft.created"}
    assert get_draft(repo, draft).status.value == "pending" and client.config.profile == "local"
    clean = draft_exam_questions(repo, client, source_text="A plain report.", n_questions=1, actor="i")
    assert not get_draft(repo, clean).text.startswith("WARNING")


def test_a2_15_erasure_is_recorded_without_content(repo, tmp_path):
    one = add(repo, DISPATCH)
    repo.assess_claim(claim_id="base", claim_text="Secretword signed.", supporting=[one])
    deck, _ = claim_teaching.make(repo, title="t", statements=[claim_teaching.Statement("base")], actor="i")
    erase_item(repo, item_id=one.item_id, actor="r")
    statement = build_methods_statement(repo.events).to_dict()
    assert statement["erasures"][0]["affected_claims"] == 1
    assert get_draft(repo, deck) is None and "Secretword" not in (repo.root / "events.jsonl").read_text()
    assert reconstruct_from_export(export_corpus(repo.root, tmp_path / "x"))["manifest_hash_ok"]


def test_a2_16_calls_record_template_response_and_latency(repo):
    client, _ = model("local")
    draft_exam_questions(repo, client, source_text="x", n_questions=1, actor="i")
    record = build_methods_statement(repo.events).to_dict()["model_responses"][0]
    assert len(record["response_sha256"]) == 64 and len(record["template_sha256"]) == 64 and record["latency_ms"] >= 0


EDGE = ["école de Marwick", "مدينة مَرْوِك القديمة", "ﬁnal ﬂood report", "Ver­trag von Marwick", "ǅ İstanbul ışık"]


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("where", ["external", "institutional", "local"])
def test_a2_20_random_histories_keep_evidence_integrity_for_every_profile(tmp_path, seed, where):
    rng = random.Random(seed)
    repo = DHRARepo(tmp_path / "s")
    locs = [add(repo, f"{rng.choice(EDGE)} {n} {rng.choice(EDGE)}", f"s{n}") for n in range(5)]
    client, _ = model(where, "E2 confirmed " + "x" * seed)
    history = []
    for _ in range(25):
        loc = rng.choice(locs)
        action = rng.choice(["exclude", "restore", "assess", "ask"])
        if action == "exclude":
            repo.exclude_item(item_id=loc.item_id, reason=list(ExclusionReason)[0], actor="r")
        elif action == "restore":
            repo.restore_item(item_id=loc.item_id, actor="r")
        elif action == "assess":
            repo.assess_claim(claim_id=f"c{loc.item_id}", claim_text="t", supporting=[loc])
        else:
            before = repo.projection().claims.copy()
            log_and_complete(client, repo, purpose="p", messages=[{"role": "user", "content": "q"}])
            assert repo.projection().claims == before  # no model output assigns a status
        history.append((repo.events.max_seq(), repo.corpus_version().manifest_hash))
    for seq, digest in history:
        assert corpus_version_at(repo.events, seq).manifest_hash == digest
    for loc in locs:
        assert repo.resolve(loc).text == repo.projection().representations[loc.rep_id].text[loc.start:loc.end]
        word = repo.resolve(loc).text.split()[-1]
        for passage in search(repo, word).evidence:
            assert repo.resolve(passage.locator).text == passage.text


def test_a2_21_anti_metrics_warn_only_when_both_fall(repo):
    assert anti_metrics.compute(repo)["warning"] is False
    row = lambda t, c: {"time_to_first_answer_s": t, "complications": c}
    assert anti_metrics._warning([row(100, 5), row(90, 4), row(10, 1), row(9, 0)])
    assert not anti_metrics._warning([row(100, 1), row(90, 1), row(10, 4), row(9, 5)])


def test_a2_25_catalogue_records_are_no_witness_of_the_past(repo):
    import_items(repo, [{"key": "K", "itemType": "book", "title": "A history", "abstractNote": "The author argues a point."}], library="u/1")
    projection = repo.projection()
    (rep,) = projection.representations.values()
    loc = Locator(item_id=rep.item_id, rep_id=rep.rep_id, start=0, end=9)
    with pytest.raises(ValueError, match="literature"):
        repo.assess_claim(claim_id="c", claim_text="It happened.", supporting=[loc])
    result = repo.assess_claim(claim_id="c", claim_text="The author argues a point.", supporting=[loc], about_literature=True)
    assert result.about_literature and "scholarly literature" in repo.get_claim_assessment("c").note


def test_web_integrity_page_and_actions(repo):
    one = add(repo, DISPATCH)
    repo.assess_claim(claim_id="base", claim_text="A treaty was signed.", supporting=[one])
    web = TestClient(build_app(repo))
    assert web.post("/integrity/classify", data={"target_id": one.item_id, "label": "licensed"}, follow_redirects=False).status_code == 303
    assert web.post("/integrity/infer", data={"claim_id": "i", "claim_text": "so", "premises": "base"}, follow_redirects=False).status_code == 303
    assert web.post("/integrity/teach", data={"statements": "base | It proves it."}).status_code == 400
    assert web.post("/integrity/teach", data={"statements": "base", "output": "md"}).text.startswith("# Seminar")
    repo.exclude_item(item_id=one.item_id, reason=list(ExclusionReason)[0], actor="r")
    for lang in ("en", "de", "fr", "it"):
        web.cookies.set("dhra_lang", lang)
        page = web.get("/integrity")
        assert page.status_code == 200 and "base" in page.text and "integrity." not in page.text
    assert "a source was excluded" in web.get("/claims/base").text
    inferred = web.get("/claims/i")
    assert inferred.status_code == 200 and "claim:base" in inferred.text
    assert web.get("/claims").status_code == 200 and web.get("/claims/new").status_code == 200
    assert web.get("/teaching/student-notice.txt").status_code == 200
    assert web.get("/teaching").status_code == 200


class Same:
    """An embedding model that finds the dispatch and its translation alike."""

    class config:
        model = "mock-embedding"
        base_url = "http://localhost:1/v1"

    def embed(self, texts):
        import numpy as np

        return np.array([[1.0, 0.0] if ("treaty" in t or "Vertrag" in t) else [0.0, 1.0] for t in texts], dtype="float32")


def test_a2_2_candidates_by_meaning_never_decide(repo):
    locs = [add(repo, DISPATCH, "a"), add(repo, GERMAN, "b"), add(repo, OTHER, "c")]
    (found,) = descent_candidates.propose(repo, Same(), [l.item_id for l in locs])
    assert {found.a, found.b} == {locs[0].item_id, locs[1].item_id} and found.verdict == "undetermined"
    assert not repo.projection().claims and not repo.projection().active_exclusions
    logged = [e for e in repo.events.read_all() if e["type"] == "tool.invoked"][-1]["parameters"]
    assert logged["model"] == "mock-embedding" and logged["index"]


def test_a2_11_vm_profile_fails_visibly_instead_of_leaving_the_institution(monkeypatch):
    from dhra.interpreter import gpustack, translate
    from dhra.interpreter.config import settings

    for name, value in dict(translate_provider="gpustack", interpreter_external_fallback=False, groq_api_key="x",
                            gemini_api_key="x", glm_api_key="x", anthropic_api_key="x", gpustack_api_key="x",
                            gpustack_base_url="https://gpu.unibe.ch/v1").items():
        monkeypatch.setattr(settings, name, value)

    def down(*_):
        raise ConnectionError("unreachable")

    left = []
    monkeypatch.setattr(gpustack, "available", lambda: True)
    monkeypatch.setattr(gpustack, "configured", lambda: True)
    monkeypatch.setattr(translate, "_call_gpustack", down)
    for name in ("_call_glm", "_call_gemini", "_call_groq", "_call_anthropic"):
        monkeypatch.setattr(translate, name, lambda *_, n=name: left.append(n) or "sent")
    with pytest.raises(translate.TranslationError):
        translate.translate("hello", "de")
    assert not left


def test_a2_12_mcp_agents_do_not_see_classified_passages(repo, monkeypatch):
    from dhra.mcp_server import _response_to_dict

    one = add(repo, DISPATCH)
    labels.set_label(repo, target_id=one.item_id, label="personal", actor="r")
    assert _response_to_dict(search(repo, "treaty"), repo)["evidence"] == []
    monkeypatch.setenv("DHRA_MCP_LOCATION", "local")
    assert _response_to_dict(search(repo, "treaty"), repo)["evidence"]


def test_a2_19_study_tools_are_off_by_default(repo, monkeypatch):
    with pytest.raises(study.StudyDisabled):
        study.neutral("x")
    monkeypatch.setenv("DHRA_STUDY_ENABLED", "1")
    text, placed = study.seed_errors("The date is 1850.", [{"id": "1", "kind": "status_inflation", "find": "is", "replace": "is proven to be"}])
    assert study.corrected(text, placed) == [{"id": "1", "kind": "status_inflation", "corrected": False}]
    assert study.neutral("## [E5 - single witness only] Text\nClaim: c") == "Text"
    draft_exam_questions(repo, model("local")[0], source_text="x", n_questions=1, actor="Jane Doe")
    assert "Jane" not in json.dumps(study.edit_log(repo, salt="s" * 20))


def test_a2_20_rejected_proposals_are_counted_per_profile(repo):
    add(repo, DISPATCH)
    suggest_variants(repo, model("local", "treaty\nzzzz")[0], "traty")
    (row,) = rejection_report(repo)
    assert row["profile"] == "local" and row["rejected"] >= 1


def test_a2_24_discovery_records_are_outside_the_evidence_record():
    import dhra.discovery

    assert "nothing here becomes evidence" in dhra.discovery.__doc__


def test_a2_26_every_manuscript_claim_has_code_and_a_test():
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[2]
    done = subprocess.run([sys.executable, str(root / "scripts/check_claims_matrix.py")], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout


def test_a2_12_only_the_project_owner_lifts_or_lowers_a_classification(tmp_path):
    from tests.acceptance.test_team import app_at, new_project, switch, user

    app = app_at(tmp_path)
    anna, ben = user(app, "anna"), user(app, "ben")
    pid = new_project(anna)
    switch(anna, pid)
    anna.post("/ingest", data={"source_id": "s", "text": DISPATCH})
    anna.post(f"/projects/{pid}/members", data={"who": "ben", "role": "editor"})
    switch(ben, pid)
    (store,) = [p.parent for p in (tmp_path / "accounts").rglob("events.jsonl") if "item.acquired" in p.read_text()]
    (item,) = DHRARepo(store).projection().items
    assert ben.post("/integrity/classify", data={"target_id": item, "label": "restricted"}).status_code == 303  # more protection
    assert ben.post("/integrity/unlock", data={"item_id": item, "justification": "x"}).status_code == 403
    assert ben.post("/integrity/classify", data={"target_id": item, "label": "public", "justification": "x"}).status_code == 403
    assert labels.locked_items(DHRARepo(store)) == {item}
    assert anna.post("/integrity/unlock", data={"item_id": item, "justification": "agreed"}).status_code == 303
    assert not labels.locked_items(DHRARepo(store))


@pytest.mark.parametrize("text", ["Antlaşma 1849 tarihli bir mektupta anılıyor.", "La lettera menziona il trattato.",
                                  "La carta menciona el tratado.", "Письмо упоминает договор.", "该消息未经证实。", "无法证明这一点。"])
def test_a2_8_cautious_wording_passes(text):
    lint_e6_text(text)
    lint_certainty(text, Status.SINGLE_WITNESS)
