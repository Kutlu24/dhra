"""What each model is said to do, and which task goes to which model
(Master sections 72, 73, 80).

A record states its basis: "reported" (the institution's inventory, Master
section 71; nothing was measured) or "configured" (the operator wrote it).
The operator adds or corrects records with DHRA_MODEL_CAPABILITIES (JSON
list, or the path of a file holding one) and assigns tasks with
DHRA_TASK_MODELS, e.g.

    {"reasoning": ["unibe-gpt-oss-120b", "unibe-qwen3.8-27b"], "routine": ["unibe-qwen3.8-27b"]}

(profile ids, best first). Without an assignment a task uses the model the
person chose. Assignments are the operator's hypotheses until an evaluation
(dhra.benchmark) has measured them.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from urllib.parse import urlparse

from dhra.institution import institutional

TASKS = ("reasoning", "long_document", "routine")
KINDS = ("llm", "embedding", "reranker", "vision", "stt", "diarize")


@dataclass(frozen=True)
class Capability:
    model: str
    kind: str
    context: int = 0  # tokens; 0 = unknown
    max_output: int = 0
    structured_output: bool | None = None  # None = not known
    streaming: bool | None = None
    dimensions: int = 0
    languages: str = ""
    concurrency: int = 0
    basis: str = "reported"
    note: str = ""


_REPORTED = [
    ("moss-transcribe-diarize", "diarize", 8_000), ("lfm2.5-24b-a2b", "llm", 125_000), ("qwen3-embedding-4b", "embedding", 31_000),
    ("qwen3-vl-30b-a3b-instruct", "vision", 64_000), ("qwen3.8-27b", "llm", 188_000),
    ("jina-reranker-v2-base-multilingual", "reranker", 1_000), ("gpt-oss-120b", "llm", 78_000),
    ("faster-whisper-large-v3", "stt", 0), ("internvl3-8b-instruct", "vision", 64_000),
    ("granite-embedding-107m-multilingual", "embedding", 0),
]


# Single observations on the university's GPUStack with harmless inputs, 2026-12-04 (docs/MODELS.tr.md). Not an evaluation.
_DIMENSIONS = {"qwen3-embedding-4b": 2560, "granite-embedding-107m-multilingual": 384}
_OBSERVED = {m: "answered a probe on 2026-12-04" for m, _kind, _context in _REPORTED}
_OBSERVED["lfm2.5-24b-a2b"] = ("probe 2026-12-04: reasons before answering; with 1024 output tokens nothing came back, "
                              "with 4000 it did (about 2200 used)")


def _json_setting(name: str, environ: dict[str, str]) -> object:
    raw = (environ.get(name) or "").strip()
    if not raw:
        return None
    if raw[0] not in "[{":
        raw = Path(raw).read_text(encoding="utf-8")
    return json.loads(raw)


def registry(environ: dict[str, str] | None = None) -> dict[str, Capability]:
    """Raises ValueError for a setting that cannot be understood."""
    env = os.environ if environ is None else environ
    records = {m: Capability(m, kind, context, dimensions=_DIMENSIONS.get(m, 0), note=_OBSERVED.get(m, ""))
               for m, kind, context in _REPORTED}
    extra = _json_setting("DHRA_MODEL_CAPABILITIES", env)
    if extra is None:
        return records
    if not isinstance(extra, list):
        raise ValueError("DHRA_MODEL_CAPABILITIES must be a JSON list")
    allowed = {f.name for f in fields(Capability)}
    for entry in extra:
        if not isinstance(entry, dict) or not entry.get("model") or set(entry) - allowed:
            raise ValueError(f"DHRA_MODEL_CAPABILITIES: each entry needs \"model\" and only the fields {sorted(allowed)}")
        base = records.get(entry["model"]) or Capability(entry["model"], "llm")
        record = replace(base, **{**entry, "basis": entry.get("basis", "configured")})
        if record.kind not in KINDS or not all(isinstance(getattr(record, n), int) for n in ("context", "max_output", "dimensions", "concurrency")):
            raise ValueError(f"DHRA_MODEL_CAPABILITIES: {record.model}: unknown kind or a number that is not a number")
        records[record.model] = record
    return records


def assignments(environ: dict[str, str] | None = None) -> dict[str, list[str]]:
    env = os.environ if environ is None else environ
    value = _json_setting("DHRA_TASK_MODELS", env)
    if value is None:
        return {}
    if not isinstance(value, dict) or set(value) - set(TASKS) or not all(
            isinstance(v, list) and all(isinstance(i, str) for i in v) for v in value.values()):
        raise ValueError(f"DHRA_TASK_MODELS must be an object with lists of profile ids under {list(TASKS)}")
    return value


def route(task: str, allowed: list, configured: list, chosen: str, environ: dict[str, str] | None = None) -> tuple[object | None, str]:
    """(profile, why not) among LLM profiles. `allowed` is what this person
    may use, `configured` every server profile, `chosen` the cookie.

    A choice that cannot serve is never replaced. Without a choice the first
    assigned model the person may use is taken, but only from the same kind of
    place as the first assigned one: never from the institution's hardware to
    an outside provider by itself, nor the other way. A person's own key is
    used only if they chose it, and then for any task."""
    env = os.environ if environ is None else environ
    by_id = {p.id: p for p in allowed}
    try:
        wanted = assignments(env).get(task, [])
        records = registry(env)
    except (ValueError, OSError):
        return None, "models.routing_broken"
    if chosen.startswith("own:"):
        return (by_id.get(chosen), "" if chosen in by_id else "models.llm_gone")
    if not wanted:
        if chosen:
            return by_id.get(chosen), "" if chosen in by_id else "models.llm_gone"
        return next((p for p in allowed if not p.id.startswith("own:")), None), ""

    def writes_text(profile) -> bool:
        record = records.get(profile.config.model)
        return record is None or record.kind in ("llm", "vision")

    if chosen:
        profile = by_id.get(chosen)
        if profile is None:
            return None, "models.llm_gone"
        return (profile, "") if chosen in wanted and writes_text(profile) else (None, "models.llm_task")
    everything = {p.id: p for p in configured}
    first = next((everything[i] for i in wanted if i in everything), None)
    for pid in wanted:
        profile = by_id.get(pid)
        if profile is not None and writes_text(profile) and _place(profile, env) == _place(first, env):
            return profile, ""
    return None, "models.llm_task"


def _place(profile, env: dict[str, str]) -> str:
    """Where a profile's requests go. Institutional by declaration or by host;
    otherwise as declared, and where nothing is declared each host counts as a
    place of its own."""
    config = profile.config
    if institutional(config.base_url, config.location, env):
        return "institutional"
    return config.location or f"host:{urlparse(config.base_url).hostname}"


def describe(profile) -> dict:
    """For the page that shows what is configured."""
    record = registry().get(profile.config.model)
    return {"id": profile.id, "label": profile.label, "model": profile.config.model,
            "location": profile.config.location or "undeclared", "record": asdict(record) if record else None}
