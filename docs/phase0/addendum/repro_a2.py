import tempfile
from dhra.repo import DHRARepo
from dhra.models import Locator, ExclusionReason
from dhra.independence import check_pair
r=DHRARepo(tempfile.mkdtemp())
texts=["The governor of Zubrovka signed the Treaty of Marwick on Tuesday.","Der Gouverneur unterzeichnete am Dienstag den Vertrag."]
locs=[]
for i,t in enumerate(texts):
    it,rep=r.ingest_text(t,source_id=f"s{i}",access_basis="public_domain")
    locs.append(Locator(item_id=it,rep_id=rep,start=0,end=len(t)))
print("A2-1 pair:",check_pair("a",texts[0],"b",texts[1],[]).verdict)
a,_,_=r.assess_claim_with_independence(claim_id="c1",claim_text="Treaty signed",supporting=locs)
print("A2-1 claim:",a.status)
r.assess_claim(claim_id="c2",claim_text="single",supporting=locs[:1])
r.exclude_item(item_id=locs[0].item_id,reason=list(ExclusionReason)[0],actor="x")
print("A2-6 after exclusion:",r.get_claim_assessment("c2").status,"flagged:",r.claims_needing_reassessment())
sh=check_pair("a","Reports reached us from Zubrovka that the harvest failed badly this autumn.","b","Reports reached us from Zubrovka that the mill burned during the night.",[])
print("A2-4:",sh.verdict,[s.detail[:60] for s in sh.signals])
from dhra.status import lint_e6_text
for s in ["Es gab keinen Vertrag.","Il n'y a pas eu de traité."]:
    lint_e6_text(s); print("A2-8 accepted:",s)
