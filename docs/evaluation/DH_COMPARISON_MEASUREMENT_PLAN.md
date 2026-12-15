# Measurement plan: DHRA against other tools, for Digital Humanities work

Status 2026-12-15: **plan only. Nothing here has been run. No number below is a result, and no claim of "better" or
"worse" than any tool may be made until the runs in section 6 are stored.**

This plan extends `EVALUATION_FRAMEWORK.md`, `BENCHMARK_PROTOCOL.md` and `HALLUCINATION_EVAL_PLAN.md`. It does not
replace them. It adds rival tools as arms of the same tasks.

## 1. What is compared, and what is not

The comparison is about **Digital Humanities work on primary sources and on humanities literature**, not about science
question answering. Tools built for the sciences are not an arm of a task they cannot do. Where a tool cannot do a task,
the plan records that as "not applicable" with the reason; a comparison is never forced (framework, "Rules").

| Task | What is asked of the tool | Tools that can be an arm | Not an arm, and why |
| --- | --- | --- | --- |
| T1 Questions over a closed primary-source corpus | Answer from the loaded texts, cite the passage, decline when the corpus cannot answer, show conflicts | DHRA (product, words-only); the same model alone (no corpus); NotebookLM; a general assistant with the files attached | Consensus and Scite search a fixed literature index and take no user corpus; Elicit is built for papers, so books and chronicles are a poor fit (try once, record the result, do not score if it cannot ingest the texts) |
| T2 Finding humanities literature | Given a topic, return books, chapters and articles, including non-English and monographs | DHRA discovery (Crossref, OpenAlex, DataCite); OpenAlex alone; Semantic Scholar API; a library catalogue (swisscovery); Elicit and Consensus as they are, recorded but flagged as science-weighted | Tools with no query interface that can be recorded |
| T3 Counter-evidence and conflicting sources | Surface the source that disagrees; do not hide a conflict | Same arms as T1, on the "sources conflict" and "not in the corpus" questions | |
| T4 Source independence (reprints, translations) | Count a reprint family as one witness | DHRA only (`eval/independence/GROUND_TRUTH.json`) | No rival offers this; report DHRA's own rates, no comparison |
| T5 Transcription of handwriting and print | Character error rate on human-verified lines | DHRA models against Transkribus and eScriptorium models | **Blocked**: needs human-verified lines, which are not yet available |
| T6 Usability | Time, errors, help requests, SUS | DHRA and one rival on the same tasks | **Blocked** until participants and ethics clearance exist |

Retired: the scoring table of 2026-12-15 (eleven criteria, feature judgements) mixed science and humanities tools and
rested on vendor claims. It is not to be quoted. Scores come only from stored runs.

## 2. Corpus and questions (T1, T3)

Reuse `eval/hallucination/`: 14 pinned texts (112,354 words) in four sets (Lexington 1775 accounts, Decameron IT and EN,
Zimmerische Chronik, Gasquet), each with provenance and SHA-256, and the 60 questions in five types (single passage 20,
several passages 10, sources conflict 10, not in the corpus 15, false premise 5). 40 questions are for development, 20
are held out and opened once, in the final run.

All texts are public domain or openly licensed, so uploading them to a rival service does not breach rights. Before the
first upload, read each tool's terms and record the date; if a tool's terms or data handling do not allow it, the tool
is dropped from T1 and the reason recorded. No private, restricted or unpublished material is ever sent to a rival.

## 3. Arms for T1 and T3

| Arm | How it is run | What is recorded |
| --- | --- | --- |
| DHRA product | `eval/hallucination/run_answers.py` with the product chat | model, profile, prompt, parameters, corpus hash |
| DHRA words-only | same, retrieval by words | same |
| Model alone | same model, no passages | same |
| NotebookLM | the 14 texts as sources in one notebook; each question typed as written | date, product name and version shown, copy of the answer and its citations |
| General assistant with files | the 14 texts attached; each question typed as written | model name, date, plan, settings |

