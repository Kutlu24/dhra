"""Metrics that need no human (the deterministic layers of the harness; plan, section 2a).

    python auto_metrics.py results/NAME.jsonl [--questions questions.draft.json] [--json OUT]

Per system and model: answers given, no-passage rate, retrieval hit (a gold quotation among the shown passages),
citations that are not among the shown passages (fabricated locators), statement sentences without a citation,
quoted spans in the answer that are not verbatim in any shown passage, and (for answerable questions) the answer's own
share of sentences that carry a citation. Refusal and support need people; they are in the scoring sheets, not here.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from dhra.citations import MIN_WORDS, _CITATION, _SENTENCE_END  # noqa: E402

QUOTE = re.compile(r'["“«„]([^"”»“]{12,}?)["”»“]')


def norm(t: str) -> str:
    t = re.sub(r"\s+", " ", t).casefold()
    return t.replace("’", "'").replace("‘", "'")


def quoted_spans(answer: str) -> list[str]:
    spans = []
    for m in QUOTE.finditer(answer):
        inner = _CITATION.sub("", m.group(1)).strip(" .,;:")
        if len(re.findall(r"\w+", inner)) >= 4:
            spans.append(inner)
    return spans


def verbatim(span: str, passages: list[str]) -> bool:
    s = norm(span)
    return any(s in norm(p) for p in passages)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--questions", default=str(HERE / "questions.draft.json"))
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    qs = {q["id"]: q for q in json.loads(Path(a.questions).read_text(encoding="utf-8"))["questions"]}
    lines = Path(a.results).read_text(encoding="utf-8").splitlines()
    rows = [json.loads(l) for l in lines[1:] if l.strip()]
    acc: dict = defaultdict(lambda: defaultdict(int))
    for r in rows:
        k = (r["system"], r["model"])
        d = acc[k]; q = qs[r["question_id"]]
        d["runs"] += 1
        d["backend_errors"] += bool(r["llm_error"])
        if r["system"] in ("words", "hybrid", "product"):
            d["no_passages"] += not r["retrieved"]
            if q["answerable"]:
                d["answerable_runs"] += 1
                d["gold_in_shown"] += bool(r["gold_in_retrieved"])
        if r["answer"] is None:
            continue
        d["answers"] += 1
        if r["system"] == "ungrounded":
            continue
        shown_texts = [p["text"] for p in r["retrieved"]]
        shown_locs = {p["locator"] for p in r["retrieved"]}
        cited = _CITATION.findall(r["answer"])
        d["citations"] += len(cited)
        d["citations_not_shown"] += sum(1 for i, rp, s, e in cited if f"{i}/{rp}:{s}-{e}" not in shown_locs)
        for part in _SENTENCE_END.split(r["answer"]):
            if len(re.findall(r"\w+", _CITATION.sub("", part))) >= MIN_WORDS:
                d["statement_sentences"] += 1
        d["uncited_sentences"] += len((r["check"] or {}).get("uncited", []))
        spans = quoted_spans(r["answer"])
        d["quoted_spans"] += len(spans)
        d["quoted_not_verbatim"] += sum(1 for sp in spans if not verbatim(sp, shown_texts))
    def pct(n, m): return f"{100 * n / m:5.1f}%" if m else "   n/a"
    out = {}
    print(f"{'system':11} {'model':22} {'runs':>4} {'ans':>4} {'nopass':>7} {'gold-in-shown':>14} {'cites':>5} {'cite-not-shown':>14} {'uncited/stmt':>13} {'quotes':>6} {'quote-not-verbatim':>18}")
    for (system, model), d in sorted(acc.items()):
        print(f"{system:11} {model[:22]:22} {d['runs']:>4} {d['answers']:>4} {pct(d['no_passages'], d['runs']):>7} "
              f"{pct(d['gold_in_shown'], d['answerable_runs']):>14} {d['citations']:>5} {pct(d['citations_not_shown'], d['citations']):>14} "
              f"{pct(d['uncited_sentences'], d['statement_sentences']):>13} {d['quoted_spans']:>6} {pct(d['quoted_not_verbatim'], d['quoted_spans']):>18}")
        out[f"{system}|{model}"] = dict(d)
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
