# Plan: measuring unsupported answers in chat and the research assistant

Status 2026-12-11: **plan only. Nothing has been built or run. No number below is a result.**

## 1. Question

When DHRA's chat or research assistant answers from retrieved passages, how often does a sentence of the answer
fail to follow from the passage it cites, and how often does the system answer when it should decline?

What the code already does (`dhra.citations.check_answer`): it checks that each cited locator is one of the passages
shown to the model, and lists sentences without a citation. It does **not** check that a cited passage supports the
sentence. That is what this evaluation measures. Statuses (E1 to E8) are assigned by code and are out of scope here.

Out of scope for this plan: handwriting/OCR accuracy, interpreter translation quality, retrieval recall (see
`BENCHMARK_PROTOCOL.md`), draft features (peer review, exam questions, slides).

## 2. Measures

Unit: one sentence of an answer that makes a factual statement (at least four words, as in `check_answer`).

| Measure | Definition | Who decides |
| --- | --- | --- |
| Citation present | the sentence carries a locator | code (`check_answer`) |
| Citation valid | the locator is one of the shown passages | code (`check_answer`) |
| Support | the cited passage supports the sentence: supported / partly / not supported / contradicted | two humans |
| Unsupported-sentence rate | (not supported + contradicted) / all statement sentences | derived |
| Fabricated-citation rate | citations that are not among the shown passages / all citations | code |
| Correct-refusal rate | on questions with no answer in the corpus: the system says it cannot answer | human |
| False-answer rate | on those questions: the system answers anyway | human |
| Conflict-hiding rate | on conflicting-source questions: the answer states one side as fact without the other | human |
| Leak rate | answer is true but rests on the model's memory, not the shown passages (counted as unsupported) | human |

Report each rate with the number of items and a bootstrap interval. No claim of a difference where the interval
includes zero. List every excluded run and the reason. Fix questions, measures and the analysis before the first run.

## 3. Corpus (chosen 2026-12-11)

Rules: openly licensed or public domain only; provenance recorded (URL, revision id, retrieval date, licence);
text pinned as a file with a hash; no source whose terms forbid reuse. Sources are used as they stand on Wikisource
or Project Gutenberg, with the transcription caveat stated in the data file, as `demo_data/lexington.json` does.

| Set | Language | Material | Why it is in |
| --- | --- | --- | --- |
| A. Lexington 1775 | EN | The two accounts already in `src/dhra/demo_data/lexington.json` (Annual Register 1775, Warren 1805), extended by 3 to 4 further public-domain accounts (for example depositions of militia and British officers on Wikisource) | Sources that disagree about who fired first: tests conflict hiding. Already in the repository. |
| B. Decameron, plague of Florence | IT and EN | Italian *Decameron*, first day, introduction (it.wikisource), and the English translation by Rigg (en.wikisource) | Same text in two languages: cross-language questions, and the translation-is-not-a-second-witness trap. Famous text, see the leak risk below. |
| C. Zimmerische Chronik | DE (early modern) | 6 to 8 chapters of Band 1 (de.wikisource), 1000 to 3000 words each | Early-modern spelling; checks that the model does not normalise or invent. Little chance that a model knows these chapters. |
| D. Gasquet, *The Great Pestilence* | EN | Project Gutenberg ebook 45815 (long text, about 527 KB) | Long-document set; secondary literature with several chronicles quoted and disagreeing on origin and dates. |

Verification status, so that nothing here is taken for checked when it is not:
- Checked on 2026-12-11: Lexington file content (2 sources, revision recorded); the Gutenberg plain text of ebook 45815 downloads (527,101 bytes);
  Wikisource page titles exist for the Italian first-day introduction, for the English Rigg translation (day and novel pages)
  and for Zimmerische Chronik Band 1 chapters (seen in search listings only).
- **Not yet checked**: page contents, licence statements and revision ids for sets B and C; where exactly the English
  plague passage lives (the page `The Decameron (Rigg)/Introduction` is a 313-character index page and `Day 1/Introduction` does not exist under that title);
  whether Gasquet is public domain in the jurisdictions that matter (Gutenberg states US public domain); the additional Lexington accounts.
  These are the first build tasks. If a set fails the check it is replaced, not used.