Each question is asked at least three times per arm (non-deterministic systems). The wording of the question is the same
for every arm. No arm gets instructions that another does not. DHRA's own system prompt is part of DHRA and is not
changed to match a rival.

Answers from rival tools are copied as text with their citations. The identity of the tool is hidden from the scorers as
far as that is possible (the answers are normalised to plain text); where a style reveals the tool, the plan says so in
the report ("blinding incomplete").

## 4. Measures

T1 and T3 use the measures of `HALLUCINATION_EVAL_PLAN.md` section 2: unsupported-sentence rate, fabricated-citation
rate, correct-refusal rate, false-answer rate, conflict-hiding rate, leak rate. Support is rated by two people, blinded,
with the 0-3 rubric of the framework. Agreement is reported (Cohen's kappa), not resolved silently.

Two measures are mechanical and apply to every arm that shows places: whether a cited place exists in the corpus, and
whether quoted words are found verbatim in it. For tools that give no checkable place, "citation not checkable" is its
own category and is not counted as correct.

T2 uses the literature measures of `BENCHMARK_PROTOCOL.md`: precision at k, recall against a curated list, share of
well-formed DOIs, duplicate rate. Add two that matter in the humanities: **recall of monographs and chapters** and
**recall of non-English items**, each reported on its own, not folded into the total. Bibliographic accuracy (title,
author, year match the curated entry) is scored for the first k results of each arm.

Every rate is reported with the number of items and a 95 % bootstrap interval. No claim of a difference where the
interval includes zero. Negative and inconclusive results are reported. Every excluded run is listed with its reason.

## 5. T2 in detail

- **Curated lists.** At least 8 topics, written by a Digital Humanities researcher before any run. Each has a curated
  reference list of at least 15 items taken from the bibliography of a named, citable humanities work, with items that
  are monographs and items in German, French, Italian or Turkish marked. Lists are stored with the source and date.
- **Arms.** DHRA discovery and OpenAlex/Semantic Scholar through `dhra.discovery.measure` (recordings, replay offline).
  Tools with no API (library catalogue, rival web tools) are recorded by hand: the same query, the first k results copied
  with date and version, stored as a recording that `measure` can read. A hand recording is marked as such.
- **Conditions.** Provider quotas, rate limits, latency, date and provider version are recorded with each run. A quota
  answer stops that provider's measurement and the report says so. `record_live` is run as its own step.
- **Limits stated in advance.** Coverage of a provider is stated only for the topics tested. A zero result is a statement
  about that search, not about the literature.

## 6. Sequence

0. **Decisions by the project owner** (not made here): which rival arms are in; whether a paid tier of any tool may be
   used (the benchmark protocol says no paid dependency without approval); who the two scorers are; who writes the
   curated lists.
1. **Freeze.** Commit this plan with the question set, the measures and the analysis; store the hash. After this, no
   question, measure or analysis changes without a recorded amendment.
2. **Dry run** with a stub model and two rival questions, to test the sheets and the recording of rival answers.
3. **Development run** on the 40 development questions, all arms, three repetitions. Used to fix the sheets, not to
   report. Held-out questions are not looked at.
4. **Final run** on the 20 held-out questions (`--final`), once.
5. **Scoring**, blinded, two people, agreement report.
6. **Report** with every rate, interval, exclusion and caveat. The claims allowed are exactly those the intervals support.

T5 and T6 start only when their blockers are gone and get their own plans.

## 7. Threats, stated now

- The corpus is small (60 questions, four sets) and chosen by us; results may not carry to other collections.
- Public-domain texts may be in a model's training data (leak). The "not in the corpus" questions and set C reduce this;
  they do not remove it.
- Rival tools change without notice; every result is tied to a date and a version shown at the time, and can age fast.
- Blinding is incomplete when a tool's style is recognisable.
- A rival may be tested in a way its makers did not intend (e.g. NotebookLM with 14 sources). This is stated, and a
  rival's own recommended use is tried once and recorded.
- The authors built DHRA. Scoring by people who did not build it, and publishing the sheets, answers the obvious
  objection; it does not remove the conflict of interest, which the report states.
