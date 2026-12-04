# ADR 0002: Evidence channel and candidate channel (addendum A2-23, Master section 74)

Status: proposed, 2026-12-04 (owner to accept).

1. Semantic retrieval, hybrid fusion, reranking and descent proposals (`dhra.semantic`, `dhra.hybrid`,
   `dhra.rerank`, `dhra.descent_candidates`) only order and propose candidates.
2. Only a passage that passes the verbatim check against a stored representation enters the evidence channel
   (`dhra.evidence`, `DHRARepo.resolve`). Claims cite locators, never scores.
3. Rationale strings name the channel: "candidate (...)" for the candidate channel.
4. A similarity score never becomes a SHARED_DESCENT or INDEPENDENT verdict.
5. Classification (A2-12) applies to both channels before anything leaves the machine.
