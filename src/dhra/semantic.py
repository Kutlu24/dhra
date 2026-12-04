"""Search by meaning, across languages -- for finding *candidates*.

Literal search stays the evidence search (section 8). This ranks passages by an
embedding model's idea of closeness, so a German question can surface a French
or Turkish passage. A result is a place to go and read, never a statement that
the source mentions anything; each one is still bound to an exact locator.

Configured by the operator: DHRA_EMBED_BASE_URL, DHRA_EMBED_MODEL and
DHRA_EMBED_API_KEY (any OpenAI-compatible /embeddings endpoint). Vectors are a
disposable cache in <store>/index/vectors.db; they hold no text.
"""

from __future__ import annotations

import hashlib
import logging
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field

import numpy as np
import requests

from dhra import labels
from dhra.models import Locator, Passage
from dhra.repo import DHRARepo

log = logging.getLogger(__name__)

CHUNK_CHARS = 900
CHUNKER_VERSION = 2  # raise when chunks() changes: the index is then built anew
OVERLAP = 150
BATCH = 32
MAX_NEW_PER_RUN = 2000  # passages embedded in one search; the rest waits for the next


class SemanticError(Exception):
    pass


@dataclass(frozen=True)
class EmbedConfig:
    base_url: str
    model: str
    api_key: str = field(repr=False)
    timeout: float = 60.0

    @classmethod
    def from_env(cls, environ: dict[str, str] | None = None) -> "EmbedConfig | None":
        env = os.environ if environ is None else environ
        url, model, key = (env.get(f"DHRA_EMBED_{n}", "").strip() for n in ("BASE_URL", "MODEL", "API_KEY"))
        return cls(url.rstrip("/"), model, key) if url and model and key else None


class Embedder:
    def __init__(self, config: EmbedConfig, session: requests.Session | None = None):
        self.config = config
        self.session = session or requests.Session()

    def embed(self, texts: list[str]) -> np.ndarray:
        try:
            resp = self.session.post(f"{self.config.base_url}/embeddings", timeout=self.config.timeout,
                                     headers={"Authorization": f"Bearer {self.config.api_key}"},
                                     json={"model": self.config.model, "input": texts})
            resp.raise_for_status()
            rows = sorted(resp.json()["data"], key=lambda r: r["index"])
            vectors = np.array([r["embedding"] for r in rows], dtype=np.float32)
        except (requests.exceptions.RequestException, ValueError, KeyError, TypeError) as exc:
            log.warning("embedding request failed: %s", exc)
            raise SemanticError(f"The embedding service did not answer properly ({type(exc).__name__}).") from exc
        if vectors.ndim != 2 or len(vectors) != len(texts):
            raise SemanticError("The embedding service returned an unexpected number of vectors.")
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.where(norms == 0, 1, norms)


def chunks(text: str) -> list[tuple[int, int]]:
    """(start, end) windows over the text that respect its structure: a window
    never crosses a page break (form feed), and is cut at a blank line if
    there is one, else at a line end (so a timestamped line stays whole), else
    at white space."""
    spans: list[tuple[int, int]] = []
    offset = 0
    for page in text.split("\f"):
        spans += [(offset + s, offset + e) for s, e in _windows(page)]
        offset += len(page) + 1
    return spans


