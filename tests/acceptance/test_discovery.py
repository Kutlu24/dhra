"""Literature discovery: no provider unless named, no key, honest partial results."""

import json

import pytest
from fastapi.testclient import TestClient

from dhra.discovery import PROVIDERS, Record, deduplicate, enabled_providers, search
from dhra.discovery.export import to_bibtex, to_csv, to_ris
from dhra.discovery.search import Allowance
from dhra.methods_export import build_methods_statement
from dhra.rate_limit import RateLimiter
from dhra.repo import DHRARepo
from dhra.web.app import build_app

CROSSREF = {"message": {"items": [{"title": ["The <i>Bridge</i> at Tokat"], "DOI": "10.1234/ABC", "type": "journal-article",
            "author": [{"given": "Ada", "family": "Kaya"}], "issued": {"date-parts": [[1999]]}, "URL": "https://doi.org/10.1234/abc"},
            {"title": []}]}}
OPENALEX = {"results": [{"id": "https://openalex.org/W1", "title": "The Bridge at Tokat", "doi": "https://doi.org/10.1234/abc",
             "type": "article", "publication_year": 1999, "language": "en", "open_access": {"is_oa": True},
             "primary_location": {"landing_page_url": "javascript:alert(1)"}}]}
DATACITE = {"data": [{"attributes": {"doi": "10.5/x", "titles": [{"title": "Survey data"}], "creators": [{"name": "Kaya, Ada"}],
             "publicationYear": 2001, "types": {"resourceTypeGeneral": "Dataset"}}}]}
ANSWERS = {"api.crossref.org": CROSSREF, "api.openalex.org": OPENALEX, "api.datacite.org": DATACITE}


class Resp:
    def __init__(self, status, data):
        self.status_code, self._data, self.content = status, data, b"{}"

    def json(self):
        return self._data


class Session:
    def __init__(self, failing=()):
        self.calls, self.failing = [], dict(failing)

    def get(self, url, *, params, headers, timeout, allow_redirects):
        host = url.split("/")[2]
        assert not allow_redirects and not any("key" in k.lower() for k in params) and "Authorization" not in headers
        self.calls.append(host)
        return Resp(self.failing.get(host, 200), ANSWERS[host])


def run(repo, session, **kw):
    return search(repo, kw.pop("query", "Tokat bridge"), providers=list(PROVIDERS.values()), session=session,
                  allowance=kw.pop("allowance", Allowance()), limiter=RateLimiter(), **kw)


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path)


def test_nothing_is_enabled_by_default_and_typos_are_loud():
    assert enabled_providers({}) == []
    assert [p.id for p in enabled_providers({"DHRA_DISCOVERY_PROVIDERS": "datacite, crossref"})] == ["datacite", "crossref"]
    with pytest.raises(ValueError):
        enabled_providers({"DHRA_DISCOVERY_PROVIDERS": "scopus"})


def test_results_are_merged_by_doi_and_queries_recorded(repo):
    result = run(repo, Session())
    assert not result.partial and [r.title for r in result.records] == ["The Bridge at Tokat", "Survey data"]
    merged = result.records[0]
    assert [p for p, _ in merged.providers] == ["crossref", "openalex"] and merged.open_access is True
    assert merged.url == "https://doi.org/10.1234/abc"
    assert len(build_methods_statement(repo.events).external_searches) == 3


def test_failures_and_exhausted_allowance_make_results_partial(repo):
    allowance, session = Allowance(), Session({"api.openalex.org": 429, "api.datacite.org": 500})
    result = run(repo, session, allowance=allowance)
    assert result.partial and {o.problem for o in result.outcomes if not o.ok} == {"quota", "failed"}
    run(repo, session, allowance=allowance)
    assert session.calls.count("api.openalex.org") == 1  # stopped for the day


def test_filters_keep_what_is_unknown(repo):
    assert [r.title for r in run(repo, Session(), year_from=2000).records] == ["Survey data"]


def test_editions_and_translations_stay_apart():
    base = {"title": "History", "authors": ["Kaya, Ada"], "year": 1990, "type": "book"}
    same = deduplicate([Record.from_dict(base), Record.from_dict({**base, "authors": ["Ada Kaya"]})])
    assert len(same) == 1
    for other in ({"isbn": ["2"]}, {"language": "tr"}, {"year": 1991}, {"doi": "10.1000/other"}):
        a = Record.from_dict({**base, "isbn": ["1"], "language": "de", "doi": "10.1000/first"})
        assert len(deduplicate([a, Record.from_dict({**base, "isbn": ["1"], "language": "de", **other})])) == 2, other


def test_exports_neutralise_hostile_text():
    record = Record.from_dict({"title": "=1+1 }{ \\input{x}\nTY  - X", "authors": ["A"]})
    assert "\\textbackslash{}input" in to_bibtex([record])
    assert to_csv([record]).splitlines()[1].lstrip('"').startswith("'=")
    assert sum(line.startswith("TY  -") for line in to_ris([record]).splitlines()) == 1


def test_web_save_export_remove(repo, monkeypatch):
    client = TestClient(build_app(repo))
    assert "DHRA_DISCOVERY_PROVIDERS" in client.get("/discovery").text
    record = json.dumps({"title": "<script>x</script> Kept", "url": "javascript:alert(1)"})
    assert client.post("/discovery/save", data={"record": record}, follow_redirects=False).status_code == 303
    page = client.get("/discovery").text
    assert "Kept" in page and "javascript:alert" not in page and "<script>x" not in page
    assert "Kept" in client.get("/discovery/export.bib").text
    record_id = page.split('name="record_id" value="')[1].split('"')[0]
    client.post("/discovery/remove", data={"record_id": record_id})
    assert "Kept" not in client.get("/discovery/export.csv").text
    assert client.post("/discovery/save", data={"record": "[]"}).status_code == 400
