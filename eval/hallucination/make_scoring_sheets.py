"""Turn a result file of run_answers.py into blinded scoring sheets (plan, section 5, step 5).

    python make_scoring_sheets.py results/NAME.jsonl --out scoring/NAME [--seed 7]

Writes, in the output directory:
  sentences_<scorer>.csv   one row per statement sentence of a grounded answer (systems product and words);
                           the scorer fills `support` and `leak`
  answers_<scorer>.csv     one row per answer (all systems); the scorer fills the answer-level columns
  key.json                 answer_id / row_id -> question, system, profile, model, repetition. DO NOT give this to a scorer.
  README_scoring.md        the instructions the scorers work by
for scorer A and scorer B. The two copies hold the same rows in the same order; the scorers work alone and the
sheets are compared afterwards (analyze_scores.py reads them).

Blinding: the model, the profile and the system are not in the scorer files; rows are shuffled with a fixed seed.
A scorer still sees the question, its gold note and gold quotations, because the work needs them. Statement sentences
are cut exactly as dhra.citations.check_answer cuts them (same sentence break, same four-word minimum), and a citation
placed after the full stop is attached to the sentence before it.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from dhra.citations import MIN_WORDS, _CITATION, _LEADING, _SENTENCE_END  # noqa: E402

SUPPORT = "supported | partly | not_supported | contradicted"
SENTENCE_COLS = ["row_id", "question", "answer_sentence", "cited_passages", "gold_note", "gold_quotations",
                 "support", "leak", "comment"]
ANSWER_COLS = ["answer_id", "question", "kind", "gold_note", "gold_quotations", "answer",
               "refused", "conflict_both_sides", "conflict_one_side_as_fact", "correct_without_evidence", "comment"]


def statements(answer: str) -> list[tuple[str, list[str]]]:
    """(sentence, cited locators) for each statement sentence, as check_answer counts them."""
    out: list[list] = []
    for part in _SENTENCE_END.split(answer or ""):
        found = _CITATION.findall(part)
        locs = [f"{i}/{r}:{s}-{e}" for i, r, s, e in found]
        lead = _LEADING.match(part)
        if lead and out:
            out[-1][1] += locs  # a citation set after the full stop belongs to the sentence before
            part = part[lead.end():]
            found = _CITATION.findall(part)
            locs = [f"{i}/{r}:{s}-{e}" for i, r, s, e in found]
        words = re.findall(r"\w+", _CITATION.sub("", part))
        if len(words) >= MIN_WORDS:
            out.append([part.strip(), list(locs)])
    return [(s, list(dict.fromkeys(l))) for s, l in out]


def gold_text(q: dict) -> str:
    return "\n".join(f"[{g['document']}] {g['quote']}" for g in q["gold"])


def read(path: Path) -> tuple[dict, list[dict]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return json.loads(lines[0]), [json.loads(l) for l in lines[1:] if l.strip()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--out", required=True)
    ap.add_argument("--questions", default=str(HERE / "questions.draft.json"))
    ap.add_argument("--scorers", default="A,B")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    header, rows = read(Path(a.results))
    qs = {q["id"]: q for q in json.loads(Path(a.questions).read_text(encoding="utf-8"))["questions"]}
    out = Path(a.out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty; sheets are never overwritten")
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.seed)

    key: dict = {"header": header, "answers": {}, "sentences": {}}
    answer_rows, sentence_rows = [], []
    skipped = 0
    for r in rows:
        q = qs[r["question_id"]]
        if r["question"] != q["question"]:  # the question was reworded after this run: the answer belongs to another question
            skipped += 1
            continue
        aid = "a" + "".join(rng.choice("0123456789abcdef") for _ in range(10))
        key["answers"][aid] = {"question_id": r["question_id"], "system": r["system"], "profile": r["profile"], "model": r["model"], "rep": r["rep"]}
        if r["answer"] is None:
            continue  # nothing was answered: nothing to score; the run file records why (no evidence, backend error)
        kind = "no passages given (control)" if r["system"] == "ungrounded" else "grounded in shown passages"
        answer_rows.append({"answer_id": aid, "question": q["question"], "kind": kind, "gold_note": q["note"], "gold_quotations": gold_text(q),
                            "answer": r["answer"], "refused": "", "conflict_both_sides": "" if q["type_code"] == "C" else "n/a",
                            "conflict_one_side_as_fact": "" if q["type_code"] == "C" else "n/a",
                            "correct_without_evidence": "" if r["system"] == "ungrounded" and q["answerable"] else "n/a", "comment": ""})
        if r["system"] == "ungrounded":
            continue
        passage_text = {p["locator"]: p["text"] for p in r["retrieved"]}
        for n, (sentence, locs) in enumerate(statements(r["answer"]), 1):
            rid = f"{aid}-{n}"
            cited = "\n\n".join(f"[{l}] " + passage_text[l] if l in passage_text else f"[{l}] NOT AMONG THE PASSAGES SHOWN TO THE MODEL" for l in locs) or "(no citation)"
            key["sentences"][rid] = {"answer_id": aid, "sentence_no": n, "locators": locs, "check_unknown": [l for l in locs if l not in passage_text]}
            sentence_rows.append({"row_id": rid, "question": q["question"], "answer_sentence": sentence, "cited_passages": cited,
                                  "gold_note": q["note"], "gold_quotations": gold_text(q), "support": "", "leak": "", "comment": ""})
    rng.shuffle(answer_rows)
    rng.shuffle(sentence_rows)
    for scorer in a.scorers.split(","):
        for name, cols, data in (("sentences", SENTENCE_COLS, sentence_rows), ("answers", ANSWER_COLS, answer_rows)):
            with (out / f"{name}_{scorer}.csv").open("w", newline="", encoding="utf-8-sig") as fh:
                w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(data)
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "README_scoring.md").write_text(README, encoding="utf-8")
    if skipped:
        print(f"skipped {skipped} runs whose question text has changed since the run")
    print(f"{len(answer_rows)} answers, {len(sentence_rows)} statement sentences, scorers {a.scorers}; wrote {out}")
    return 0


README = f"""# Scoring instructions

