# Evaluation framework

Status 2026-12-04: **framework only. No evaluation has been run.**

## Question
Does an evidence-first, human-in-the-loop research environment improve source traceability, citation accuracy,
counter-evidence discovery and scholarly transparency in Digital Humanities workflows?

## Two things to keep apart
The contribution of DHRA's architecture and the contribution of the language model. Model comparisons therefore use
four arms with the same corpus, questions, retrieval access and rubric: institutional model alone; the same model
with DHRA; GLM alone; the same GLM with DHRA. External GLM runs need authorisation and may use only material that is
allowed to leave the institution.

## Dimensions and measures

| Dimension | Measure | Judge |
|---|---|---|
| Evidence retrieval | precision@k, recall@k, reciprocal rank against labelled passages | automatic (`dhra benchmark`) |
| Citation accuracy | share of cited places that exist and are the intended source | automatic existence; expert for intent |
| Quotation fidelity | share of quotations found verbatim | automatic |
| Claim-evidence alignment | rubric 0-3 per sentence and cited passage | two experts, blinded |
| Unsupported claim rate | sentences without adequate support / all sentences | two experts, blinded |
| Counter-evidence | recall of labelled contrary passages | automatic on labels |
| Contradiction, uncertainty, source criticism | rubric 0-3 | experts |
| Multilingual interpretation, translation | rubric 0-3 per segment | experts who read both languages |
| Entity extraction | precision, recall on labelled names | automatic on labels |
| Transcription, speech, speakers | CER, WER, diarisation error rate on human-verified references | automatic |
| Structured output | share of replies that parse and validate | automatic |
| Reproducibility | repeated runs: share of identical retrieved sets; variance of ratings | automatic |
| Time, workload, usability | task time; NASA-TLX; SUS | participants, with consent and ethics clearance |
| Resources | latency, tokens, memory, cost | logs |

## Rubric for a cited sentence
0 the passage does not bear on the sentence; 1 related but does not support it; 2 supports it in part or with an
unstated step; 3 supports it as worded. Raters record disagreement; agreement is reported (Cohen's kappa or
Krippendorff's alpha), not resolved silently.

## Rules
Report negative and inconclusive results. Record versions, model identifiers, dates, prompts, collections and
settings. No number without a stored run. Do not force a comparison where a system cannot do the task.
