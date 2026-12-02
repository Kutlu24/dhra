"""Search by meaning, bulk import and the operator's view. No network."""

from __future__ import annotations

import io
import json
import zipfile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from dhra.erasure import erase_item
from dhra.transcribe import TeiTranscriber
from dhra.importers import ImportRefused, PageXmlTranscriber, import_iiif, import_zip
from dhra.repo import DHRARepo
from dhra.semantic import EmbedConfig, Embedder, chunks, search_by_meaning
from dhra.web.app import build_app
from dhra.web.limits import Limits


class Meaning(Embedder):
    """Two "meanings": bridges and bread."""

    def __init__(self):
        super().__init__(EmbedConfig("https://e.example/v1", "toy", "k"))
        self.seen = []

    def embed(self, texts):
        self.seen.append(list(texts))
        return np.array([[1.0, 0.0] if ("bridge" in t or "köprü" in t) else [0.0, 1.0] for t in texts], dtype=np.float32)


def png():
    out = io.BytesIO()
    Image.new("RGB", (10, 10), "white").save(out, "PNG")
    return out.getvalue()


PAGE = b"""<PcGts xmlns="http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"><Metadata><Creator>kraken</Creator></Metadata>
<Page><ReadingOrder><OrderedGroup><RegionRefIndexed index="0" regionRef="b"/><RegionRefIndexed index="1" regionRef="a"/></OrderedGroup></ReadingOrder>
<TextRegion id="a"><TextLine><TextEquiv><Unicode>second</Unicode></TextEquiv></TextLine></TextRegion>
<TextRegion id="b"><TextLine><Word><TextEquiv><Unicode>not this</Unicode></TextEquiv></Word><TextEquiv><Unicode>first</Unicode></TextEquiv></TextLine></TextRegion></Page></PcGts>"""


def archive(**files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in files.items():
            z.writestr(name.replace("_", "."), data)
    return out.getvalue()


def test_meaning_search_ranks_candidates_with_exact_locators(tmp_path):
    repo = DHRARepo(tmp_path)
    repo.ingest_text("fresh bread today", source_id="a")
    item, rep = repo.ingest_text("Tokat köprü tamir edildi", source_id="b")
    model = Meaning()
    result = search_by_meaning(repo, model, "bridge")
    top = result.passages[0]
    assert top.locator.item_id == item and repo.resolve(top.locator).text == top.text and "candidate" in top.rationale
    model.seen.clear()
    search_by_meaning(repo, model, "bridge")
    assert model.seen == [["bridge"]]  # the corpus was not embedded again
    erase_item(repo, item_id=item, actor="a")
    assert not (repo.root / "index" / "vectors.db").exists() and not (repo.root / "index" / "fts.db").exists()


def test_chunks_cover_the_text():
    text = "word " * 1000
    spans = chunks(text)
    assert spans[0][0] == 0 and spans[-1][1] == len(text) and all(b[0] < a[1] for a, b in zip(spans, spans[1:]))
    assert chunks("x" * 5000)[-1][1] == 5000 and chunks("   ") == []


def test_zip_import_pairs_page_xml_with_its_image(tmp_path):
    repo = DHRARepo(tmp_path)
    data = archive(**{"p1_png": png(), "p1_xml": PAGE, "n_txt": "hello", "bad_pdf": "nope", "x_exe": "x"})
    report = import_zip(repo, data, source_id="s", access_basis="unknown")
    assert len(report.added) == 2 and report.paired == ["p1.xml"] and {n for n, _ in report.skipped} == {"bad.pdf", "x.exe"}
    texts = [r.text for r in repo.projection().representations.values()]
    assert "first\n\nsecond" in texts


def test_zip_that_is_not_one(tmp_path):
    with pytest.raises(ImportRefused):
        import_zip(DHRARepo(tmp_path), b"nope", source_id="s", access_basis="unknown")


@pytest.mark.parametrize("manifest", [
    {"label": {"en": ["Book"]}, "rights": "http://creativecommons.org/publicdomain/mark/1.0/",
     "items": [{"id": "c1", "label": {"none": ["1r"]}, "items": [{"items": [{"body": {"id": "https://img.example/1.png"}}]}]}]},
    {"label": "Book", "sequences": [{"canvases": [{"@id": "c1", "label": "1r", "images": [{"resource": {
        "@id": "https://img.example/full.png", "service": {"@id": "https://img.example/iiif/1"}}}]}]}]},
])
def test_iiif_manifests_of_both_versions(tmp_path, manifest):
    asked = []

    def fetch(url, label, **kw):
        asked.append(url)
        return json.dumps(manifest).encode() if len(asked) == 1 else png()

    repo = DHRARepo(tmp_path)
    report = import_iiif(repo, "https://lib.example/manifest.json", pages=lambda n: [1], access_basis="public_domain", fetch=fetch)
    assert len(report.added) == 1 and next(iter(repo.projection().items.values())).acquisition.source_id == "Book"
    assert asked[1] in ("https://img.example/1.png", "https://img.example/iiif/1/full/!2400,2400/0/default.jpg")


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://127.0.0.1/m.json", "http://10.0.0.1/m"])
def test_iiif_only_from_public_addresses(tmp_path, url):
    with pytest.raises(ImportRefused):
        import_iiif(DHRARepo(tmp_path), url, pages=lambda n: [1], access_basis="unknown")


def test_admin_page_only_for_listed_accounts(tmp_path, monkeypatch):
    app = build_app(DHRARepo(tmp_path / "shared"), accounts_dir=tmp_path / "accounts", limits=Limits(free_disk_mb=0))
    c = TestClient(app, base_url="https://testserver", follow_redirects=False)
    c.post("/signup", data={"username": "anna", "password": "password-123", "password_confirm": "password-123"})
    monkeypatch.setenv("DHRA_ADMINS", "anna")  # a name alone must not be enough
    assert c.get("/admin").status_code == 404
    user_id = next((tmp_path / "accounts" / "users").iterdir()).name
    monkeypatch.setenv("DHRA_ADMINS", user_id)
    assert "anna" in c.get("/admin").text
    assert TestClient(app).get("/admin").status_code == 404


def test_new_pages_render(tmp_path):
    c = TestClient(build_app(DHRARepo(tmp_path)))
    for path in ("/import", "/meaning", "/jobs", "/connections"):
        assert c.get(path).status_code == 200
    r = c.post("/import/zip", data={"source_id": "s", "access_basis": "unknown"}, files={"file": ("a.zip", archive(a_txt="t"))})
    assert "1 sources added" in r.text


@pytest.mark.parametrize("data", [
    b'<!DOCTYPE PcGts [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;">]><PcGts>&b;</PcGts>',
    b'<!DOCTYPE PcGts [<!ENTITY x SYSTEM "file:///etc/passwd">]><PcGts>&x;</PcGts>',
])
def test_xml_with_entity_declarations_is_refused(tmp_path, data):
    with pytest.raises(ValueError):
        PageXmlTranscriber().transcribe(data)
    with pytest.raises(ValueError):
        TeiTranscriber().transcribe(data)
    repo = DHRARepo(tmp_path)
    report = import_zip(repo, archive(x_xml=data), source_id="s", access_basis="unknown")
    assert not report.added and not repo.projection().items
