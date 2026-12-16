"""Screens for the evidence workflow: flow and status, miss audit, extraction table, citation support, text package.

Every page reads from the event log; the forms that write go through the same checks as the library functions
(reasons, places that resolve, a person's approval). Nothing here lets a model decide anything.
"""

from __future__ import annotations

import io
import json
import tempfile
import zipfile
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from dhra import extraction_table as table
from dhra import relations
from dhra import usability
from dhra.citation_support import HUMAN, MODEL, NONE, NOT_ASSESSED, Refused, check_support, decide, support_export
from dhra.flow import FlowInconsistent, build_flow
from dhra.llm import LLMError
from dhra.missed import miss_audit
from dhra.models import Locator
from dhra.voyant_export import export_texts
from dhra.web.discovery_routes import DiscoveryContext


def _locator(raw: str) -> Locator:
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4:
        raise ValueError("A place is item_id,rep_id,start,end.")
    try:
        return Locator(parts[0], parts[1], int(parts[2]), int(parts[3]))
    except ValueError as exc:
        raise ValueError("A place is item_id,rep_id,start,end.") from exc


def register_workflow_routes(app: FastAPI, d: DiscoveryContext) -> None:
    def write(request: Request, act, size: str, back: str) -> RedirectResponse:
        repo = d.current_repo(request)
        d.require_room(request, repo, new_text=len(size.encode()))
        try:
            with d.writing(repo):
                act(repo)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return RedirectResponse(back, status_code=303)

    # --- flow and status -------------------------------------------------------------------------

    @app.get("/flow", response_class=HTMLResponse)
    def flow_page(request: Request) -> Response:
        repo = d.current_repo(request)
        try:
            flow, problem = build_flow(repo), ""
        except FlowInconsistent as exc:
            flow, problem = None, str(exc)
        summary = usability.status_summary(repo) if flow else None
        return d.templates.TemplateResponse(request, "flow.html", d.ctx(
            "flow", request, flow=flow, problem=problem, summary=summary, steps=usability.first_run_steps(repo)))

    @app.get("/flow/texts.zip")
    def texts_zip(request: Request) -> Response:
        """The text package for tools such as Voyant, made on this server and sent to nobody else."""
        repo = d.current_repo(request)
        with tempfile.TemporaryDirectory() as tmp:
            export_texts(repo, tmp)
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
                for path in sorted(Path(tmp).rglob("*")):
                    if path.is_file() and path.name != "package.json":
                        z.writestr(zipfile.ZipInfo(path.relative_to(tmp).as_posix(), (1980, 1, 1, 0, 0, 0)), path.read_bytes())
        return Response(buffer.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": 'attachment; filename="dhra-texts.zip"'})

    # --- miss audit ------------------------------------------------------------------------------

    @app.get("/missed", response_class=HTMLResponse)
    def missed_page(request: Request, q: str = "") -> Response:
        repo = d.current_repo(request)
        q = " ".join(q.split())[:300]
        result = miss_audit(repo, q) if q else None
        return d.templates.TemplateResponse(request, "missed.html", d.ctx("missed", request, q=q, result=result))

    # --- extraction table ------------------------------------------------------------------------

    @app.get("/table", response_class=HTMLResponse)
    def table_page(request: Request) -> Response:
        repo = d.current_repo(request)
        return d.templates.TemplateResponse(request, "table.html", d.ctx(
            "table", request, columns=table.columns(repo), rows=table.rows(repo), kinds=table.KINDS))

    @app.get("/table.csv")
    def table_csv(request: Request) -> Response:
        return Response(table.export_csv(d.current_repo(request)), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="extraction-table.csv"'})

    @app.post("/table/columns")
    def table_columns(request: Request, columns: str = Form(...), actor: str = Form("researcher")) -> RedirectResponse:
        def parse() -> dict[str, str]:  # one "name:kind" per line
            found = {}
            for line in columns.splitlines():
                if line.strip():
                    name, _, kind = line.rpartition(":")
                    found[name.strip() or line.strip()] = kind.strip() if name else "text"
            return found
        return write(request, lambda repo: table.define(repo, parse(), actor=d.actor(request, actor)), columns, "/table")

    @app.post("/table/cell")
    def table_cell(request: Request, item_id: str = Form(...), column: str = Form(...), value: str = Form(...), place: str = Form(...),
                   proposed_by_model: bool = Form(False), actor: str = Form("researcher")) -> RedirectResponse:
        return write(request, lambda repo: table.set_cell(repo, item_id=item_id.strip(), column=column, value=value, locator=_locator(place),
                                                          actor=d.actor(request, actor), proposed_by_model=proposed_by_model),
                     value + place, "/table")

    @app.post("/table/approve")
    def table_approve(request: Request, cell_id: str = Form(...), actor: str = Form("researcher")) -> RedirectResponse:
        return write(request, lambda repo: table.approve_cell(repo, cell_id, actor=d.actor(request, actor)), cell_id, "/table")

    # --- citation support ------------------------------------------------------------------------

    def support_view(request: Request, results: list | None = None, problem: str = "", sentence: str = "", place: str = "",
                     status: int = 200, refusal: dict | None = None) -> Response:
        repo = d.current_repo(request)
        return d.templates.TemplateResponse(request, "support.html", d.ctx(
            "support", request, results=results, problem=problem, sentence=sentence, place=place, refusal=refusal,
            occurrences=relations.occurrences(repo), target_types=relations.TARGET_TYPES,
            labels={HUMAN: "support.human", MODEL: "support.model", NONE: "support.none", NOT_ASSESSED: "support.not_assessed"}),
            status_code=status)

    @app.get("/support", response_class=HTMLResponse)
    def support_page(request: Request) -> Response:
        return support_view(request)

    @app.post("/support/check", response_class=HTMLResponse)
    def support_check(request: Request, sentence: str = Form(...), place: str = Form(...), use_model: bool = Form(False)) -> Response:
        repo = d.current_repo(request)
        sentence = " ".join(sentence.split())[:2000]
        try:
            locator = _locator(place)
            repo.resolve(locator)
            try:
                client = d.llm(request) if use_model else None
            except HTTPException as exc:  # no model set up: say so on the page, not as raw JSON
                return support_view(request, problem="support.no_model_configured", sentence=sentence, place=place, status=exc.status_code)
            with d.writing(repo):
                results = check_support(repo, [(sentence, locator)], client=client)
        except ValueError as exc:
            return support_view(request, problem=str(exc), sentence=sentence, place=place, status=400)
        except LLMError as exc:  # includes a refusal because of classification: shown, nothing was sent
            return support_view(request, problem=str(exc), sentence=sentence, place=place, status=409)
        return support_view(request, results=results, sentence=sentence, place=place)

    @app.post("/support/decide")
    def support_decide(request: Request, sentence: str = Form(...), place: str = Form(...), supports: str = Form(...),
                       note: str = Form(""), actor: str = Form("researcher"), target_occurrence_id: str = Form(""),
                       target_type: str = Form(""), target_speaker: str = Form(""), relation_id: str = Form("")) -> Response:
        repo = d.current_repo(request)
        d.require_room(request, repo, new_text=len((sentence + note).encode()))
        try:
            with d.writing(repo):
                decide(repo, sentence=sentence, locator=_locator(place), supports=supports == "yes", actor=d.actor(request, actor),
                       note=note, target_occurrence_id=target_occurrence_id.strip(), target_type=target_type.strip(),
                       target_speaker=target_speaker, relation_id=relation_id.strip())
        except Refused as exc:  # said on the page, in the reader's language, with the next step
            return support_view(request, sentence=sentence, place=place, status=409, refusal=exc.verdict)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return RedirectResponse("/support", status_code=303)

    @app.get("/support/export.json")
    def support_export_json(request: Request) -> Response:
        """What may be passed on as supported, and what was held back (with reason codes), by the one rule. Sentences appear as
        hashes; no source text leaves here. Reading writes nothing: use the POST form to have the export recorded."""
        return JSONResponse(support_export(d.current_repo(request)))

    @app.post("/support/export.json")
    def support_export_logged(request: Request) -> Response:
        """The same export, recorded in the log (a small, bounded summary: counts and at most 50 held-back entries with codes)."""
        repo = d.current_repo(request)
        result = support_export(repo)
        held = [{"sentence_sha256": h["sentence_sha256"], "locator": h["locator"], "reasons": h["reasons"]} for h in result["held_back"][:50]]
        d.require_room(request, repo, new_text=len(json.dumps(held).encode()))
        with d.writing(repo):
            repo.events.append("support.exported", rule_version=result["rule_version"], allowed=len(result["allowed"]),
                               held_back_count=len(result["held_back"]), held_back=held)
        return JSONResponse(result)

    # --- who said what about which event --------------------------------------------------------

    def _model_available(request: Request) -> bool:
        try:
            d.llm(request)
        except HTTPException:
            return False
        return True

    def relations_view(request: Request, status: int = 200, problem: str = "") -> Response:
        repo = d.current_repo(request)
        return d.templates.TemplateResponse(request, "relations.html", d.ctx(
            "relations", request, occurrences=relations.occurrences(repo), recorded=list(relations.current(repo).values()),
            proposed=relations.proposals(repo), types=relations.TYPES, certainties=relations.CERTAINTY, acts=relations.SPEECH_ACTS,
            target_types=relations.TARGET_TYPES, problem=problem, model_available=_model_available(request)), status_code=status)

    @app.get("/relations", response_class=HTMLResponse)
    def relations_page(request: Request) -> Response:
        return relations_view(request)

    @app.post("/relations/occurrence")
    def relations_occurrence(request: Request, label: str = Form(...), date_from: str = Form(""), date_to: str = Form(""),
                             place_label: str = Form(""), actor: str = Form("researcher")) -> RedirectResponse:
        return write(request, lambda repo: relations.define_occurrence(repo, label=label, date_from=date_from, date_to=date_to,
                                                                      place_label=place_label, actor=d.actor(request, actor)),
                     label + place_label, "/relations")

    @app.post("/relations/record")
    def relations_record(request: Request, place: str = Form(...), type: str = Form(...), relation_id: str = Form(""), speaker: str = Form(""),
                         publication: str = Form(""), occurrence_id: str = Form(""), report_date: str = Form(""), speech_act: str = Form(""),
                         proposition: str = Form(""), certainty: str = Form(""), actor: str = Form("researcher")) -> RedirectResponse:
        return write(request, lambda repo: relations.record_relation(
            repo, locator=_locator(place), relation_id=relation_id.strip(), speaker=speaker, publication=publication,
            occurrence_id=occurrence_id.strip(), report_date=report_date, speech_act=speech_act, proposition=proposition,
            certainty=certainty, type=type, actor=d.actor(request, actor)), speaker + publication + proposition, "/relations")

    @app.post("/relations/withdraw")
    def relations_withdraw(request: Request, relation_id: str = Form(...), actor: str = Form("researcher")) -> RedirectResponse:
        return write(request, lambda repo: relations.withdraw_relation(repo, relation_id=relation_id.strip(), actor=d.actor(request, actor)),
                     relation_id, "/relations")

    @app.post("/relations/propose")
    def relations_propose(request: Request, place: str = Form(...), actor: str = Form("researcher")) -> Response:
        repo = d.current_repo(request)
        d.require_room(request, repo, new_text=4000)  # a proposal stores a short record; the cap is checked before the model is asked
        try:
            client = d.llm(request)
            with d.writing(repo):
                relations.propose(repo, client, _locator(place), actor=d.actor(request, actor))
        except HTTPException as exc:
            return relations_view(request, exc.status_code, "relations.no_model")
        except (ValueError, LLMError) as exc:
            return relations_view(request, 400, str(exc))
        return RedirectResponse("/relations", status_code=303)
