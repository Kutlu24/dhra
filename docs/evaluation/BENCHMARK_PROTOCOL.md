# Benchmark protocol

Status 2026-12-04: **no benchmark has been run; there is no expert-labelled data set yet.**

## Data sets
Openly licensed or public-domain sources only, with recorded provenance. Planned: (1) contradictory narratives
(starting point: the two Lexington texts of the demonstration), (2) a multilingual set, (3) a long-document set,
(4) a literature set with curated reference lists, (5) manuscript and audio sets with human-verified references.
Each needs a labelling guide, two annotators and a held-out part not used while developing.

## Retrieval runs
    dhra benchmark gold.json --out results/<date>-<name>.json [--meaning] [--rerank]
Gold format: see `src/dhra/benchmark.py`. Systems: literal phrase search (conventional baseline), BM25 words,
hybrid, reranked. A standard retrieval-augmented generation baseline still has to be implemented.

## Comparators
NotebookLM, Elicit, ChatGPT, Scite, Semantic Scholar, conventional database search; task-specific:
ResearchRabbit, Connected Papers, Transkribus, Recogito, Voyant Tools, STORM. Before a run: check that access and
terms allow it, that the material may be uploaded, and record version and date. No paid dependency without approval.

## Literature discovery
Precision@k, recall against curated lists, DOI and bibliographic accuracy, duplicate rate, multilingual and
monograph coverage, open-access link accuracy, citation-network accuracy, unsupported reference rate,
reproducibility of a search, screening workload, latency.

## Models of the institution (Master 81)
Per task assignment in `docs/MODELS.tr.md`: candidates, the same items, at least three repetitions, latency and
resources recorded. An assignment changes only on measured grounds.

## Analysis plan
Fix questions and measures before running. Per-question paired differences with bootstrap intervals; report the
number of items; no claim of difference where the interval includes zero. List every excluded run and why.
