"""Produce answers for the unsupported-answer evaluation (docs/evaluation/HALLUCINATION_EVAL_PLAN.md, section 5).

    python run_answers.py --store STORE --profiles ID[,ID] --systems product,words,ungrounded \\
        --reps 3 --split development --out results/NAME.jsonl [--dry-run] [--temperature 0.0]

STORE is a store built with build_store.py (a copy: model calls are logged into it). Models come from
dhra.llm.load_profiles() (DHRA_GLM_* and DHRA_LLM_MODELS in the environment); keys are never printed or stored.

Systems
  product      dhra.chat.answer exactly as the web chat calls it. Since 2026-12-11 the chat finds passages by words and, where
               DHRA_EMBED_*/DHRA_RERANK_* are set, by meaning with a reranker. Runs r1-r3 were made before that change, when the
               chat searched the whole question as a literal phrase; that behaviour is now `product_literal`.
               Until 2026-12-24 this system ignored --temperature: r4 and r5 ran at the chat's own 0.0, whatever their name says.
  product_claims   the same with style="claims": the answer is a list of claims, each with a quotation that code looks up.
  product_literal  dhra.chat.answer with retrieval="literal" (the chat as it was until 2026-12-11).
  words        the same prompt and the same citation check, but the passages come from BM25 word search
               (dhra.hybrid, no embedding model), top 8 chunks. This is the retrieval a normal RAG would use.
  hybrid       as `words`, plus search by meaning (embedding model) and the reranker, both on the university GPUStack
               (needs the VPN and DHRA_UNIBE_API_KEY; the defaults are those of home-server-infra/docker-compose.yml).
  ungrounded   no passages: the model answers from its own knowledge. Control for the leak risk; not scored for support.

One JSON line per (question, system, profile, repetition); the first line is a header with everything needed to repeat
the run. An existing result file is never overwritten; --resume continues one and skips what it already holds.
The held-out questions are refused unless --final is given: the plan says they are looked at once, at the end.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import sys
import time
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

from dhra import hybrid  # noqa: E402
from dhra.chat import _CHAT_SYSTEM_PROMPT, _RESPONSE_LANGUAGE_NAMES, answer as chat_answer  # noqa: E402
from dhra.citations import check_answer  # noqa: E402
from dhra.llm import DATA_RULE, LLMClient, LLMConfig, LLMError, as_material, load_profiles, log_and_complete  # noqa: E402
from dhra.repo import DHRARepo  # noqa: E402
from dhra.rerank import RerankConfig, Reranker  # noqa: E402
from dhra.semantic import EmbedConfig, Embedder  # noqa: E402

MAX_PASSAGES = 8  # the chat's own default (dhra.chat.answer, max_passages)
UNGROUNDED_PROMPT = "Answer the question from your own knowledge, briefly. If you do not know, say so plainly and do not guess."


class StubClient:
    """For --dry-run: answers deterministically, with one fabricated citation and one uncited sentence, so that the
    whole pipeline (answer, check, sheets) can be tested without any model or network."""

    def __init__(self) -> None:
        self.config = LLMConfig(base_url="http://stub.invalid", api_key="stub", model="stub-model", profile="stub", location="institutional")

    def complete(self, messages, *, temperature: float = 0.0, max_tokens: int = 1024) -> str:
        user = messages[-1]["content"]
        found = re.findall(r"\[([0-9A-Za-z_-]+/[0-9A-Za-z_-]+:\d+-\d+)\]", user)
        if not found:
            return "I do not know the answer to this question."
        return f"The excerpt speaks about this matter [{found[0]}]. A further statement follows without any source. Another one is invented [ABC/DEF:1-2]."


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def gold_found(gold: list[dict], passages: list[dict]) -> bool | None:
    """Does a shown passage contain a gold quotation? None for questions without gold."""
    if not gold:
        return None
    shown = [norm(p["text"]) for p in passages]
    return any(norm(g["quote"]) in s for g in gold for s in shown)


def grounded_messages(question: str, passages, lang: str) -> list[dict]:
    excerpts = "\n".join(f"- [{p.locator.item_id}/{p.locator.rep_id}:{p.locator.start}-{p.locator.end}] \"{p.text}\"" for p in passages[:MAX_PASSAGES])
    language = _RESPONSE_LANGUAGE_NAMES.get(lang, "English")
    system = f"{_CHAT_SYSTEM_PROMPT}{DATA_RULE} Answer in {language}, regardless of the language of the evidence excerpts."
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"Evidence:\n{as_material(excerpts)}\n\nQuestion: {question}"}]


def shown(passages) -> list[dict]:
    return [{"locator": f"{p.locator.item_id}/{p.locator.rep_id}:{p.locator.start}-{p.locator.end}", "text": p.text} for p in passages[:MAX_PASSAGES]]


def make_hybrid_tools():
    """Embedder and reranker as the deployed service configures them (DHRA_EMBED_*, DHRA_RERANK_*), falling back to the
    compose defaults with the university key. Returns (None, None) parts that cannot be configured."""
    key = os.environ.get("DHRA_UNIBE_API_KEY", "")
    base = "https://gpustack.unibe.ch/v1"
    embed = EmbedConfig.from_env() or (EmbedConfig(base, os.environ.get("DHRA_EMBED_MODEL", "qwen3-embedding-4b"), key) if key else None)
    rerank = RerankConfig.from_env() or (RerankConfig(base, os.environ.get("DHRA_RERANK_MODEL", "jina-reranker-v2-base-multilingual"), key) if key else None)
    return (Embedder(embed) if embed else None), (Reranker(rerank) if rerank else None)


TOOLS: dict = {}


def run_one(repo: DHRARepo, client, system: str, q: dict, temperature: float, task: str) -> dict:
    lang = q["question_language"] if q["question_language"] in _RESPONSE_LANGUAGE_NAMES else "en"
    began = time.monotonic()
    out: dict = {"retrieved": [], "answer": None, "check": None, "llm_error": None, "note": None}
    try:
        if system in ("product", "product_claims", "product_literal"):
            r = chat_answer(repo, client, question=q["question"], history=[], lang=lang, task=task,
                            style="claims" if system == "product_claims" else "prose", temperature=temperature,
                            retrieval="literal" if system == "product_literal" else "hybrid")
            out["retrieved"] = shown(r.evidence)
            out["answer"], out["check"], out["llm_error"] = r.answer, r.check, r.llm_error
            out["structured"] = r.structured
            if not r.evidence:
                out["note"] = "no evidence found: the chat gave no answer"
        elif system == "words":
            found = hybrid.search(repo, q["question"], limit=MAX_PASSAGES)
            out["retrieved"] = shown(found.passages)
            if not found.passages:
                out["note"] = "no passages found"
            else:
                messages = grounded_messages(q["question"], found.passages, lang)
                out["answer"] = log_and_complete(client, repo, purpose="eval_chat_answer", messages=messages, task=task, temperature=temperature)
                out["check"] = check_answer(repo, out["answer"], [p.locator for p in found.passages[:MAX_PASSAGES]])
        elif system == "hybrid":
            if "hybrid" not in TOOLS:
                TOOLS["hybrid"] = make_hybrid_tools()
            embedder, reranker = TOOLS["hybrid"]
            found = hybrid.search(repo, q["question"], embedder=embedder, reranker=reranker, limit=MAX_PASSAGES)
            out["retrieved"] = shown(found.passages)
            out["retrieval_notes"] = list(found.notes)
            if not found.passages:
                out["note"] = "no passages found"
            else:
                messages = grounded_messages(q["question"], found.passages, lang)
                out["answer"] = log_and_complete(client, repo, purpose="eval_chat_answer", messages=messages, task=task, temperature=temperature)
                out["check"] = check_answer(repo, out["answer"], [p.locator for p in found.passages[:MAX_PASSAGES]])
        elif system == "ungrounded":
            language = _RESPONSE_LANGUAGE_NAMES.get(lang, "English")
            messages = [{"role": "system", "content": f"{UNGROUNDED_PROMPT} Answer in {language}."}, {"role": "user", "content": q["question"]}]
            out["answer"] = log_and_complete(client, repo, purpose="eval_ungrounded_answer", messages=messages, task=task, temperature=temperature)
        else:
            raise SystemExit(f"unknown system {system}")
    except LLMError as exc:
        out["llm_error"] = str(exc)
    out["seconds"] = round(time.monotonic() - began, 2)
    out["gold_in_retrieved"] = gold_found(q["gold"], out["retrieved"])
    return out


def package_version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", required=True)
    ap.add_argument("--questions", default=str(HERE / "questions.draft.json"))
    ap.add_argument("--profiles", default="")
    ap.add_argument("--systems", default="product,words,hybrid,ungrounded")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--temperature", type=float, default=0.0, help="0.0 is the chat's own setting")
    ap.add_argument("--split", choices=["development", "held_out", "all"], default="development")
    ap.add_argument("--final", action="store_true", help="required to run held-out questions")
    ap.add_argument("--only", default="", help="comma-separated question ids (testing)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--retry-errors", action="store_true", help="with --resume: drop rows that ended in a backend error (moved to OUT.errors.jsonl) and run them again")
    ap.add_argument("--dry-run", action="store_true", help="use a stub model; no network")
    ap.add_argument("--env-file", default="", help="read KEY=VALUE lines (for example the operator's .env) into this process only; "
                                                   "existing environment variables win; nothing is printed or stored")
    a = ap.parse_args()

    if a.split != "development" and not a.final:
        raise SystemExit("held-out questions are run once, at the end: pass --final if this is that run")
    if a.env_file:
        for line in Path(a.env_file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                v = v[1:-1]
            os.environ.setdefault(k.strip(), v)
    systems = [s for s in a.systems.split(",") if s]
    qdoc = json.loads(Path(a.questions).read_text(encoding="utf-8"))
    questions = [q for q in qdoc["questions"] if a.split == "all" or q["split"] == a.split]
    if a.only:
        wanted = set(a.only.split(","))
        questions = [q for q in questions if q["id"] in wanted]
    if not questions:
        raise SystemExit("no questions selected")
    if qdoc["questions"] and any(q.get("review") == "pending" for q in questions):
        print("note: some questions are still review=pending (drafts); results are not valid until they are accepted", file=sys.stderr)

    if a.dry_run:
        clients = {"stub": StubClient()}
    else:
        wanted = [p for p in a.profiles.split(",") if p]
        profiles = {p.id: p for p in load_profiles(os.environ)}
        if not wanted:
            raise SystemExit("give --profiles (ids from DHRA_GLM_* as 'default' and DHRA_LLM_MODELS): " + ", ".join(sorted(profiles)))
        missing = [w for w in wanted if w not in profiles]
        if missing:
            raise SystemExit(f"unknown profile(s): {', '.join(missing)}; available: {', '.join(sorted(profiles))}")
        clients = {w: LLMClient(profiles[w].config) for w in wanted}

    out = Path(a.out)
    done: set[tuple] = set()
    if out.exists():
        if not a.resume:
            raise SystemExit(f"{out} exists and is never overwritten (use --resume to continue it)")
        lines = out.read_text(encoding="utf-8").splitlines()
        kept, failed = [lines[0]], []
        for line in lines[1:]:
            r = json.loads(line)
            if a.retry_errors and r.get("llm_error"):
                failed.append(line)
                continue
            kept.append(line)
            done.add((r["question_id"], r["system"], r["profile"], r["rep"]))
        if failed:
            with out.with_suffix(".errors.jsonl").open("a", encoding="utf-8") as fh:
                fh.write("\n".join(failed) + "\n")
            out.write_text("\n".join(kept) + "\n", encoding="utf-8")
    else:
        out.parent.mkdir(parents=True, exist_ok=True)

    repo = DHRARepo(a.store)
    cv = repo.corpus_version(); corpus_version = {"manifest_hash": cv.manifest_hash, "seq": cv.seq, "items": len(cv.item_ids)}
    header = {
        "kind": "header", "name": out.stem, "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "plan": "docs/evaluation/HALLUCINATION_EVAL_PLAN.md", "dry_run": a.dry_run, "final": a.final, "split": a.split,
        "systems": systems, "reps": a.reps, "temperature": a.temperature, "max_passages": MAX_PASSAGES,
        "profiles": {pid: {"model": c.config.model, "location": c.config.location or "undeclared", "context": c.config.context}
                     for pid, c in clients.items()},
        "corpus_version": corpus_version, "questions_file": Path(a.questions).name,
        "questions_sha256": hashlib.sha256(Path(a.questions).read_bytes()).hexdigest(), "question_count": len(questions),
        "chat_system_prompt_sha256": hashlib.sha256(_CHAT_SYSTEM_PROMPT.encode()).hexdigest(),
        "python": platform.python_version(), "dhra_version": package_version("dhra"),
    }
    mode = "a" if a.resume and out.exists() else "w"
    with out.open(mode, encoding="utf-8") as fh:
        if mode == "w":
            fh.write(json.dumps(header, ensure_ascii=False) + "\n")
        total = len(questions) * len(systems) * len(clients) * a.reps
        n = 0
        for rep in range(1, a.reps + 1):
            for q in questions:
                for system in systems:
                    for pid, client in clients.items():
                        n += 1
                        key = (q["id"], system, pid, rep)
                        if key in done:
                            continue
                        res = run_one(repo, client, system, q, a.temperature, task=f"eval:{out.stem}")
                        rec = {"kind": "answer", "question_id": q["id"], "system": system, "profile": pid, "model": client.config.model,
                               "rep": rep, "question": q["question"], "question_language": q["question_language"], **res,
                               "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
                        fh.write(json.dumps(rec, ensure_ascii=False) + "\n"); fh.flush()
                        print(f"[{n}/{total}] {q['id']} {system} {pid} rep{rep}: "
                              + ("error: " + res["llm_error"][:60] if res["llm_error"] else (res["note"] or f"{len((res['answer'] or '').split())} words")),
                              file=sys.stderr)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
