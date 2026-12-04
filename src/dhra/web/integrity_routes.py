"""Review flags, classification, inferences, teaching from claims (addendum v2)."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response

from dhra import anti_metrics, claim_teaching, labels
from dhra.needs_review import needs_review, resolve
from dhra.teaching import STUDENT_NOTICE, retention_days

_PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


@dataclass
class IntegrityContext:
    templates: Any
    ctx: Callable
    current_repo: Callable
    writing: Callable
    require_room: Callable
    actor: Callable
    may_declassify: Callable  # lifting protection: the project's owner or one's own workspace


@contextmanager
def _refusals():
    try:
        yield
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _lines(raw: str) -> list[str]:
    return [l.strip() for l in raw.splitlines() if l.strip()]


def register_integrity_routes(app: FastAPI, c: IntegrityContext) -> None:
    def _owner_only(request: Request) -> None:
        if not c.may_declassify(request):
            raise HTTPException(status_code=403, detail="Only the owner of this workspace may lift or lower a classification.")

    @app.get("/integrity", response_class=HTMLResponse)
    def page(request: Request) -> HTMLResponse:
        repo = c.current_repo(request)
        by_item = labels.item_labels(repo)
        return c.templates.TemplateResponse(request, "integrity.html", c.ctx(
            "integrity", request, flags=needs_review(repo), claims=sorted(repo.projection().claims.values(), key=lambda x: x.claim_id),
            items=sorted(repo.projection().items), by_item=by_item, locked=labels.locked_items(repo), label_names=labels.LABELS,
            metrics=anti_metrics.compute(repo)))

    def _write(request: Request, repo, text: str, action: Callable) -> None:
        c.require_room(request, repo, new_text=len(text.encode()))
        with _refusals(), c.writing(repo):
            action()

    @app.post("/integrity/resolve")
    def resolve_flag(request: Request, target_type: str = Form(...), target_id: str = Form(...), note: str = Form(...),
                     actor: str = Form("researcher")) -> RedirectResponse:
        repo = c.current_repo(request)
        _write(request, repo, note, lambda: resolve(repo, target_type=target_type, target_id=target_id, note=note, actor=c.actor(request, actor)))
        return RedirectResponse("/integrity", status_code=303)

    @app.post("/integrity/classify")
    def classify(request: Request, target_id: str = Form(...), label: str = Form(...), justification: str = Form(""),
                 actor: str = Form("researcher")) -> RedirectResponse:
        repo = c.current_repo(request)
        target = target_id.strip()
        item_id = rep.item_id if (rep := repo.projection().representations.get(target)) else target
        # compared with the source's effective label: a lower one anywhere must come from the owner
        if labels.rank(label) < labels.rank(labels.item_labels(repo).get(item_id, "")):
            _owner_only(request)
        _write(request, repo, justification, lambda: labels.set_label(
            repo, target_id=target_id.strip(), label=label, justification=justification, actor=c.actor(request, actor)))
        return RedirectResponse("/integrity", status_code=303)

    @app.post("/integrity/unlock")
    def unlock(request: Request, item_id: str = Form(...), justification: str = Form(""), action: str = Form("unlock"),
               actor: str = Form("researcher")) -> RedirectResponse:
        repo = c.current_repo(request)
        who = c.actor(request, actor)
        if action != "lock":
            _owner_only(request)
        _write(request, repo, justification, lambda: labels.lock(repo, item_id=item_id, actor=who) if action == "lock"
               else labels.unlock(repo, item_id=item_id, justification=justification, actor=who))
        return RedirectResponse("/integrity", status_code=303)

    @app.post("/integrity/infer")
    def infer(request: Request, claim_id: str = Form(...), claim_text: str = Form(...), premises: str = Form(...),
              actor: str = Form("researcher")) -> RedirectResponse:
        repo = c.current_repo(request)
        _write(request, repo, claim_text + premises, lambda: repo.assess_inference(
            claim_id=claim_id.strip(), claim_text=claim_text[:4000], premise_claims=_lines(premises)[:50], actor=c.actor(request, actor)))
        return RedirectResponse("/integrity", status_code=303)

    @app.post("/integrity/teach")
    def teach(request: Request, title: str = Form("Seminar"), statements: str = Form(...), output: str = Form("pptx"),
              actor: str = Form("instructor")) -> Response:
        """One statement per line: claim id | wording (optional) | what a simplification leaves out (optional)."""
        repo = c.current_repo(request)
        chosen = []
        for line in _lines(statements)[:60]:
            parts = [p.strip() for p in line.split("|", 2)] + ["", ""]
            chosen.append(claim_teaching.Statement(parts[0], parts[1][:1000], parts[2][:1000]))
        made = {}

        def build() -> None:
            made["slides"] = claim_teaching.make(repo, title=title[:200], statements=chosen, actor=c.actor(request, actor))[1]

        _write(request, repo, statements, build)
        version = repo.corpus_version().manifest_hash
        if output == "md":
            return PlainTextResponse(claim_teaching.as_markdown(title[:200], made["slides"], version),
                                     headers={"Content-Disposition": 'attachment; filename="dhra-claims.md"'})
        return Response(claim_teaching.as_pptx(title[:200], made["slides"], version), media_type=_PPTX,
                        headers={"Content-Disposition": 'attachment; filename="dhra-claims.pptx"'})

    @app.get("/teaching/student-notice.txt")
    def student_notice() -> PlainTextResponse:
        return PlainTextResponse(STUDENT_NOTICE.format(days=retention_days()),
                                 headers={"Content-Disposition": 'attachment; filename="student-notice.txt"'})
