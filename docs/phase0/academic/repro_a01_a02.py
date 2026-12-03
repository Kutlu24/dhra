# Phase 0 reproduction of findings A-02 (1) and A-01 (2), temp stores only. Run: PYTHONPATH=src python <this file>
import tempfile
from dhra.repo import DHRARepo
from dhra.models import Locator

def add(repo, text):
    item, rep = repo.ingest_text(text, source_id="synthetic")
    return Locator(item_id=item, rep_id=rep, start=0, end=len(text))

repo = DHRARepo(tempfile.mkdtemp())
en = add(repo, "The governor of Tokat reported on the third of May that the grain store had burned during the night.")
de = add(repo, "Am dritten Mai meldete der Statthalter von Tokat, der Getreidespeicher sei in der Nacht niedergebrannt.")
a, _, v = repo.assess_claim_with_independence(claim_id="c1", claim_text="The grain store burned.", supporting=[en, de])
print("1) translation pair:", [x.verdict.value for x in v], "->", a.status.value)

repo = DHRARepo(tempfile.mkdtemp())
from fastapi.testclient import TestClient
from dhra.web.app import build_app
a1 = add(repo, "Alpha witness says the bridge collapsed in spring after heavy rain.")
b1 = add(repo, "A quite different traveller noted a fallen crossing near the old mill.")
c1 = add(repo, "The bridge stood intact all summer, according to the toll clerk.")
client = TestClient(build_app(repo))
line = lambda l: f"{l.item_id},{l.rep_id},{l.start},{l.end}"
r = client.post("/claims/assess", data={"claim_id": "c2", "claim_text": "The bridge collapsed.", "supporting": line(a1)+"\n"+line(b1),
    "contradicting": line(c1), "run_independence": "true"}, follow_redirects=False)
s = repo.get_claim_assessment("c2")
print("2) web form with contradicting + independence:", r.status_code, s.status.value if s else None, "contradicting stored:", len(s.contradicting) if s else None)
