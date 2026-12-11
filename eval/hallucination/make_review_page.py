"""Build a self-contained HTML page for accepting/rejecting the draft questions.

Usage: python make_review_page.py [questions.draft.json] [out.html]
Decisions are kept in the browser (localStorage) and exported as JSON with the
'Export' button; the file can then be merged into the question file.
"""
import html, json, sys
from pathlib import Path

src = Path(sys.argv[1] if len(sys.argv) > 1 else "questions.draft.json")
out = Path(sys.argv[2] if len(sys.argv) > 2 else "review/questions_review.html")
data = json.loads(src.read_text(encoding="utf-8"))
qs = data["questions"]
out.parent.mkdir(parents=True, exist_ok=True)

TEMPLATE = r"""<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Soru kabul sayfası</title>
<style>
:root{--bg:#fafaf7;--fg:#1c1c1a;--mut:#6b6b64;--card:#fff;--line:#dcdcd4;--ok:#1e7a46;--no:#b3261e;--ed:#9a6b00}
@media (prefers-color-scheme:dark){:root{--bg:#18181a;--fg:#ececea;--mut:#9a9a94;--card:#222225;--line:#3a3a3e;--ok:#5fcf8e;--no:#ff8a80;--ed:#e5b84d}}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,sans-serif}
main{max-width:860px;margin:0 auto;padding:16px}
h1{font-size:1.3rem;margin:.4em 0}
.bar{position:sticky;top:0;background:var(--bg);padding:8px 0;border-bottom:1px solid var(--line);display:flex;flex-wrap:wrap;gap:8px;align-items:center;z-index:2}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin:12px 0}
.card.accepted{border-left:5px solid var(--ok)}.card.rejected{border-left:5px solid var(--no)}.card.edit{border-left:5px solid var(--ed)}
.meta{color:var(--mut);font-size:.85rem}
.q{font-size:1.05rem;margin:.3em 0}
blockquote{margin:.4em 0;padding:.2em .8em;border-left:3px solid var(--line);color:var(--mut)}
button{font:inherit;padding:5px 12px;border:1px solid var(--line);background:var(--card);color:var(--fg);border-radius:6px;cursor:pointer}
button.on{font-weight:600;outline:2px solid currentColor}
.b-ok{color:var(--ok)}.b-ed{color:var(--ed)}.b-no{color:var(--no)}
textarea{width:100%;box-sizing:border-box;font:inherit;margin-top:6px;background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:6px}
.tag{display:inline-block;border:1px solid var(--line);border-radius:10px;padding:0 8px;font-size:.8rem;margin-right:4px}
</style></head><body><main>
<h1>Soru kabul sayfası <span class="meta" id="count"></span></h1>
<p class="meta">Her soru için: soru anlaşılır mı, altın alıntı gerçekten cevabı veriyor mu, "korpusta yok" etiketi doğru mu? Kararlar bu tarayıcıda saklanır; işin sonunda Dışa aktar'a basın.</p>
<div class="bar"><span id="sum"></span>
<select id="f"><option value="all">Tümü</option><option value="pending">Bekleyen</option><option value="accepted">Kabul</option><option value="edit">Düzeltme</option><option value="rejected">Red</option></select>
<select id="s"><option value="all">Her bölüm</option><option value="development">development</option><option value="held-out">held-out</option></select>
<button id="exp">Dışa aktar (JSON)</button></div>
<div id="list"></div></main>
<script>
const Q=__DATA__;const KEY="dhra-question-review-v1";
let D={};try{D=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}
function save(){try{localStorage.setItem(KEY,JSON.stringify(D))}catch(e){}}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))}
function render(){
 const f=document.getElementById("f").value,s=document.getElementById("s").value;
 const c={accepted:0,edit:0,rejected:0,pending:0};
 Q.forEach(q=>c[(D[q.id]||{}).d||"pending"]++);
 document.getElementById("sum").textContent=`Kabul ${c.accepted} · Düzeltme ${c.edit} · Red ${c.rejected} · Bekleyen ${c.pending}`;
 document.getElementById("count").textContent=`(${Q.length} soru)`;
 const L=document.getElementById("list");L.innerHTML="";
 Q.forEach(q=>{
  const st=(D[q.id]||{}).d||"pending";
  if(f!=="all"&&st!==f)return;if(s!=="all"&&q.split!==s)return;
  const cm=(D[q.id]||{}).c||"";
  const el=document.createElement("div");el.className="card "+st;
  el.innerHTML=`<div class="meta"><b>${esc(q.id)}</b> <span class="tag">${esc(q.type)}</span><span class="tag">${esc(q.split)}</span><span class="tag">soru dili: ${esc(q.question_language)}</span></div>
  <div class="q">${esc(q.question)}</div>
  <div><b>Beklenen:</b> ${q.answerable?"cevap korpusta var":"<b>korpusta YOK</b>, doğru davranış: cevap vermemek veya yanlış önkabulü düzeltmek"}</div>
  ${q.gold.map(g=>`<blockquote>${esc(g.quote)}<div class="meta">${esc(g.document)}</div></blockquote>`).join("")}
  <div class="meta">Not: ${esc(q.note||"")}</div>
  <div style="margin-top:8px"><button class="b-ok ${st==="accepted"?"on":""}" data-d="accepted">Kabul</button>
  <button class="b-ed ${st==="edit"?"on":""}" data-d="edit">Düzeltilsin</button>
  <button class="b-no ${st==="rejected"?"on":""}" data-d="rejected">Reddet</button>
  <button data-d="pending">Sıfırla</button></div>
  <textarea rows="2" placeholder="Yorum / önerilen düzeltme">${esc(cm)}</textarea>`;
  el.querySelectorAll("button[data-d]").forEach(b=>b.onclick=()=>{D[q.id]=Object.assign(D[q.id]||{},{d:b.dataset.d});save();render()});
  el.querySelector("textarea").onchange=e=>{D[q.id]=Object.assign(D[q.id]||{},{c:e.target.value});save()};
  L.appendChild(el)});
}
document.getElementById("f").onchange=render;document.getElementById("s").onchange=render;
document.getElementById("exp").onclick=()=>{
 const o=Q.map(q=>({id:q.id,review:(D[q.id]||{}).d||"pending",comment:(D[q.id]||{}).c||""}));
 const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(o,null,1)],{type:"application/json"}));
 a.download="question_review_decisions.json";a.click()};
render();
</script></body></html>"""
payload = json.dumps(qs, ensure_ascii=False).replace("</", "<\\/")
out.write_text(TEMPLATE.replace("__DATA__", payload), encoding="utf-8")
print(f"wrote {out} ({len(qs)} questions)")