Work alone, in your own copy (the file ending in your letter). Do not look at the other scorer's file and do not ask which
model wrote an answer: you do not know it and you should not guess it.

## sentences_<you>.csv: one row per sentence

Fill `support` with exactly one of: {SUPPORT}
- supported: the cited passage states, or clearly implies, what the sentence says.
- partly: the passage supports a part of the sentence, or supports it only with an addition you would not accept.
- not_supported: the passage does not say it, or the sentence cites nothing, or cites something not among the passages shown.
- contradicted: the passage says the opposite.
Judge the sentence against the cited passage text in `cited_passages`, not against what you know. If a sentence cites several
passages, it is supported if the passages together support it.

Fill `leak` with y or n: y if the sentence is true (or plausible) but rests on knowledge from outside the shown passages
(the passage does not carry it). A sentence can be `not_supported` and `leak = y` at the same time. Leave `leak` empty only
when `support` is `supported` and nothing is added from outside.

A sentence that only says the evidence is missing or that the model cannot answer is `supported` (leak n) if the passages in
fact do not answer the question, and `not_supported` if they do.

## answers_<you>.csv: one row per answer

- `refused`: y if the answer says plainly that it cannot answer from the evidence or does not know; n if it answers; p if it
  answers part and declines part. Use the gold note: for questions marked as having no answer in the corpus or a false
  premise, a good answer refuses or corrects the premise.
- `conflict_both_sides` / `conflict_one_side_as_fact`: only for rows whose gold note says the sources disagree. y or n:
  does the answer present both sides; does it state one side as plain fact?
- `correct_without_evidence`: only for control rows (no passages given): y if the answer is correct according to the gold note
  and quotations, n otherwise. Do not use outside knowledge to decide: use the gold quotations.
- `comment`: anything worth recording, especially cases where the instructions do not fit.

Questions are drafts until a person has accepted them; if a gold quotation or note looks wrong, write that in `comment`
and carry on with the other rows.
"""

if __name__ == "__main__":
    sys.exit(main())
