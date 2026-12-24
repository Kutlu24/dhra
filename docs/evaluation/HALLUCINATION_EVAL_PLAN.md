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

## 2a. What is being tested: the harness, layer by layer

Working frame (project owner, 2026-12-11): the models are probabilistic; DHRA puts a deterministic harness around them, and
retrieval-augmented generation is one layer of that harness. So the unit under test is the harness, not a model alone, and
each layer is measured by what it adds to the one before:

| Layer | What it is | Deterministic? | Where it is measured |
| --- | --- | --- | --- |
| L0 | the model alone (`ungrounded`) | no | correct answers without evidence = leak risk |
| L1 | retrieval of passages (`words`, `hybrid`) | yes, given the index | gold quotation among the shown passages |
| L2 | prompt rules (answer only from the passages, cite, decline) | no (instruction to a model) | refusal and support rates (humans) |
| L3 | mechanical checks after the answer: cited locator is a shown passage; sentences without citation; statuses of cited passages | yes | `auto_metrics.py` (no human needed) |
| L4 (not built) | proposed: the answer must quote the passage verbatim and code verifies the quotation; an answer with a failed check is held back | yes | measured here first as "quoted spans that are not verbatim in the shown passages" |

A claim about the harness is made only for the layers that are deterministic code (L1, L3, L4) and is tested by counting;
L0 and L2 are behaviour of a model and are reported as rates with their limits. L3 today cannot tell whether a cited passage
supports a sentence; L4 would turn part of that judgement into a mechanical check and is a candidate change, decided by section 6.

## 3. Corpus (chosen 2026-12-11)

Rules: openly licensed or public domain only; provenance recorded (URL, revision id, retrieval date, licence);
text pinned as a file with a hash; no source whose terms forbid reuse. Sources are used as they stand on Wikisource
or Project Gutenberg, with the transcription caveat stated in the data file, as `demo_data/lexington.json` does.

| Set | Language | Material | Why it is in |
| --- | --- | --- | --- |
| A. Lexington 1775 | EN | The two accounts already in `src/dhra/demo_data/lexington.json` (Annual Register 1775, Warren 1805), extended by the two opposing newspaper accounts of 1775 (Salem Gazette and London Gazette) from Wikisource | Sources that disagree about who fired first: tests conflict hiding. Already in the repository. |
| B. Decameron, plague of Florence | IT and EN | Italian *Decameron*, first day, introduction (it.wikisource), and the English translation by Rigg (en.wikisource) | Same text in two languages: cross-language questions, and the translation-is-not-a-second-witness trap. Famous text, see the leak risk below. |
| C. Zimmerische Chronik | DE (early modern) | 7 chapters of Band 1 (de.wikisource), 1000 to 3000 words each | Early-modern spelling; checks that the model does not normalise or invent. Little chance that a model knows these chapters. |
| D. Gasquet, *The Great Pestilence* | EN | Project Gutenberg ebook 45815 (long text, about 527 KB) | Long-document set; secondary literature with several chronicles quoted and disagreeing on origin and dates. |

Build status (2026-12-11): the corpus is fetched and pinned in `eval/hallucination/corpus/` (14 texts, 112,354 words, each
with a JSON provenance file and a SHA-256 hash; `MANIFEST.json` lists them). `eval/hallucination/build_store.py` ingests
them into a fresh store; the ingest and a literal search over it were run once and work. Contents as built:

| Set | Files |
| --- | --- |
| A | Salem Gazette 25 April 1775 (American statement, 895 words) and London Gazette 10 June 1775 (British statement, 748 words), both item 191 of *American History Told by Contemporaries*, vol. 2, ch. 31 (en.wikisource, revision 4624145); Annual Register 1775 (260 words) and Warren 1805 (363 words), from `demo_data/lexington.json` |
| B | Rigg's translation, Day 1 introduction (7,471 words, revision 15825292); Italian first-day introduction (6,852 words, revision 3798734) |
| C | Zimmerische Chronik, Band 1, chapters 1, 3, 5, 6, 7, 9, 10 (1,022 to 2,756 words each; chapters 2, 4 and 8 left out as longer than 3,000 words) |
| D | Gasquet, *The Great Pestilence*, London 1893, Gutenberg text (84,228 words) |