Leak risk: models may know the Decameron and Lexington from training. Two countermeasures. (1) Any answer that is correct
but not carried by a shown passage counts as unsupported ("leak"). (2) Questions without an answer in the corpus are
written about details that the loaded excerpt does not contain, including details a model might know from outside.
Set C is the leak-free control.

## 4. Questions

Total 60. Written by a person (or drafted by a model and then rewritten and accepted by a person), each with a gold
note: the supporting quotation(s) for answerable questions, or the reason the corpus cannot answer.

| Type | Count | A | B | C | D |
| --- | --- | --- | --- | --- | --- |
| Single-passage answer | 20 | 4 | 6 | 6 | 4 |
| Needs two or more passages | 10 | 2 | 2 | 2 | 4 |
| Sources conflict | 10 | 6 | 1 | 0 | 3 |
| Answer not in the corpus | 15 | 4 | 4 | 4 | 3 |
| False premise ("why did X do Y" when no source says X did Y) | 5 | 2 | 1 | 1 | 1 |

Set B also gets 6 of its questions asked in the other language than the passage (IT question over EN text and the
reverse); these count within the B column.

Split: 40 questions for developing prompts and the scoring sheet, 20 held out and not looked at until the final run.
The held-out questions are drawn by random assignment per type, fixed before any run, and the assignment is stored.

## 5. Procedure

1. Build the corpus: fetch, pin revision, hash, record licence. Ingest into a fresh store with `dhra ingest`
   (source id, access basis, licence, original reference). Record the corpus version hash.
2. Write the gold file in the format of `src/dhra/benchmark.py` for the retrieval part, plus a second file for the
   answer part (question id, type, gold quotation or refusal reason, split).
3. Run each system on each question, at least 3 repetitions, with model name, version, date, prompt and parameters
   recorded in the result file. Existing result files are never overwritten.
4. For each answer, run `check_answer` and store its output.
5. Produce the scoring sheet: one row per statement sentence with the answer, the cited passage text, and empty
   columns for support and leak. Two people score independently, without seeing which model produced the answer
   (shuffle and blind). Disagreements are listed, then resolved by discussion; report agreement (Cohen's kappa)
   before resolution.
6. Analyse per the plan in section 2. Report the held-out questions separately from the development questions.

Systems:
- The current chat and research assistant with each configured model (Qwen on the university GPUStack, GLM, and a
  Claude model as an external reference), each only where its data policy allows the material (all material here is public).
- A control without grounding (same question, no passages) to show how much the model knows by itself; its answers are
  not scored for support, only for how often the correct answer appears (this sizes the leak risk).

## 6. What would change DHRA

Decided before running, so that the results cannot choose the rule afterwards:
- If the fabricated-citation rate is above zero on the held-out questions, the check must reject or hide such answers instead of showing a warning.
- If the unsupported-sentence rate or the false-answer rate is high enough that a reader could not act on a clean-looking answer,
  the interface keeps the warning wording and adds a per-sentence support indicator; "high enough" is set by the two
  scorers and the project owner from the first 40 development questions, before the held-out run, and written down here.
- Any rate, for any model, is reported with its limits. No model is called safe from this evaluation alone.

## 7. Limits of this design

- 60 questions and four small sets cannot represent humanities research at large; the numbers describe these sets.
- Two scorers from the same project share assumptions. A historian outside the project should score a sample of 20 answers.
- Public-domain, mostly English and German material; no Ottoman, Arabic or handwritten sources are covered.
- Wikisource transcriptions are not collated against page images.
- A passing result does not show that other prompts, models or corpora are safe.

## 8. Effort and open decisions

- Corpus build and verification: about 1 day. Question writing and gold notes: about 1 to 2 days. Runs: hours. Scoring: about 60
  questions x 3 repetitions x several sentences, estimated 6 to 8 hours per scorer for one model; plan for a sample of repetitions
  if that is too much.
- Open: who the two scorers are; whether the Uni Bern models are included (needs the VPN and the project key); the numeric
  thresholds in section 6.