def _windows(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    start, n = 0, len(text)
    while start < n:
        end = min(start + CHUNK_CHARS, n)
        cut = -1
        if end < n:
            for separator in ("\n\n", "\n", " "):
                cut = text.rfind(separator, start + CHUNK_CHARS // 2, end)
                if cut > start:
                    end = cut
                    break
        if text[start:end].strip():
            spans.append((start, end))
        if end >= n:
            break
        if cut > start and text.startswith("\n\n", cut):
            start = end + 2  # a new paragraph needs no overlap
        else:
            start = max(end - OVERLAP, start + 1)
    return spans


def page_of(text: str, start: int) -> int | None:
    """The page a position is on, where the text marks its pages."""
    return text.count("\f", 0, start) + 1 if "\f" in text else None


def index_key(model: str) -> str:
    """Vectors of another model, or cut another way, are never compared."""
    return f"{model}#chunks{CHUNKER_VERSION}"


def _current_texts(repo: DHRARepo) -> dict[str, tuple[str, str]]:
    """rep_id -> (item_id, text) of the newest non-empty representation of each
    included item: after a correction the old reading should not compete."""
    projection = repo.projection()
    out = {}
    for item_id in projection.active_item_ids():
        for rep_id in reversed(projection.reps_by_item.get(item_id, [])):
            text = projection.representations[rep_id].text
            if text.strip():
                out[rep_id] = (item_id, text)
                break
    return out


@dataclass(frozen=True)
class Candidates:
    passages: list[Passage]
    indexed: int
    pending: int


def search_by_meaning(repo: DHRARepo, embedder: Embedder, query: str, *, limit: int = 15) -> Candidates:
    model = embedder.config.model
    key_of_index = index_key(model)
    where = labels.destination(getattr(embedder.config, "base_url", ""))
    by_item = labels.item_labels(repo)
    # material that may not go to this destination is never sent there, so it is not searched by meaning
    texts = {r: v for r, v in _current_texts(repo).items() if labels.allowed(by_item.get(v[0], ""), where)}
    asked = labels.label_of_text(repo, query)
    if not labels.allowed(asked, where):
        raise SemanticError(f"The query quotes material classified {asked!r}; it is not sent to this model.")
    wanted = {(rep_id, s, e): hashlib.sha256(text[s:e].encode()).hexdigest()
              for rep_id, (_item, text) in texts.items() for s, e in chunks(text)}
    path = repo.root / "index" / "vectors.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    repo.log_tool_invocation(tool="search_by_meaning", purpose="candidate_search", parameters={"query": query, "model": model})
    with closing(sqlite3.connect(path, timeout=30)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS v (model TEXT, rep_id TEXT, start INT, stop INT, sha TEXT, vec BLOB,"
                   " PRIMARY KEY (model, rep_id, start, stop))")
        db.execute("DELETE FROM v WHERE model = ? OR (model LIKE ? ESCAPE '!' AND model != ?)",
                   (model, model.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "#chunks%", key_of_index))
        have = {(r, s, e): (sha, vec) for r, s, e, sha, vec in
                db.execute("SELECT rep_id, start, stop, sha, vec FROM v WHERE model = ?", (key_of_index,))}
        # vectors of anything no longer searched (excluded, erased, superseded) do not linger
        db.executemany("DELETE FROM v WHERE model = ? AND rep_id = ? AND start = ? AND stop = ?",
                       [(key_of_index, *key) for key in have if key not in wanted])
        missing = [key for key, sha in wanted.items() if key not in have or have[key][0] != sha]
        todo = missing[:MAX_NEW_PER_RUN]
        repo.log_model_invocation(model=model, purpose="semantic_search",
                                  prompt_sha256=hashlib.sha256(query.encode()).hexdigest(),
                                  parameters={"passages_embedded": len(todo), "index": key_of_index})
        for i in range(0, len(todo), BATCH):
            batch = todo[i:i + BATCH]
            vectors = embedder.embed([texts[r][1][s:e] for r, s, e in batch])
            for key, vector in zip(batch, vectors):
                have[key] = (wanted[key], vector.tobytes())
                db.execute("INSERT OR REPLACE INTO v VALUES (?,?,?,?,?,?)", (key_of_index, *key, wanted[key], vector.tobytes()))
            db.commit()
        db.commit()
    keys = [k for k, sha in wanted.items() if k in have and have[k][0] == sha]
    passages: list[Passage] = []
    if keys:
        target = embedder.embed([query])[0]
        matrix = np.stack([np.frombuffer(have[k][1], dtype=np.float32) for k in keys])
        if matrix.shape[1] != target.shape[0]:
            path.unlink()
            raise SemanticError("The embedding model changed; search again to rebuild the index.")
        scores = matrix @ target
        taken: list[tuple[str, int, int]] = []
        for index in np.argsort(-scores):
            rep_id, start, end = keys[index]
            if any(r == rep_id and start < e and s < end for r, s, e in taken):
                continue
            taken.append((rep_id, start, end))
            item_id, text = texts[rep_id]
            passages.append(Passage(locator=Locator(item_id=item_id, rep_id=rep_id, start=start, end=end), text=text[start:end],
                                    score=float(scores[index]),
                                    rationale=f"candidate by meaning ({model}, closeness {float(scores[index]):.2f})"))
            if len(passages) >= limit:
                break
    return Candidates(passages, indexed=len(keys), pending=len(missing) - len(todo))
