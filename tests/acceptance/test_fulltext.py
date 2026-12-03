"""Full text enters the corpus only by upload or from a verified open copy, after approval."""

import pytest
from fastapi.testclient import TestClient

from dhra.discovery import Record, fulltext, review
from dhra.discovery.saved import save
from dhra.discovery.search import Allowance
from dhra.permissions import ApprovalRequired
from dhra.rate_limit import RateLimiter
from dhra.repo import DHRARepo
from dhra.web.app import build_app

PDF = "https://repo.example.org/a.pdf"


@pytest.fixture
def repo(tmp_path):
    r = DHRARepo(tmp_path)
    r.record = Record.from_dict({"title": "On bridges", "authors": ["Kaya"], "doi": "10.1234/abc", "licence": "cc-by"})
    save(r, r.record, actor="r")
    return r


def web(pages):
    asked = []

    def get(url, limit):
        asked.append(url)
        return pages.get(url, (404, {}, b""))

    get.asked = asked
    return get


class NoWait(RateLimiter):
    def check(self, source):
        return None


@pytest.mark.parametrize("pages, problem", [
    ({"https://repo.example.org/robots.txt": (200, {}, b"User-agent: *\nDisallow: /")}, "robots"),
    ({"https://repo.example.org/robots.txt": (503, {}, b"")}, "robots"),
    ({PDF: (403, {}, b"")}, "restricted"),
    ({PDF: (200, {}, b"<html>sign in")}, "not_pdf"),
    ({PDF: (302, {"location": "http://repo.example.org/a.pdf"}, b"")}, "robots"),
])
def test_refusals(pages, problem):
    get = web(pages)
    with pytest.raises(fulltext.FullTextError) as caught:
        fulltext.download(PDF, 1000, get=get, limiter=NoWait())
    assert str(caught.value) in (problem, "refused")


def test_redirects_are_followed_and_checked_again():
    get = web({PDF: (302, {"location": "https://cdn.example.net/x.pdf"}, b""),
               "https://cdn.example.net/x.pdf": (200, {}, b"%PDF-1.4 x")})
    assert fulltext.download(PDF, 1000, get=get, limiter=NoWait()) == (b"%PDF-1.4 x", "https://cdn.example.net/x.pdf")
    assert "https://cdn.example.net/robots.txt" in get.asked


@pytest.mark.parametrize("url", ["http://repo.example.org/a.pdf", "https://127.0.0.1/a.pdf", "https://u:p@example.org/a.pdf"])
def test_only_public_https_is_ever_contacted(url):
    with pytest.raises(fulltext.FullTextError):
        fulltext._get(url, 10)


def test_nothing_is_downloaded_without_approval(repo):
    get = web({PDF: (200, {}, b"%PDF-1.4")})
    with pytest.raises(ApprovalRequired):
        fulltext.acquire(repo, repo.record, fulltext.OpenCopy(PDF, "cc-by"), max_bytes=100, actor="r", get=get, limiter=NoWait())
    assert not get.asked


def test_only_the_address_openalex_names_is_offered(repo):
    class S:
        def __init__(self, best):
            self.best = best

        def get(self, url, **kw):
            best = self.best

            class R:
                status_code = 200

                def json(self):
                    return {"results": [{"best_oa_location": best}]}
            return R()

    kw = dict(allowance=Allowance(), limiter=NoWait())
    assert fulltext.find_open_copy(repo, repo.record, session=S({"is_oa": True, "pdf_url": PDF, "license": "cc-by"}), **kw).url == PDF
    class Other(S):
        def get(self, url, **kw):
            class R:
                status_code = 200

                def json(self):
                    return {"results": [{"best_oa_location": {"is_oa": True, "pdf_url": None},
                                         "locations": [{"is_oa": False, "pdf_url": "https://x.org/closed"}, {"is_oa": True, "pdf_url": PDF}]}]}
            return R()

    assert fulltext.find_open_copy(repo, repo.record, session=Other({}), **kw) == fulltext.OpenCopy(PDF, "")
    for best in ({"is_oa": False, "pdf_url": PDF}, {"is_oa": True, "pdf_url": None}, {"is_oa": True, "pdf_url": "http://x.org/a"}):
        with pytest.raises(fulltext.FullTextError, match="none"):
            fulltext.find_open_copy(repo, repo.record, session=S(best), **kw)


def test_uploaded_copy_is_linked_and_supports_full_text_notes(repo):
    client = TestClient(build_app(repo))
    rid = repo.record.record_id
    reply = client.post("/review/attach", data={"record_id": rid, "access_basis": "licensed"},
                        files={"file": ("a.txt", b"The bridge was repaired.")}, follow_redirects=False)
    assert reply.status_code == 303
    item_id = reply.headers["location"].rsplit("/", 1)[1]
    assert fulltext.linked(repo) == {rid: [item_id]}
    item = repo.projection().items[item_id]
    assert f"literature:{rid}" in repo.events.path.read_text() and item
    assert item_id in client.get("/review").text
    assert client.post("/review/attach", data={"record_id": "nope"}, files={"file": ("a.txt", b"x")}).status_code == 404
    assert client.post("/review/attach", data={"record_id": rid}, files={"file": ("a.exe", b"x")}).status_code == 400
    from dhra.erasure import erase_item

    erase_item(repo, item_id=item_id, actor="r")
    assert fulltext.linked(repo) == {}
