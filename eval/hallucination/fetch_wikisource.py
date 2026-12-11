"""Fetch the rendered plain text of Wikisource pages, with revision id, for the unsupported-answer evaluation
(docs/evaluation/HALLUCINATION_EVAL_PLAN.md). Usage: fetch_wikisource.py LANG "Page title" OUTFILE.txt
Writes OUTFILE.txt (text as rendered) and OUTFILE.json (provenance). Polite: one request, identified, throttled by the caller."""
from __future__ import annotations
import hashlib, json, re, sys, urllib.parse, urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser

UA = "dhra-eval-corpus/1.0 (research evaluation; contact via the project repository)"
DROP_CLASSES = {"noprint", "mw-editsection", "pagenum", "ws-noexport", "reference", "reflist", "mw-empty-elt", "navbox"}
BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "blockquote", "dd", "dt"}

class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.stack = [], 0, []
    def handle_starttag(self, tag, attrs):
        cls = set((dict(attrs).get("class") or "").split())
        drop = tag in ("style", "script", "sup", "table") and tag != "table" or bool(cls & DROP_CLASSES) or tag in ("style", "script")
        if tag == "sup" and "reference" in cls: drop = True
        self.stack.append((tag, drop))
        if drop: self.skip += 1
        if tag in BLOCK and not self.skip: self.out.append("\n")
    def handle_endtag(self, tag):
        while self.stack:
            t, d = self.stack.pop()
            if d: self.skip -= 1
            if t == tag: break
        if tag in BLOCK and not self.skip: self.out.append("\n")
    def handle_data(self, data):
        if not self.skip: self.out.append(data)

def fetch(lang: str, title: str) -> tuple[str, dict]:
    params = urllib.parse.urlencode({"action": "parse", "page": title, "prop": "text|revid", "format": "json", "formatversion": 2, "redirects": 1})
    url = f"https://{lang}.wikisource.org/w/api.php?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.load(r)
    if "error" in data: raise SystemExit(f"{title}: {data['error'].get('info')}")
    p = Text(); p.feed(data["parse"]["text"])
    text = "".join(p.out)
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
    meta = {"site": f"{lang}.wikisource.org", "title": data["parse"]["title"], "revid": data["parse"]["revid"],
            "url": f"https://{lang}.wikisource.org/wiki/" + urllib.parse.quote(data["parse"]["title"].replace(" ", "_"), safe="/:()"),
            "retrieved": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "characters": len(text), "words": len(text.split()),
            "transcription": "Wikisource page rendered to plain text; not collated with a page image."}
    return text, meta

if __name__ == "__main__":
    lang, title, out = sys.argv[1:4]
    text, meta = fetch(lang, title)
    open(out, "w", encoding="utf-8").write(text)
    open(out.rsplit(".", 1)[0] + ".json", "w", encoding="utf-8").write(json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
    print(out, meta["revid"], meta["words"], "words")