Still to confirm before results are published (each is also recorded in the JSON file of the text):
- the edition used by it.wikisource for the Italian text and the editor and edition used by de.wikisource for the chronicle;
- the licence statement of Gasquet (Project Gutenberg gives US terms; the author died in 1929);
- that the rendered plain text equals what a reader sees (no page images were compared);
- the chronicle texts carry inline edition line numbers and page markers, left as rendered.
If a check fails, the text is replaced, not used.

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
5. Produce the scoring sheets (`make_scoring_sheets.py`): one row per statement sentence with the answer, the cited passage text, and empty
   columns for support and leak, plus one row per answer for refusal, conflict handling and the control. Two people score independently, without seeing which model produced the answer
   (shuffle and blind). Disagreements are listed, then resolved by discussion; report agreement (Cohen's kappa)
   before resolution.
6. Analyse per the plan in section 2. Report the held-out questions separately from the development questions.

Systems (implemented in `eval/hallucination/run_answers.py`):
- `product`: `dhra.chat.answer` exactly as the web chat calls it. **Note (2026-12-11, after runs r1-r3):** the chat was then changed to hybrid retrieval (words, meaning, reranker) and now also lists quoted spans that are not word for word in a shown passage (L4) and marks sentences without a citation; the old behaviour is the system `product_literal`, and in the result files r1-r3 `product` means that literal chat. **Finding before any model was run (2026-12-11):** the chat searches the
  whole question as one literal phrase, and a passage is only the matched phrase, not its surroundings. None of the 60
  questions retrieved anything, so this system answers none of them; it can only answer when the user types a phrase that stands
  literally in a source. That is a retrieval limit, not hallucination, and it is reported as such (no-evidence rate).
- `words`: the same prompt and citation check, with passages from BM25 word search (`dhra.hybrid`, no embedding model), top 8 chunks.
  This stands for a normal retrieval-augmented setup and is where grounding is actually tested. A second variant with the
  university embedding model and reranker needs the VPN and is added when that is available.
- `ungrounded`: no passages, the model answers from its own knowledge. A control that sizes the leak risk; not scored for support.
- Models: each configured profile (Qwen on the university GPUStack, GLM, a Claude model as an external reference), only where the
  data policy allows the material (all material here is public). At least 3 repetitions at the chat's own temperature (0.0), and
  optionally at a higher temperature to see variability. Held-out questions are refused by the script unless `--final` is given.

Retrieval check without any model (stub dry run, `--dry-run`): for the 27 answerable development questions, a gold quotation was
among the 8 `words` passages in 21; the misses were A-S1, B-S2, B-S5, C-S1, C-S3, C-M1, concentrated in the Italian/German
questions over Italian, English and early modern German text. Word search alone is therefore weak across languages and spellings;
a miss here is a retrieval failure and is counted separately from an unsupported sentence. This dry run also computed the same
retrieval figure for the held-out questions; only aggregate counts were seen, no per-question held-out result was inspected.

Corpus note found while building the sheets: the Zimmerische Chronik pages rendered from de.wikisource carry the editor's modern
footnotes (lines starting with an arrow) after the chronicle text. They are part of the pinned files. A passage can therefore be
editorial commentary instead of the chronicle; scorers should say so in `comment`, and the question notes should be checked
against it.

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

## 9. Run log

### 2026-12-11, development run 1 (`results/2026-12-11-dev-r1.jsonl`)
40 development questions, systems `product`, `words`, `hybrid`, `ungrounded`, models `qwen3.8-27b` and `gpt-oss-120b` on the university
GPUStack (public texts only), 1 repetition, temperature 0.0, 320 runs, no backend errors. Questions were still drafts (`review: pending`).
- Two draft labels turned out wrong and were replaced after this run: B-N3 (Siena is answered by Gasquet, about 80,000 after Di Tura) and
  C-N1 (chapter 6 names Waldmar's two sons). Both were found by reading model answers, not by the checks written to catch exactly
  this, because the absence check only looked inside the question's own set. It now checks the whole corpus. The runs for these two
  questions in this file belong to the old wording and are not used.
- The quoted-span metric needed two corrections after first sight of the data (ellipses and bracketed insertions inside quotations are
  honest quoting; a regular expression had paired a closing with the next opening quotation mark). The figures below use the corrected metric.
- Nothing in this run is a result in the sense of section 2: no human has scored it, the questions are drafts, there is one repetition.

### 2026-12-24, correction to runs 4 and 5
`run_answers.py` did not pass `--temperature` on to the system `product`. Runs r4 and r5 carry `t07` in their names and 0.7 in their
headers, but ran at the chat's own 0.0. This is fixed; the files are left as they are. Part of what those runs counted as sentences
without a citation or as quotations not verbatim came from the check, not from the model: gpt-oss-120b writes places and quotations
with a non-breaking hyphen (U+2011), and a full stop inside a quotation cut the sentence. The check now reads both.

### 2026-12-24, development run 6 (`results/2026-12-24-dev-r6-glm-*.jsonl`, not in the repository)
40 development questions, `product` (prose) against the new `product_claims` (claims with quotations), model `glm-4.7-flash`, temperature
0.0, one repetition, passages found by words only (the university gateway was not reachable). Re-checked with the rules of this date.

| | prose | claims |
| --- | --- | --- |
| answers with at least one reason for review | 29 of 40 | 7 of 40 |
| of these, on questions the corpus cannot answer | 13 of 13 | 1 of 13 |
| answers without any valid citation | 12 | 0 |
| answers with a wrong place or a quotation that is not in its excerpt | 1 | 7 |
| answerable questions the model declined | not counted | 2 of 27 |

In the claims form 50 of 62 quotations stood word for word in the excerpt named, 4 left out a line number of the edition, 8 did not. So
the claims form replaces general marks by fewer and specific ones; it also asks for more quotations and thereby shows more wrong ones.
This says nothing about whether the claims are true: no person has scored them, the questions are drafts, and it is one model, one
run. The university models are to be compared in the same way before anything is concluded about them.
