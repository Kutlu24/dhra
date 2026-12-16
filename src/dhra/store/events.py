"""Append-only event log -- DHRA_BUILD_SPEC.md section 5.1.

events.jsonl is the source of truth. Every state change is an event; no
state change happens any other way. derived.db and index/ are
projections and must be fully rebuildable by replaying this file
(see dhra.store.projection.replay).
"""

from __future__ import annotations

import json
import os
import threading
from contextlib import contextmanager
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EVENT_TYPES = frozenset(
    {
        "item.acquired",
        "representation.created",
        "assertion.added",
        "assertion.preference_set",
        "item.excluded",
        "item.restored",
        "claim.assessed",
        "descent.proposed",
        "independence.asserted", "independence.withdrawn", "bibliography.saved", "bibliography.removed", "review.criteria_set", "review.screened", "review.suggested", "review.noted", "bibliography.linked", "debate.opened", "debate.position", "consent.declared", "run.planned", "run.approved", "run.step", "run.cancel_requested", "run.finished", "person.identified",
        "review.resolved",
        "edge.reviewed",  # a person's check of one passage-claim link (Master 4)
        "criticism.recorded",  # source criticism (Master 5): a researcher's own assessment
        "criticism.withdrawn",
        "criticism.proposed",  # a model's suggestion; counts for nothing until decided
        "criticism.decided",
        "criticism.checked", "source_role.set", "occurrence.defined", "relation.recorded", "relation.proposed", "relation.withdrawn", "support.judged", "support.exported", "classification.set", "restriction.unlocked", "restriction.locked", "model.completed", "proposal.checked",
        "access.failed",
        "approval.granted",
        "approval.denied",
        "approval.consumed",
        "draft.created",
        "draft.approved",
        "draft.rejected",
        "annotation.added",
        "annotation.resolved",
        "monitor.saved",
        "monitor.checked",
        "literature_watch_query.added",
        "literature_watch_query.removed",
        "literature_candidate.found",
        "literature_candidate.dismissed",
        "literature_candidate.restored",
        "event_feed.added",
        "event_feed.removed",
        "event_keyword.added",
        "event_keyword.removed",
        "event_candidate.found",
        "event_candidate.dismissed",
        "event_candidate.restored",
        "event_report.generated",
        "model.invoked",
        "tool.invoked",
        "table.defined", "table.cell_set", "table.cell_approved",  # structured extraction table
        "support.proposed",  # a model suggestion that a passage supports a sentence; counts for nothing
        "support.decided",  # a person's decision about that
        "item.erased",
        "drafts.erased",
    }
)

try:
    import fcntl
except ImportError:  # Windows desktop build
    fcntl = None

# one lock per file, shared by every EventLog on it: an erasure rewrites the file and must not lose an event that
# another instance is appending at the same moment (still one process only)
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(path: Path) -> threading.Lock:
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(str(path.resolve()), threading.Lock())


@contextmanager
def _process_lock(path: Path) -> Iterator[None]:
    """Keeps a command-line run and the web server from writing one log at the
    same time. Locks the directory, which survives the replace in `erase` and
    adds no file to the store. Without `fcntl` (Windows) there is no such lock."""
    if fcntl is None:
        yield
        return
    handle = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


class EventLog:
    """Append-only writer/reader over a single events.jsonl file.

    Appends and erasures are serialised across threads and, on POSIX, across
    processes. Caches, rate limits and jobs elsewhere remain per process.
    """

    def __init__(self, path: str | Path, *, allowed_types: frozenset[str] | None = None):
        """`allowed_types` defaults to the corpus vocabulary (`EVENT_TYPES`
        above) -- every existing caller (the corpus `events.jsonl`) keeps
        that validation unchanged. A caller managing a *different*
        append-only log (e.g. `dhra.accounts`'s `accounts.jsonl`, a
        separate concern with its own small vocabulary) passes its own
        set instead of overloading the corpus one with unrelated types."""
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)
        self._lock = _lock_for(self.path)
        self._allowed_types = allowed_types if allowed_types is not None else EVENT_TYPES

    def _next_seq(self) -> int:
        last = 0
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                last = json.loads(line)["seq"]
        return last + 1

    def append(self, event_type: str, **fields: Any) -> dict:
        if event_type not in self._allowed_types:
            raise ValueError(f"Unknown event type {event_type!r}; add it to the log's allowed-types set deliberately.")
        with self._lock, _process_lock(self.path):
            seq = self._next_seq()
            event = {
                "seq": seq,
                "ts": datetime.now(timezone.utc).isoformat(),
                "type": event_type,
                **fields,
            }
            line = json.dumps(event, ensure_ascii=False, sort_keys=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
                f.flush()
                os.fsync(f.fileno())
            return event

    def erase(self, select: Callable[[list[dict]], set[int]], tombstone: str, **fields: Any) -> list[dict]:
        """Physically removes events -- the one deliberate exception to
        "append only", for a user's right to have their data deleted.
        `select` sees all events and returns the `seq` numbers to remove.
        A content-free `tombstone` event records that an erasure happened
        and keeps sequence numbers from being reused. Returns what was
        removed."""
        if tombstone not in self._allowed_types:
            raise ValueError(f"Unknown event type {tombstone!r}")
        with self._lock, _process_lock(self.path):
            events = list(self.read_all())
            doomed = select(events)
            kept = [e for e in events if e["seq"] not in doomed]
            kept.append({
                "seq": (events[-1]["seq"] if events else 0) + 1,
                "ts": datetime.now(timezone.utc).isoformat(),
                "type": tombstone,
                **fields,
            })
            tmp = self.path.with_name(self.path.name + ".erasing")
            with tmp.open("w", encoding="utf-8") as f:
                f.writelines(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n" for e in kept)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            return [e for e in events if e["seq"] in doomed]

    def read_all(self) -> Iterator[dict]:
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    yield json.loads(line)

    def read_up_to(self, seq: int) -> Iterator[dict]:
        for event in self.read_all():
            if event["seq"] > seq:
                return
            yield event

    def max_seq(self) -> int:
        last = 0
        for event in self.read_all():
            last = event["seq"]
        return last
