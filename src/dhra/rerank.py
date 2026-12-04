"""A reranking model as a second opinion on the order of candidate passages
(Master section 74). Any endpoint of the /rerank shape that Jina and GPUStack
document: DHRA_RERANK_BASE_URL, DHRA_RERANK_MODEL, DHRA_RERANK_API_KEY and
DHRA_RERANK_MAX_TOKENS (what the model reads at once, query and passage
together; default 1024).

A passage that does not fit is not shortened: it is left out of the
reranking and said to be so.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

import requests

from dhra.llm import estimated_tokens

log = logging.getLogger(__name__)


class RerankError(Exception):
    pass


@dataclass(frozen=True)
class RerankConfig:
    base_url: str
    model: str
    api_key: str = field(repr=False)
    max_tokens: int = 1024
    timeout: float = 60.0

    @classmethod
    def from_env(cls, environ: dict[str, str] | None = None) -> "RerankConfig | None":
        env = os.environ if environ is None else environ
        url, model, key = (env.get(f"DHRA_RERANK_{n}", "").strip() for n in ("BASE_URL", "MODEL", "API_KEY"))
        if not (url and model and key):
            return None
        limit = (env.get("DHRA_RERANK_MAX_TOKENS") or "").strip()
        return cls(url.rstrip("/"), model, key, int(limit) if limit.isdigit() and int(limit) else 1024)


class Reranker:
    def __init__(self, config: RerankConfig, session: requests.Session | None = None):
        self.config = config
        self.session = session or requests.Session()

    def fits(self, query: str, passage: str) -> bool:
        return estimated_tokens(query) + estimated_tokens(passage) + 8 <= self.config.max_tokens

    def scores(self, query: str, passages: list[str]) -> list[float]:
        """One score per passage; every passage must fit."""
        if not all(self.fits(query, p) for p in passages):
            raise RerankError("a passage is longer than the reranking model reads")
        try:
            resp = self.session.post(f"{self.config.base_url}/rerank", timeout=self.config.timeout,
                                     headers={"Authorization": f"Bearer {self.config.api_key}"},
                                     json={"model": self.config.model, "query": query, "documents": passages})
            resp.raise_for_status()
            found = {int(r["index"]): float(r["relevance_score"]) for r in resp.json()["results"]}
            return [found[i] for i in range(len(passages))]
        except (requests.exceptions.RequestException, ValueError, KeyError, TypeError) as exc:
            log.warning("rerank request failed: %s", exc)
            raise RerankError(f"The reranking service did not answer properly ({type(exc).__name__}).") from exc
