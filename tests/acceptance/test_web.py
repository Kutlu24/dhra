"""Web UI acceptance tests -- DHRA_BUILD_SPEC.md section 12.

Not a spec-named phase exit test (the spec's own phases end at Phase 4,
section 17); this checks that the UI actually honours section 12's
mandatory/forbidden list against a live FastAPI TestClient, not just
that the routes exist.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from dhra.models import ExclusionReason
from dhra.repo import DHRARepo
from dhra.web.app import build_app


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "store")


@pytest.fixture
def client(repo):
    return TestClient(build_app(repo))


def test_ingest_text_then_findable_by_search(repo, client):
    resp = client.post(
        "/ingest",
        data={
            "source_id": "manual_upload",
            "access_basis": "public_domain",
            "licence_id": "",
            "original_reference": "",
            "text": "a manually pasted test passage",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"].startswith("/item/")

    found = client.get("/evidence?q=manually")
    assert "Evidence (1)" in found.text


def test_ingest_requires_text_or_file(repo, client):
    resp = client.post("/ingest", data={"source_id": "manual_upload", "access_basis": "public_domain", "licence_id": "", "original_reference": "", "text": ""})
    assert resp.status_code == 400


def test_search_shows_evidence_above_narrative(repo, client):
    repo.ingest_text("the bridge at Tokat was repaired in 1850", source_id="s")
    resp = client.get("/evidence?q=Tokat")
    assert resp.status_code == 200
    body = resp.text
    evidence_pos = body.index("Evidence (")
    narrative_pos = body.find("Generated -- not verified")
    assert evidence_pos != -1
    assert narrative_pos == -1  # no narrative was ever produced -- nothing to mark, and nothing fakes one


def test_search_zero_hits_shows_absence_note_not_narrative(repo, client):
    repo.ingest_text("an unrelated sentence", source_id="s")
    resp = client.get("/evidence?q=zzz_absent_zzz")
    assert resp.status_code == 200
    assert "absence-note" in resp.text
    assert "no mentions found" not in resp.text.lower()


def test_locator_resolves_and_shows_provenance(repo, client):
    item_id, rep_id = repo.ingest_text("a provenance test line", source_id="archive_x")
    resp = client.get(f"/locator/{item_id}/{rep_id}/0/1")
    assert resp.status_code == 200
    assert "archive_x" in resp.text
    assert "public_domain" in resp.text


def test_locator_unresolvable_is_404_not_degraded(repo, client):
    item_id, rep_id = repo.ingest_text("short", source_id="s")
    resp = client.get(f"/locator/{item_id}/{rep_id}/0/9999")
    assert resp.status_code == 404  # a bug, not a degraded result (section 4.6)


def test_claim_status_rendered_as_code_never_bare_number(repo, client):
    item_id, rep_id = repo.ingest_text("a claim source", source_id="s")
    client.post(
        "/claims/assess",
        data={
            "claim_id": "c1",
            "claim_text": "the claim text",
            "actor": "tester",
            "supporting": f"{item_id},{rep_id},0,5",
            "contradicting": "",
            "negating": "",
        },
    )
    resp = client.get("/claims/c1")
    assert resp.status_code == 200
    assert 'class="status-code"' in resp.text
    assert "E5" in resp.text
    # the meaning is in a hover tooltip (title attr), not a numeric score anywhere
    assert "title=\"E5 --" in resp.text


def test_aggregate_always_shows_bias_report_before_buckets(repo, client):
    repo.ingest_text("a lone item", source_id="only_source")
    resp = client.get("/aggregate")
    assert resp.status_code == 200
    bias_pos = resp.text.index("Bias report")
    buckets_pos = resp.text.index("Aggregate: items by source")
    assert bias_pos < buckets_pos


def test_exclusions_grouped_by_reason_with_one_click_restore(repo, client):
    item_id, _rep_id = repo.ingest_text("an excludable item", source_id="s")
    repo.exclude_item(item_id=item_id, reason=ExclusionReason.BELOW_QUALITY, actor="researcher")

    resp = client.get("/exclusions")
    assert resp.status_code == 200
    assert "below_quality_threshold" in resp.text
    assert item_id in resp.text

    restore_resp = client.post(f"/exclusions/{item_id}/restore", follow_redirects=False)
    assert restore_resp.status_code == 303
    assert item_id in repo.corpus_version().item_ids


def test_no_delete_route_exists_anywhere(repo, client):
    """Section 15 anti-requirement: no 'clean up corpus' action that
    deletes anything. Checked structurally against the live route table,
    not just by convention. Without accounts there is nobody whose data
    could be erased, so no delete route exists at all."""
    paths = {route.path for route in client.app.routes}
    assert not any("delete" in p.lower() for p in paths)


def test_the_only_delete_routes_are_a_persons_own_erasure(repo, tmp_path):
    app = build_app(repo, accounts_dir=tmp_path / "accounts")
    paths = {route.path for route in app.routes if "delete" in getattr(route, "path", "").lower()}
    assert paths == {"/account/delete", "/account/sources/{item_id}/delete", "/account/drafts/delete"}


def test_trace_level2_only_shows_discretionary_decisions(repo, client):
    item_id, _rep_id = repo.ingest_text("traced item", source_id="s")
    repo.exclude_item(item_id=item_id, reason=ExclusionReason.RESEARCHER_EXCLUDED, actor="researcher")
    resp = client.get("/trace")
    assert resp.status_code == 200
    assert "item.excluded" in resp.text


def test_assistant_and_teaching_are_separate_pages(client, monkeypatch):
    """v2 nav split Research and Teaching into their own routes (was one
    page, two columns) -- each page shows only its own forms."""
    monkeypatch.delenv("DHRA_GLM_BASE_URL", raising=False)
    monkeypatch.delenv("DHRA_GLM_API_KEY", raising=False)

    assistant_resp = client.get("/assistant")
    assert assistant_resp.status_code == 200
    assert "Suggest research questions" in assistant_resp.text
    assert "Draft exam questions" not in assistant_resp.text
    assert "No LLM backend configured" in assistant_resp.text

    teaching_resp = client.get("/teaching")
    assert teaching_resp.status_code == 200
    assert "Draft exam questions" in teaching_resp.text
    assert "Suggest research questions" not in teaching_resp.text
    assert "No LLM backend configured" in teaching_resp.text


def test_assistant_forms_refuse_without_llm_configured(client, monkeypatch):
    monkeypatch.delenv("DHRA_GLM_BASE_URL", raising=False)
    monkeypatch.delenv("DHRA_GLM_API_KEY", raising=False)
    resp = client.post("/assistant/research-questions", data={"context_query": "x", "actor": "researcher"})
    assert resp.status_code == 503


def test_assistant_research_questions_creates_draft_shown_on_page(repo, client, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="s")

    import requests

    class _FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "1. What caused the 1849 damage?"}}]}

    monkeypatch.setattr(requests.Session, "post", lambda self, *a, **kw: _FakeResp())

    resp = client.post("/assistant/research-questions", data={"context_query": "Tokat", "actor": "researcher"}, follow_redirects=False)
    assert resp.status_code == 303

    page = client.get("/assistant")
    assert "What caused the 1849 damage" in page.text
    assert "research_questions" in page.text


def test_assistant_disconfirm_creates_draft_shown_on_page(repo, client, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    repo.ingest_text("the bridge at Tokat was fully repaired by the autumn", source_id="s")

    import requests

    class _FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "bridge was never repaired\nrepair was abandoned"}}]}

    monkeypatch.setattr(requests.Session, "post", lambda self, *a, **kw: _FakeResp())

    resp = client.post("/assistant/disconfirm", data={"claim_text": "the bridge was repaired", "actor": "researcher"}, follow_redirects=False)
    assert resp.status_code == 303

    page = client.get("/assistant")
    assert "QUERY: bridge was never repaired" in page.text
    assert "disconfirmation" in page.text


def test_chat_shows_evidence_without_llm_configured(repo, client, monkeypatch):
    monkeypatch.delenv("DHRA_GLM_BASE_URL", raising=False)
    monkeypatch.delenv("DHRA_GLM_API_KEY", raising=False)
    repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="s")

    resp = client.post("/chat", data={"message": "Tokat", "history_json": "[]"})
    assert resp.status_code == 200
    assert "Tokat" in resp.text
    assert "No LLM backend configured" in resp.text
    assert "Generated --" not in resp.text  # no narrative badge -- no answer was generated


def test_chat_conversation_state_round_trips_through_the_form(repo, client, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="s")

    import requests

    class _FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "It was repaired in 1849."}}]}

    monkeypatch.setattr(requests.Session, "post", lambda self, *a, **kw: _FakeResp())

    resp = client.post("/chat", data={"message": "Tokat", "history_json": "[]"})
    assert "It was repaired in 1849." in resp.text
    assert 'name="history_json"' in resp.text
    # the hidden field now carries this turn forward for the next POST
    assert "Tokat" in resp.text and "assistant" in resp.text


def test_chat_marks_unsourced_sentences_and_unverified_quotes(repo, client, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="s")

    import requests

    class _FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": 'The bridge was repaired in 1849 [x/y:0-5]. The text says "the bridge was rebuilt in marble by 1850". The governor paid for everything.'}}]}

    monkeypatch.setattr(requests.Session, "post", lambda self, *a, **kw: _FakeResp())

    resp = client.post("/chat", data={"message": "When was the bridge at Tokat repaired?", "history_json": "[]"})
    assert 'class="unsourced"' in resp.text and "no source" in resp.text
    assert "rebuilt in marble by 1850" in resp.text and "word for word" in resp.text


def test_chat_post_sends_the_selected_ui_language_to_the_model(repo, client, monkeypatch):
    from dhra.web.app import LANGUAGE_COOKIE

    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="s")

    import requests

    calls = []

    class _FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "Die Brücke wurde 1849 repariert."}}]}

    def _fake_post(self, url, *, headers, json, timeout):
        calls.append(json)
        return _FakeResp()

    monkeypatch.setattr(requests.Session, "post", _fake_post)

    client.cookies.set(LANGUAGE_COOKIE, "de")
    client.post("/chat", data={"message": "Tokat", "history_json": "[]"})

    assert "German" in calls[0]["messages"][0]["content"]


def test_chat_never_generates_an_answer_without_evidence(repo, client, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    repo.ingest_text("an unrelated sentence", source_id="s")

    import requests

    calls = []

    class _FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "should never be sent"}}]}

    def _fake_post(self, *a, **kw):
        calls.append(1)
        return _FakeResp()

    monkeypatch.setattr(requests.Session, "post", _fake_post)

    resp = client.post("/chat", data={"message": "zzz_absent_zzz", "history_json": "[]"})
    assert resp.status_code == 200
    assert calls == []  # no LLM call at all
    assert "not evidence of non-occurrence" in resp.text.lower()


def test_chat_post_degrades_gracefully_when_llm_backend_fails(repo, client, monkeypatch):
    """Regression test for a real bug: on the live Render deployment
    (2026-09-18), a real GLM call failure reached the browser as a raw
    500. /chat must render normally (with real evidence) and a plain
    warning, never crash the request."""
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="s")

    import requests

    def _failing_post(self, *a, **kw):
        raise requests.exceptions.ConnectionError("Name or service not known")

    monkeypatch.setattr(requests.Session, "post", _failing_post)

    resp = client.post("/chat", data={"message": "Tokat", "history_json": "[]"})
    assert resp.status_code == 200
    assert "Tokat" in resp.text  # real evidence still shown
    assert "Couldn't reach the LLM backend" in resp.text
    assert "Generated --" not in resp.text  # no fabricated narrative badge


def test_assistant_route_returns_502_not_500_when_llm_backend_fails(repo, client, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="s")

    import requests

    def _failing_post(self, *a, **kw):
        raise requests.exceptions.ConnectionError("Name or service not known")

    monkeypatch.setattr(requests.Session, "post", _failing_post)

    resp = client.post("/assistant/research-questions", data={"context_query": "Tokat", "actor": "researcher"}, follow_redirects=False)
    assert resp.status_code == 502


def test_teaching_page_shows_websearch_status(client, monkeypatch):
    monkeypatch.delenv("DHRA_SEARXNG_URL", raising=False)
    resp = client.get("/teaching")
    assert "No web search backend configured" in resp.text

    monkeypatch.setenv("DHRA_SEARXNG_URL", "https://searx.example.org")
    resp = client.get("/teaching")
    assert "Web search is configured" in resp.text


def test_teaching_reading_list_uses_real_web_search_when_configured(repo, client, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    monkeypatch.setenv("DHRA_SEARXNG_URL", "https://searx.example.org")
    repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="s")

    import requests

    class _FakeLLMResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "SECONDARY READINGS FROM WEB SEARCH:\n1. Ottoman Infrastructure Studies"}}]}

    class _FakeSearchResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"results": [{"title": "Ottoman Infrastructure Studies", "url": "https://example.org/a", "content": "a survey"}]}

    monkeypatch.setattr(requests.Session, "post", lambda self, *a, **kw: _FakeLLMResp())
    monkeypatch.setattr(requests.Session, "get", lambda self, *a, **kw: _FakeSearchResp())

    resp = client.post("/teaching/reading-list", data={"course_topic": "Tokat", "actor": "instructor"}, follow_redirects=False)
    assert resp.status_code == 303

    page = client.get("/teaching")
    assert "https://example.org/a" in page.text
    assert "REAL WEB SEARCH RESULTS" in page.text


def test_updates_page_shows_queries_and_new_candidates(repo, client, monkeypatch):
    client.post("/updates/queries", data={"query_text": "Ottoman manuscripts", "actor": "researcher"})

    import requests

    class _FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "results": [
                    {
                        "id": "https://openalex.org/W111",
                        "doi": "https://doi.org/10.1234/W111",
                        "title": "A new find in the Tokat archive",
                        "publication_date": "2026-09-15",
                        "primary_location": {"landing_page_url": "https://doi.org/10.1234/W111"},
                        "authorships": [{"author": {"display_name": "Jane Historian"}}],
                    }
                ]
            }

    monkeypatch.setattr(requests.Session, "get", lambda self, *a, **kw: _FakeResp())

    check_resp = client.post("/updates/check", follow_redirects=False)
    assert check_resp.status_code == 303

    page = client.get("/updates")
    assert "Ottoman manuscripts" in page.text
    assert "A new find in the Tokat archive" in page.text
    assert "Jane Historian" in page.text


def test_updates_check_degrades_gracefully_when_openalex_fails(repo, client, monkeypatch):
    """Same real-bug class as the LLM 500 -- a real backend failure must
    never crash the request."""
    client.post("/updates/queries", data={"query_text": "Ottoman manuscripts", "actor": "researcher"})

    import requests

    def _failing_get(self, *a, **kw):
        raise requests.exceptions.ConnectionError("Name or service not known")

    monkeypatch.setattr(requests.Session, "get", _failing_get)

    resp = client.post("/updates/check", follow_redirects=True)
    assert resp.status_code == 200
    assert "Couldn't reach OpenAlex" in resp.text


def test_updates_dismiss_and_restore_candidate(repo, client, monkeypatch):
    client.post("/updates/queries", data={"query_text": "Ottoman manuscripts", "actor": "researcher"})

    import requests

    class _FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "results": [
                    {
                        "id": "https://openalex.org/W111",
                        "title": "A new find",
                        "publication_date": "2026-09-15",
                        "primary_location": {},
                        "authorships": [],
                    }
                ]
            }

    monkeypatch.setattr(requests.Session, "get", lambda self, *a, **kw: _FakeResp())
    client.post("/updates/check")

    dismiss_resp = client.post("/updates/candidates/W111/dismiss", data={"actor": "researcher"}, follow_redirects=False)
    assert dismiss_resp.status_code == 303

    page = client.get("/updates")
    assert "No new works yet" in page.text
    assert "Dismissed (1)" in page.text

    client.post("/updates/candidates/W111/restore", data={"actor": "researcher"})
    page = client.get("/updates")
    assert "A new find" in page.text


def test_robots_txt_allows_crawling_and_points_at_sitemap(client):
    resp = client.get("/robots.txt")
    assert resp.status_code == 200
    assert "Allow: /" in resp.text
    assert "Sitemap:" in resp.text
    assert "/sitemap.xml" in resp.text


def test_sitemap_xml_lists_the_main_pages(client):
    resp = client.get("/sitemap.xml")
    assert resp.status_code == 200
    assert "application/xml" in resp.headers["content-type"]
    for path in ["<loc>", "/chat</loc>", "/tutorial</loc>", "/assistant</loc>", "/updates</loc>"]:
        assert path in resp.text


def test_pages_carry_seo_meta_tags(client):
    resp = client.get("/")
    assert 'name="description"' in resp.text
    assert 'property="og:title"' in resp.text
    assert 'property="og:description"' in resp.text
    assert 'rel="canonical"' in resp.text
    assert "DHRA keeps every historical claim traceable" in resp.text  # dashboard's own description, not the generic default

    evidence_resp = client.get("/evidence")
    assert "Literal, locator-bound evidence search" in evidence_resp.text  # evidence.html's own page-specific description


def test_homepage_has_valid_jsonld(client):
    import json
    import re

    resp = client.get("/")
    match = re.search(r'<script type="application/ld\+json">(.*?)</script>', resp.text, re.S)
    assert match is not None
    data = json.loads(match.group(1))
    types = {entry["@type"] for entry in data["@graph"]}
    assert {"Organization", "WebSite", "WebApplication"} <= types


def test_demo_banner_renders_as_real_html_not_escaped_text(repo):
    """demo_banner is operator-set (render.yaml/Render dashboard), not
    visitor input -- it must render as real HTML so it can carry an
    actual link (e.g. to a downloadable copy), not literal &lt;a&gt; text."""
    banner_app = build_app(repo, demo_banner='Demo -- <a href="https://example.com/releases">Download it</a>.')
    banner_client = TestClient(banner_app)
    resp = banner_client.get("/")
    assert '<a href="https://example.com/releases">Download it</a>' in resp.text
    assert "&lt;a href" not in resp.text


def test_claim_detail_shows_evidence_graph_with_excerpt_text(repo, client):
    """v2: claim detail is built around a provenance walk (dhra.provenance)
    -- supporting/contradicting evidence render with their real excerpt
    text (not just bare locator links, as before)."""
    supp_id, supp_rep = repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="archive_x")
    contra_id, contra_rep = repo.ingest_text("The bridge at Tokat was never repaired.", source_id="archive_y")
    client.post(
        "/claims/assess",
        data={
            "claim_id": "c1",
            "claim_text": "the bridge was repaired",
            "actor": "tester",
            "supporting": f"{supp_id},{supp_rep},0,20",
            "contradicting": f"{contra_id},{contra_rep},0,20",
            "negating": "",
        },
    )
    resp = client.get("/claims/c1")
    assert resp.status_code == 200
    assert "archive_x" in resp.text
    assert "archive_y" in resp.text
    assert "provenance-graph" in resp.text
    assert "The bridge at Tokat" in resp.text  # real excerpt text, not just a locator link


def test_exclusions_grouped_into_display_buckets(repo, client):
    """v2: exclusions are shown grouped into 5 researcher-facing buckets
    (Duplicate/Low quality/Outside scope/Acquisition problem/Other)
    instead of the raw, more granular ExclusionReason values -- but the
    exact reason is still shown per-row for auditability (I4: nothing
    about the underlying record is hidden, just organised)."""
    item_id, _rep_id = repo.ingest_text("a low quality scan", source_id="s")
    repo.exclude_item(item_id=item_id, reason=ExclusionReason.BELOW_QUALITY, actor="researcher")

    resp = client.get("/exclusions")
    assert resp.status_code == 200
    assert "Low quality" in resp.text  # display bucket
    assert "below_quality_threshold" in resp.text  # exact underlying reason, still visible
    assert "Excluded sources remain auditable" in resp.text


def test_chat_evidence_cards_carry_source_label(repo, client, monkeypatch):
    """v2: chat_post() no longer drops Passage.rationale/score/source when
    flattening to history JSON -- evidence renders as a card with its
    source, not just quoted text."""
    monkeypatch.delenv("DHRA_GLM_BASE_URL", raising=False)
    monkeypatch.delenv("DHRA_GLM_API_KEY", raising=False)
    repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="archive_x")

    resp = client.post("/chat", data={"message": "Tokat", "history_json": "[]"})
    assert resp.status_code == 200
    assert "archive_x" in resp.text
    assert "evidence-card" in resp.text


def test_trace_shows_human_readable_audit_narrative(repo, client):
    """v2: /trace leads with a human-readable Research Audit Trail
    (dhra.trace.audit_narrative), not just raw event-type tables."""
    item_id, rep_id = repo.ingest_text("a traced source", source_id="s")
    client.post(
        "/claims/assess",
        data={"claim_id": "c1", "claim_text": "a traced claim", "actor": "tester", "supporting": f"{item_id},{rep_id},0,5", "contradicting": "", "negating": ""},
    )
    resp = client.get("/trace")
    assert resp.status_code == 200
    assert "Research Audit Trail" in resp.text
    assert "Claim created" in resp.text


def test_sitemap_includes_v2_routes(client):
    resp = client.get("/sitemap.xml")
    assert resp.status_code == 200
    for path in ["/evidence</loc>", "/how-it-works</loc>", "/about</loc>", "/evidence-based-research</loc>", "<loc>", "/sources</loc>", "/teaching</loc>"]:
        assert path in resp.text


CONTENT_PAGES_BATCH_2 = [
    "/digital-humanities-research",
    "/research-assistant",
    "/claims-and-evidence",
    "/digital-humanities-ai",
    "/historical-document-research",
    "/documentation",
    "/blog",
    "/welcome",
]


@pytest.mark.parametrize("path", CONTENT_PAGES_BATCH_2)
def test_content_page_batch_2_renders(client, path):
    resp = client.get(path)
    assert resp.status_code == 200
    assert 'name="description"' in resp.text
    assert "<h1>" in resp.text


@pytest.mark.parametrize("path", CONTENT_PAGES_BATCH_2)
def test_content_page_batch_2_has_lang_prefixed_variants(client, path):
    for lang in ("en", "de", "fr", "it"):
        resp = client.get(f"/{lang}{path}")
        assert resp.status_code == 200, f"{lang}{path}"
        assert f'lang="{lang}"' in resp.text


def test_sitemap_includes_content_page_batch_2(client):
    resp = client.get("/sitemap.xml")
    for path in CONTENT_PAGES_BATCH_2:
        assert f"{path}</loc>" in resp.text


def test_documentation_page_has_real_cli_reference(client):
    resp = client.get("/documentation")
    assert "dhra ingest" in resp.text
    assert "dhra web --accounts-dir" in resp.text


def test_blog_has_a_real_inaugural_post_not_a_placeholder(client):
    resp = client.get("/blog")
    assert "Why DHRA Never Lets the Model Decide" in resp.text
    assert "deterministic function" in resp.text


def test_welcome_page_shows_try_cta_always_and_signup_cta_only_with_accounts(repo, tmp_path):
    no_accounts_client = TestClient(build_app(repo))
    resp = no_accounts_client.get("/welcome")
    assert "Try the demo" in resp.text
    assert "Sign up for your own workspace" not in resp.text

    with_accounts_client = TestClient(build_app(repo, accounts_dir=tmp_path / "accounts", session_secret="x"))
    resp = with_accounts_client.get("/welcome")
    assert "Try the demo" in resp.text
    assert "Sign up for your own workspace" in resp.text


def test_the_stylesheet_address_follows_its_content(tmp_path):
    import hashlib
    from pathlib import Path

    import dhra.web
    from fastapi.testclient import TestClient

    from dhra.repo import DHRARepo
    from dhra.web.app import build_app

    css = Path(dhra.web.__file__).with_name("static") / "css" / "dhra.css"
    page = TestClient(build_app(DHRARepo(tmp_path))).get("/").text
    assert f"dhra.css?v={hashlib.sha256(css.read_bytes()).hexdigest()[:12]}" in page


def test_chat_holds_back_a_strict_models_answer_when_the_check_finds_a_problem(repo, client, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="s")

    import requests

    def reply(content):
        class _FakeResp:
            def raise_for_status(self):
                pass

            def json(self):
                return {"choices": [{"message": {"content": content}}]}

        monkeypatch.setattr(requests.Session, "post", lambda self, *a, **kw: _FakeResp())

    bad = 'The text says "the bridge was rebuilt in marble by 1850".'
    ask = {"message": "When was the bridge at Tokat repaired?", "history_json": "[]"}
    reply(bad)
    plain = client.post("/chat", data=ask).text
    assert "class=\"danger\"" in plain and "held-back" not in plain  # warned, shown
    monkeypatch.setenv("DHRA_CHAT_STRICT_PROFILES", "default,glm")
    held = client.post("/chat", data=ask).text
    assert "class=\"danger\"" in held and "held-back" in held and "Show the answer anyway" in held
    reply("The bridge was repaired in 1849.")
    assert "class=\"danger\"" not in client.post("/chat", data=ask).text


def test_chat_shows_a_one_word_answer_as_a_draft_with_the_note_and_without_an_alarm(repo, client, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    monkeypatch.setenv("DHRA_CHAT_STRICT_PROFILES", "default,glm")
    repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="s")

    import requests

    class _FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "Yes."}}]}

    monkeypatch.setattr(requests.Session, "post", lambda self, *a, **kw: _FakeResp())
    page = client.post("/chat", data={"message": "Was the bridge at Tokat repaired?", "history_json": "[]"}).text
    assert "This answer cites no excerpt" in page  # it can be shown, and it says where it stands
    assert "class=\"danger\"" not in page and "held-back" not in page  # a one-word answer is not called wrong


def test_chat_lists_the_short_statements_it_could_not_check_next_to_a_cited_answer(repo, client, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    item_id, rep_id = repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="s")
    text = f"The bridge at Tokat was repaired in 1849 [{item_id}/{rep_id}:0-41]. Absolutely true."

    import requests

    class _FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": text}}]}

    monkeypatch.setattr(requests.Session, "post", lambda self, *a, **kw: _FakeResp())
    page = client.post("/chat", data={"message": "Was the bridge at Tokat repaired?", "history_json": "[]"}).text
    assert "too short to check against a source" in page and "Absolutely true." in page
