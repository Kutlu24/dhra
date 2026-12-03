"""The compliance assistant page. No network."""

from __future__ import annotations

import requests
from fastapi.testclient import TestClient

from dhra.repo import DHRARepo
from dhra.web.app import build_app


class Reply:
    status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return {"answer": "<script>x</script> Art. 24", "model_used": "gpustack:qwen",
                "sources": [{"label": "Art. 24", "source_url": "javascript:alert(1)", "excerpt": "text"},
                            {"label": "Art. 25", "source_url": "https://www.fedlex.admin.ch/x", "excerpt": "more"}]}


def test_without_a_service_there_is_no_page(tmp_path, monkeypatch):
    monkeypatch.delenv("DHRA_COMPLIANCE_URL", raising=False)
    c = TestClient(build_app(DHRARepo(tmp_path)))
    assert c.get("/compliance").status_code == 404 and 'href="/compliance"' not in c.get("/").text


def test_answers_are_shown_escaped_with_safe_links_only(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_SINGLE_USER", "1")
    monkeypatch.setenv("DHRA_COMPLIANCE_URL", "http://dsg-compliance:8000/")
    asked = []
    monkeypatch.setattr(requests.Session, "post", lambda self, url, **kw: asked.append((url, kw["json"])) or Reply())
    repo = DHRARepo(tmp_path)
    c = TestClient(build_app(repo))
    assert 'href="/compliance"' in c.get("/").text
    page = c.post("/compliance", data={"question": "When must a breach be reported?", "domain": "dsg"}).text
    assert asked[0][0] == "http://dsg-compliance:8000/ask" and asked[0][1]["lang"] == "en"
    assert "&lt;script&gt;" in page and "javascript:alert" not in page and "fedlex.admin.ch/x" in page and "gpustack:qwen" in page
    assert "When must a breach" not in repo.events.path.read_text()  # the question itself is not logged
    assert c.post("/compliance", data={"question": "x", "domain": "dsg"}).status_code == 400
    assert c.post("/compliance", data={"question": "abc", "domain": "other"}).status_code == 400


def test_an_unreachable_service_is_said_plainly(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_SINGLE_USER", "1")
    monkeypatch.setenv("DHRA_COMPLIANCE_URL", "http://dsg-compliance:8000")

    def down(self, url, **kw):
        raise requests.exceptions.ConnectionError("secret-internal-host")

    monkeypatch.setattr(requests.Session, "post", down)
    r = TestClient(build_app(DHRARepo(tmp_path))).post("/compliance", data={"question": "abc", "domain": "dsa"})
    assert r.status_code == 502 and "did not answer" in r.text and "secret-internal-host" not in r.text


def test_visitors_of_a_shared_server_are_not_answered(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_COMPLIANCE_URL", "http://dsg-compliance:8000")
    asked = []
    monkeypatch.setattr(requests.Session, "post", lambda self, url, **kw: asked.append(url) or Reply())
    c = TestClient(build_app(DHRARepo(tmp_path / "s"), accounts_dir=tmp_path / "a", session_secret="s" * 40))
    assert c.post("/compliance", data={"question": "abc", "domain": "dsg"}).status_code == 403 and not asked
