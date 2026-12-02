"""Citing, correcting, spelling variants and exports in the browser."""

from __future__ import annotations

import io
import zipfile

import pytest
from docx import Document
from fastapi.testclient import TestClient
from PIL import Image

from dhra.annotation import add_annotation
from dhra.models import Locator
from dhra.export import export_corpus, reconstruct_from_export
from dhra.llm import LLMClient
from dhra.repo import DHRARepo
from dhra.variants import parse_variants
from dhra.web.app import build_app


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "store")


@pytest.fixture
def client(repo):
    return TestClient(build_app(repo))


def test_correction_adds_a_version_and_keeps_the_old_one(repo, client):
    item_id, rep_id = repo.ingest_text("the brigde at Tokat", source_id="s")
    assert "the brigde at Tokat" in client.get(f"/correct/{item_id}").text
    r = client.post(f"/correct/{item_id}", data={"parent": rep_id, "text": "the bridge\r\nat Tokat", "actor": "anna"}, follow_redirects=False)
    assert r.status_code == 303
    reps = repo.projection().representations
    new = next(x for x in reps.values() if x.parent_rep_id == rep_id)
    assert new.text == "the bridge\nat Tokat" and new.quality.manually_corrected and reps[rep_id].text == "the brigde at Tokat"


def test_correction_cannot_hang_a_version_on_another_source(repo, client):
    a, _ = repo.ingest_text("one", source_id="s")
    _, other = repo.ingest_text("two", source_id="s")
    assert client.post(f"/correct/{a}", data={"parent": other, "text": "x"}).status_code == 404


def test_page_picture_is_re_encoded(repo, client):
    out = io.BytesIO()
    Image.new("RGB", (20, 20), "white").save(out, "TIFF")
    item_id = repo.acquire_item(out.getvalue(), source_id="s", method="manual_upload", access_basis="unknown", media_type="image/tiff")
    r = client.get(f"/page/{item_id}/1.png")
    assert r.status_code == 200 and r.content.startswith(b"\x89PNG")
    assert client.get(f"/page/{item_id}/2.png").status_code == 404


def test_transcription_text_cannot_break_out_of_the_citing_script(repo, client):
    item_id, _ = repo.ingest_text("</script><script>alert(1)</script>", source_id="s")
    body = client.get(f"/item/{item_id}").text
    assert "<script>alert(1)" not in body


def test_picked_variants_are_searched_and_named(repo, client):
    repo.ingest_text("they shewed the way", source_id="s")
    assert "Evidence (1)" in client.get("/evidence", params={"q": "showed", "v": "shewed"}).text


def test_variant_suggestions_are_not_searched_until_picked(repo, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://model.example/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "k")
    monkeypatch.setattr(LLMClient, "complete", lambda self, messages, **kw: "- shewed\nshowed\n")
    r = TestClient(build_app(repo)).post("/evidence/variants", data={"q": "showed"})
    assert 'value="shewed"' in r.text and "Evidence (" not in r.text
    assert any(e["type"] == "model.invoked" and e["purpose"] == "spelling_variants" for e in repo.events.read_all())
    assert parse_variants("a, bb;bb\ncc", exclude="cc") == ["bb"]


def test_bundle_for_sharing_leaves_out_what_may_not_be_passed_on(repo, tmp_path):
    repo.ingest_text("SECRETWORDS here", source_id="closed")
    repo.ingest_text("OPENWORDS here", source_id="open", redistributable=True)
    out = export_corpus(repo.root, tmp_path / "out", shareable=True)
    everything = b"".join(p.read_bytes() for p in out.rglob("*") if p.is_file())
    assert b"SECRETWORDS" not in everything and b"OPENWORDS" in everything
    result = reconstruct_from_export(out)
    assert result["manifest_hash_ok"] and not result["checksum_errors"]


def test_downloads(repo, client):
    repo.ingest_text("a\x0cb Tokat", source_id="s", redistributable=False)
    archive = zipfile.ZipFile(io.BytesIO(client.get("/export/corpus.zip").content))
    assert "manifest.json" in archive.namelist()
    document = Document(io.BytesIO(client.get("/export/methods.docx").content))
    assert any("Corpus version" in p.text for p in document.paragraphs)
    assert "Methods statement" in client.get("/export/methods").text


def test_upload_records_whether_it_may_be_passed_on(repo, client):
    client.post("/ingest", data={"source_id": "s", "text": "t", "redistributable": "yes"})
    assert next(iter(repo.projection().items.values())).acquisition.redistributable is True


def test_bundle_for_sharing_also_blanks_what_was_written_about_a_withheld_source(repo, tmp_path):
    item, rep = repo.ingest_text("a closed source", source_id="closed")
    repo.add_assertion(subject_item_id=item, predicate="title", value="QUOTEVALUE", original_expression="QUOTEORIGINAL",
                       asserted_by="r", confidence="stated")
    repo.assess_claim(claim_id="c1", claim_text="QUOTECLAIM", supporting=[Locator(item, rep, 0, 8)])
    for kind, target in (("item", item), ("claim", "c1")):
        add_annotation(repo, target_type=kind, target_id=target, actor="r", text=f"QUOTENOTE{kind}")
    repo.assess_claim(claim_id="c2", claim_text="OWNCLAIM", supporting=[])
    out = export_corpus(repo.root, tmp_path / "out", shareable=True)
    everything = b"".join(p.read_bytes() for p in out.rglob("*") if p.is_file())
    assert b"QUOTE" not in everything and b"OWNCLAIM" in everything
    assert reconstruct_from_export(out)["manifest_hash_ok"]
