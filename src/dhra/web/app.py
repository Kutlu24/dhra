"""Local web UI -- DHRA_BUILD_SPEC.md section 12.

Server-rendered (Jinja2 + light vanilla JS, section 16 -- no heavy
frontend framework), runs on the researcher's own machine against their
own `DHRARepo`. This is the human-facing counterpart to
`dhra.mcp_server` (the agent-facing tool layer) -- same underlying
modules, different surface.

Section 12's mandatory/forbidden lists are enforced here, not just
described:
  - Evidence is always rendered above narrative; narrative never renders
    without evidence (response.py already refuses to build that
    Response at all).
  - Epistemic status is always a code (E1..E8) with its meaning in a
    `title` tooltip -- grep this file for `class="status-code"`; there
    is no other place a Status renders, so there is nowhere for a bare
    number to leak in as a stand-in for a judgement.
  - The bias report is part of the *same* template render as the
    aggregate buckets (`AggregateResponse.bias_report` is not optional),
    so there is no route that can return buckets without it.
  - Research decisions are never destructive: exclude/restore
    (reversible) and approve/deny (logged either way). The only delete
    routes are a signed-in person erasing their own data from their own
    store (a source, the drafts, the whole account) -- see dhra.erasure.

v2 nav (RESEARCH / SOURCES / AUDIT / TEACHING, see base.html) replaced a
flat 10-link list -- `/` is now a dashboard (was the search screen;
search moved to `/evidence`), and Research/Teaching split into separate
sections/routes (`/assistant` vs `/teaching`) instead of one page with
two columns.

Accounts (optional -- `accounts_dir=None` is single-tenant, unchanged
behaviour): every route resolves its own `DHRARepo` via `_current_repo
(request)` instead of closing over one shared `repo` directly. No
session/no accounts configured -> the shared `repo` (the public/guest
corpus, unchanged); a valid session -> that account's own, isolated
`DHRARepo` store. See `dhra.accounts`/`dhra.web.session`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import subprocess
import time
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from dhra import claim_answers, descent_candidates, second_look
from dhra.semantic import Embedder, SemanticError
from dhra.accounts import Account, AccountsError, AccountStore
from dhra.aggregate import aggregate_by_source
from dhra.annotation import add_annotation, annotations_for
from dhra.bias import compute_bias_report
from dhra.chat import answer as chat_answer, answer_style, check_turn, is_strict as chat_is_strict
from dhra.citation_support import approval_state, human_decisions
from dhra.citations import annotate as mark_unsourced, cited_statements
from dhra.disconfirm import propose_and_run_disconfirmation
from dhra.drafting import list_drafts
from dhra.evidence import search as evidence_search
from dhra import event_watch
from dhra.literature_watch import (
    LiteratureWatchError,
    add_watch_query,
    check_for_updates,
    dismiss_candidate,
    list_candidates,
    list_dismissed_candidates,
    list_watch_queries,
    remove_watch_query,
    restore_candidate,
)
from dhra.model_registry import GatewayTranscriber, ModelGatewayError, load_registry, registry_path_from_env, require_gateway, usable
from dhra.presentation import LANGUAGES as PRESENTATION_LANGUAGES, PresentationError, make_presentation
from dhra.importers import ingest_xml
from dhra.connections import ConnectionStore, local_secret, master_key, previous_master_key
from dhra.institution import institutional
from dhra import capabilities, orcid
from dhra.discovery.providers import enabled_providers
from dhra.interchange import standards
from dhra.rerank import RerankConfig
from dhra.semantic import EmbedConfig
from dhra.llm import LLMClient, LLMConfig, LLMError, LLMProfile, load_profiles
from dhra.models import ExclusionReason, Locator, Passage
from dhra.peer_review import review_paper
from dhra.provenance import claim_provenance
from dhra.repo import DHRARepo
from dhra.ocr import OCRError, load_ocr_profiles, prepare_image, tesseract_languages
from dhra.ocr_jobs import JobManager
from dhra import relations as relation_records
from dhra import source_roles
from dhra.projects import ProjectStore
from dhra.research_assistant import suggest_research_questions
from dhra.status import Status
from dhra.teaching import assess_paper_against_rubric, draft_exam_questions, draft_reading_list, purge_student_drafts, retention_days, student_work_allowed
from dhra.converter import ConverterError
from dhra.claim_compare import CompareError, compare_assessments
from dhra.needs_review import needs_review
from dhra.transcribe import text_budget
from dhra.web.auth_routes import AuthContext, forget_sign_in_flow, public_url_from_env_value, register_auth_routes
from dhra.roles import PATHS as ROLE_PATHS, ROLES, normalize as normalize_role
from dhra.web.discovery_routes import DiscoveryContext, register_discovery_routes
from dhra.web.workflow_routes import register_workflow_routes
from dhra.web.compliance_routes import ComplianceContext, register_compliance_routes, service_url
from dhra.web.integrity_routes import IntegrityContext, register_integrity_routes
from dhra.web.import_routes import ImportContext, is_admin, register_import_routes
from dhra.web.i18n import LANGUAGE_LABELS, LANGUAGE_NAMES, LANGUAGES, resolve_language, translate
from dhra.web.limits import Ledger, LimitedLLMClient, Limits, Refusal, Usage
from dhra.web.mailer import Mailer
from dhra.web.ocr_routes import OCRContext, register_ocr_routes
from dhra.web.scholarship_routes import ScholarshipContext, register_scholarship_routes
from dhra.web.tab_project import HEADER as _TAB_HEADER, TabProjectMiddleware
from dhra.web.team_routes import PROJECT_COOKIE, TeamContext, register_team_routes
from dhra.web.work_routes import WorkContext, register_work_routes
from dhra.web.agent_routes import AgentContext, register_agent_routes
from dhra.web.audio_routes import AudioContext, register_audio_routes
from dhra.web.model_access import may_use
from dhra.web.public_routes import register_public_routes
from dhra.web.read_only import NOTICE, ReadOnlyMiddleware, demo_interpreter_enabled, read_only
from dhra.web.oidc import OIDCClient, Provider, membership_gate, providers_from_env
from dhra.web.security import AttemptLimiter, SecurityConfig, SecurityMiddleware, client_ip, is_https, user_cookie_value
from dhra.web.session import (
    SESSION_COOKIE,
    SESSION_MAX_AGE,
    make_serializer,
    session_cookie_value,
    session_from_cookie,
    session_issued_at,
)
from dhra.transcribe import UnreadTranscriber
from dhra.trace import audit_narrative, trace_decisions, trace_raw, trace_summary
from dhra.variants import parse_variants, suggest_variants
from dhra.websearch import WebSearchClient, WebSearchConfig, WebSearchError

RESEARCH_DRAFT_KINDS = ("research_questions", "peer_review", "disconfirmation")
TEACHING_DRAFT_KINDS = ("exam_questions", "rubric_assessment", "reading_list")

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"

# UI-chrome translations only -- see dhra.web.i18n's module docstring for
# the exact scope boundary (never the corpus/evidence text, never the
# dynamically-generated domain text from dhra.evidence/bias/chat/etc.).
STATUS_MEANING_KEYS = {
    Status.ATTESTED: "status.attested",
    Status.CORROBORATED: "status.corroborated",
    Status.INFERRED: "status.inferred",
    Status.CONTESTED: "status.contested",
    Status.SINGLE_WITNESS: "status.single_witness",
    Status.UNSUPPORTED: "status.unsupported",
    Status.NEGATIVE: "status.negative",
    Status.OUT_OF_SCOPE: "status.out_of_scope",
}

STATUS_LABEL_KEYS = {
    Status.ATTESTED: "status_label.attested",
    Status.CORROBORATED: "status_label.corroborated",
    Status.INFERRED: "status_label.inferred",
    Status.CONTESTED: "status_label.contested",
    Status.SINGLE_WITNESS: "status_label.single_witness",
    Status.UNSUPPORTED: "status_label.unsupported",
    Status.NEGATIVE: "status_label.negative",
    Status.OUT_OF_SCOPE: "status_label.out_of_scope",
}

# UI-level grouping of the existing (more granular) ExclusionReason values
# into the 5 display buckets a researcher actually scans for -- not a
# change to the enum itself: events.jsonl is append-only, so past
# exclusion events' stored reason values are immutable history.
EXCLUSION_DISPLAY_GROUPS: dict[str, tuple[ExclusionReason, ...]] = {
    "duplicate": (ExclusionReason.DESCENT_CLUSTER_MEMBER,),
    "low_quality": (ExclusionReason.BELOW_QUALITY, ExclusionReason.BELOW_RELEVANCE, ExclusionReason.FORMAT_UNREADABLE),
    "outside_scope": (ExclusionReason.OUT_OF_DATE_RANGE, ExclusionReason.WRONG_LANGUAGE, ExclusionReason.DATE_UNRESOLVED),
    "acquisition_problem": (ExclusionReason.ACCESS_DENIED,),
    "other": (ExclusionReason.RESEARCHER_EXCLUDED,),
}
_REASON_TO_GROUP = {reason: group for group, reasons in EXCLUSION_DISPLAY_GROUPS.items() for reason in reasons}

LANGUAGE_COOKIE = "dhra_lang"
ROLE_COOKIE = "dhra_role"
LLM_COOKIE = "dhra_llm"


log = logging.getLogger(__name__)

_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "font-src 'self' data:; img-src 'self' data: blob:; media-src 'self' blob: data:; "
        "connect-src 'self' ws: wss:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'")
_MAX_METADATA_CHARS = 500


MAX_TURNS = 60            # of one conversation; the oldest fall away
MAX_TURN_PASSAGES = 8     # what the chat shows a model for one question
MAX_PASSAGE_CHARS = 4000  # longer than any passage the search returns
MAX_TURN_CHARS = 20_000


def _clean_history(raw: str) -> list[dict]:
    """The conversation travels through a hidden form field, so it is input
    like any other. Anything not shaped like a turn of this app is dropped.
    The checks do not travel with it: `_judge_turns` makes them again."""
    try:
        turns = json.loads(raw)
    except (ValueError, RecursionError):
        return []
    if not isinstance(turns, list):
        return []

    def text(value: object) -> str | None:
        return value if isinstance(value, str) else None

    clean: list[dict] = []
    for turn in turns[-MAX_TURNS:]:
        if not isinstance(turn, dict) or turn.get("role") not in ("user", "assistant"):
            continue
        evidence, seen = [], set()
        for p in turn.get("evidence") if isinstance(turn.get("evidence"), list) else []:
            loc = p.get("locator") if isinstance(p, dict) else None
            if (isinstance(loc, dict) and all(isinstance(loc.get(k), str) and loc[k].isalnum() for k in ("item_id", "rep_id"))
                    and all(type(loc.get(k)) is int for k in ("start", "end"))):
                key = tuple(loc[k] for k in ("item_id", "rep_id", "start", "end"))
                if key in seen or len(seen) >= MAX_TURN_PASSAGES or not 0 <= loc["start"] <= loc["end"] <= loc["start"] + MAX_PASSAGE_CHARS:
                    continue  # the page resolves every place again: only as many and as long as the chat itself makes
                seen.add(key)
                score = p.get("score")
                evidence.append({
                    "locator": {k: loc[k] for k in ("item_id", "rep_id", "start", "end")},
                    "text": text(p.get("text")) or "",
                    "score": score if isinstance(score, (int, float)) else None,
                    "rationale": text(p.get("rationale")),
                    "source_label": text(p.get("source_label")),
                })
        clean.append({
            "role": turn["role"], "text": (text(turn.get("text")) or "")[:MAX_TURN_CHARS] or None, "evidence": evidence,
            "absence_note": text(turn.get("absence_note")), "llm_error": text(turn.get("llm_error")),
            "search_error": text(turn.get("search_error")), "question": text(turn.get("question")) or "",
            "lang": turn["lang"] if turn.get("lang") in LANGUAGES else "en",
            "structured": claim_answers.clean(turn.get("structured")),
        })
    return clean


@contextmanager
def _readable_upload() -> Iterator[None]:
    """A file that cannot be read is the sender's problem to hear about, in
    words; the parser's own message stays on the server."""
    try:
        yield
    except FileNotFoundError as exc:  # the OCR program is not installed
        raise HTTPException(status_code=415, detail="Images cannot be read on this server (no OCR engine).") from exc
    except (ET.ParseError, subprocess.SubprocessError, ValueError, RecursionError) as exc:
        log.warning("upload rejected: %s", type(exc).__name__)
        raise HTTPException(status_code=400, detail="This file could not be read. Is it a valid PDF, XML or text file?") from exc


_SPEECH_PATH = re.compile(r"^/interpreter/(rooms/[^/]+/speak|tts)$")
_CHECK_PATHS = frozenset({"/events/check", "/updates/check"})
PROJECT_HEADER = _TAB_HEADER.decode()
_ALWAYS_ALLOWED = ("/projects", "/connections", "/jobs", "/account", "/logout", "/login", "/signup", "/password", "/auth", "/lang", "/llm")
_READER_POSTS = ("/projects", "/account", "/logout", "/login", "/lang", "/llm", "/connections", "/jobs", "/password", "/auth", "/meaning", "/interpreter", "/compliance")
_INLINE_BLOB_TYPES = frozenset({"image/png", "image/jpeg", "image/tiff", "image/gif", "image/webp",
                                "audio/wav", "audio/mpeg", "audio/ogg", "audio/flac", "audio/mp4", "audio/webm"})
_BLOB_EXT = {"application/pdf": ".pdf", "application/tei+xml": ".xml", "text/plain": ".txt"}


MAX_CLAIM_CHARS = 4000


def build_app(
    repo: DHRARepo,
    *,
    expected_languages: set[str] | None = None,
    demo_banner: str | None = None,
    accounts_dir: Path | None = None,
    session_secret: str | None = None,
    security: SecurityConfig | None = None,
    public_url: str | None = None,
    mailer: Mailer | None = None,
    sign_in_providers: dict[str, Provider] | None = None,
    oidc_client: OIDCClient | None = None,
    limits: Limits | None = None,
) -> FastAPI:
    security = security or SecurityConfig.from_env()
    mailer = mailer if mailer is not None else Mailer.from_env()
    sign_in_providers = sign_in_providers if sign_in_providers is not None else providers_from_env()
    public_url = public_url or os.environ.get("DHRA_PUBLIC_URL", "").strip() or None
    if accounts_dir is None:
        mailer, sign_in_providers = None, {}
    if mailer is not None or sign_in_providers:
        if public_url is None:
            raise ValueError("E-mail and external sign-in need DHRA_PUBLIC_URL (the site's address).")
        if not session_secret:
            raise ValueError("E-mail and external sign-in need a fixed DHRA_SESSION_SECRET.")
    if public_url is not None:
        public_url = public_url_from_env_value(public_url)
    # Free user names (no proof of who someone is) stay the default only while nothing better is configured.
    # DHRA_SIGNUP_USERNAME=0 keeps them off even before anything else is set up; =1 keeps them on beside it.
    username_choice = os.environ.get("DHRA_SIGNUP_USERNAME", "").strip()
    username_signup = username_choice == "1" or (username_choice != "0" and not (mailer or sign_in_providers))
    if security.require_auth and accounts_dir is None:
        raise ValueError("DHRA_REQUIRE_AUTH needs accounts enabled (set --accounts-dir / DHRA_ACCOUNTS_DIR).")
    if security.require_auth and not session_secret:
        raise ValueError("DHRA_REQUIRE_AUTH needs a fixed DHRA_SESSION_SECRET (a random per-process secret would log everyone out on every restart).")
    try:
        load_profiles()
    except ValueError as exc:
        raise ValueError(f"invalid LLM configuration: {exc}") from exc
    # No interactive API docs / schema: they hand out a free map of every route.
    app = FastAPI(title="DHRA", description="Digital Humanities Research Assistant -- local evidence browser",
                  docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        """Liveness only; no account, store, or provider details leave this endpoint."""
        return {"status": "ok"}

    @app.middleware("http")
    async def _security_headers(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        # Only this site's own code, styles and connections (the fonts come from Google Fonts). Inline script/style stay
        # allowed because the templates use them; what this stops is a planted external script, a form posting elsewhere,
        # plugins, and a <base> that re-points every relative link.
        response.headers.setdefault("Content-Security-Policy", _CSP)
        if not request.url.path.startswith("/static/") and (
            SESSION_COOKIE in request.cookies
            or request.url.path.startswith(("/login", "/password", "/signup", "/auth", "/account", "/admin"))
        ):
            # a shared computer or an intermediate cache must not keep someone's research,
            # nor a password form or a reset link that carries a live token in its URL
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.middleware("http")
    async def _readers_only_read(request: Request, call_next: Any) -> Response:
        if request.method not in ("GET", "HEAD", "OPTIONS") and projects is not None and (request.headers.get(PROJECT_HEADER) or request.cookies.get(PROJECT_COOKIE)):
            active = _active_project(request, _current_user(request))
            if active and active[1] == "reader" and not request.url.path.startswith(_READER_POSTS):
                return JSONResponse({"detail": "You can only read in this project."}, status_code=403)
        return await call_next(request)

    @app.middleware("http")
    async def _usage_limits(request: Request, call_next: Any) -> Response:
        if usage is not None and request.method == "POST":
            path = request.url.path.rstrip("/")
            kind = "speech" if _SPEECH_PATH.match(path) else "checks" if path in _CHECK_PATHS else None
            who, exempt = _who(request) if kind else ("", False)
            refusal = usage.counted(kind, who, exempt) if kind else None
            if refusal is not None:
                return JSONResponse({"detail": _refusal_text(request, refusal)}, status_code=429)
            # a full store takes nothing new; deleting, signing in and out stay possible
            if not path.startswith(_ALWAYS_ALLOWED) and not path.startswith("/interpreter"):
                refusal = usage.room(_current_repo(request), _who(request)[1])
                if refusal is not None:
                    return JSONResponse({"detail": _refusal_text(request, refusal)}, status_code=413)
            if kind:
                response = await call_next(request)
                # turned away without doing the work (no such room, bad language, too large ...): does not count.
                # A failure of the speech or translation service (5xx) does.
                if 400 <= response.status_code < 500:
                    usage.uncount(kind, who)
                return response
        return await call_next(request)

    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    app.add_middleware(SecurityMiddleware, config=security, is_authenticated=lambda h: _is_authenticated(h))
    templates.env.globals["status_meaning"] = lambda s, lang: translate(lang, STATUS_MEANING_KEYS.get(Status(s), ""))
    templates.env.globals["status_tone"] = lambda s: "warn" if Status(s) in (Status.CONTESTED, Status.UNSUPPORTED, Status.NEGATIVE) else "ok"
    templates.env.globals["status_label"] = lambda s, lang: translate(lang, STATUS_LABEL_KEYS.get(Status(s), ""))
    # the address of the stylesheet changes with its content, so no browser keeps an old look after an update
    stylesheet = Path(__file__).with_name("static") / "css" / "dhra.css"
    templates.env.globals["css_version"] = hashlib.sha256(stylesheet.read_bytes()).hexdigest()[:12]
    logo = stylesheet.parent.with_name("logo.svg")
    templates.env.globals["logo_version"] = hashlib.sha256(logo.read_bytes()).hexdigest()[:12]
    templates.env.globals["languages"] = LANGUAGES
    templates.env.globals["language_labels"] = LANGUAGE_LABELS
    templates.env.globals["language_names"] = LANGUAGE_NAMES
    _registry_path = registry_path_from_env()
    _registry_cache: dict[str, Any] = {}

    def _model_registry() -> list:
        """Empty when DHRA_MODELS_REGISTRY is unset or unreadable -- the
        model pickers then simply do not render (e.g. the Render demo)."""
        if _registry_path is None:
            return []
        if "entries" not in _registry_cache:
            try:
                _registry_cache["entries"] = load_registry(_registry_path)
            except (OSError, ValueError):
                _registry_cache["entries"] = []
        return _registry_cache["entries"]

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    # Simultaneous Interpreter: a separate live-speech tool (unrelated
    # domain, no code/data sharing with DHRA's own evidence/claims model),
    # mounted as its own sub-application rather than folded into DHRA's
    # routes/templates - it keeps its own FastAPI app, WebSocket rooms, and
    # frontend, just served under DHRA's own domain instead of a separate
    # Render deployment. See dhra/interpreter/frontend/index.html's `BASE`
    # constant for the corresponding frontend-side fix (it derives its API/
    # WebSocket paths from location.pathname so they resolve correctly
    # whether this ends up mounted here or served standalone).
    from dhra.interpreter import gpustack
    from dhra.interpreter.api.app import app as interpreter_app
    from dhra.interpreter.config import settings as interpreter_settings

    @app.middleware("http")
    async def institutional_gateway(request: Request, call_next: Any) -> Response:
        url = interpreter_settings.gpustack_base_url or ""
        if not (url and request.url.path.startswith("/interpreter") and institutional(url)):
            return await call_next(request)
        allowed = demo_interpreter or _may_use_model(_current_user(request), "interpreter", url)
        token = gpustack.permitted.set(allowed)
        try:
            return await call_next(request)
        finally:
            gpustack.permitted.reset(token)

    app.mount("/interpreter", interpreter_app)

    # --- Accounts (optional) ------------------------------------------------
    # `accounts_dir=None` (the default -- desktop.py never passes it, and
    # neither does any pre-existing caller) keeps every route's behaviour
    # byte-for-byte identical to before accounts existed: `_current_repo`
    # always returns the one shared `repo`. When set, a session cookie
    # (signed, see dhra.web.session) selects a per-account DHRARepo instead.
    account_store = AccountStore(accounts_dir) if accounts_dir is not None else None
    member_age_raw = os.environ.get("DHRA_MEMBER_SESSION_MAX_AGE", "0").strip()
    if not member_age_raw.isdigit():
        raise ValueError("DHRA_MEMBER_SESSION_MAX_AGE must be a whole number of seconds")
    member_session_max_age = int(member_age_raw)
    # single-user use (no accounts) has no limits
    usage = None if accounts_dir is None else Usage(limits or Limits.from_env(), Ledger(Path(accounts_dir) / "usage.json"))
    if usage is not None and account_store is not None:
        usage.tier_of = lambda who: "academic" if (a := account_store.get_by_id(who[2:])) is not None and a.academic else "student"
    _serializer = make_serializer(session_secret or secrets.token_urlsafe(32)) if account_store is not None else None
    _user_repos: dict[str, DHRARepo] = {}
    _project_repos: dict[str, DHRARepo] = {}
    projects = None if accounts_dir is None else ProjectStore(accounts_dir)
    ocr_jobs = JobManager()
    master = master_key(accounts_dir if accounts_dir is not None else repo.root)  # a broken setting stops the start
    previous_master = previous_master_key()
    demo = read_only(security.require_auth)
    demo_interpreter = demo_interpreter_enabled(security.require_auth)
    if demo:
        repo.visitors_only = True
        demo_banner = NOTICE  # an older banner text would promise what the demo no longer does
        mailer, sign_in_providers = None, {}
    # No accounts is not proof of one person: only a server that answers on this computer alone (no proxy, no
    # further names), or the operator saying so, makes its visitor the operator.
    only_here = bool(security.allowed_hosts) and not security.allowed_origins and not security.trust_proxy
    single_user = account_store is None and not demo and (only_here or os.environ.get("DHRA_SINGLE_USER", "").strip() == "1")
    load_ocr_profiles()  # a typo in the operator's configuration stops the start, not the first upload

    _login_limiter_user = AttemptLimiter(5, 15 * 60)    # failures per username
    _login_limiter_ip = AttemptLimiter(20, 15 * 60)     # failures per client address
    _signup_limiter = AttemptLimiter(5, 60 * 60)        # sign-up attempts per client address

    def _header_dict(request: Request) -> dict[str, str]:
        return {k.lower(): v for k, v in request.headers.items()}

    def _client_ip(request: Request) -> str:
        return client_ip(_header_dict(request), (request.client.host, 0) if request.client else None, security.trust_proxy, security.proxy_hops)

    def _user_from_cookie(value: str | None) -> Account | None:
        if account_store is None or _serializer is None or not value:
            return None
        session = session_from_cookie(_serializer, value)
        if session is None:
            return None
        return _session_account(*session, session_issued_at(_serializer, value))

    def _session_account(user_id: str, sid: str, issued: float) -> Account | None:
        if account_store is None or account_store.session_ended(user_id, sid):
            return None
        account = account_store.get_by_id(user_id)
        if account is not None and issued < account.sessions_valid_from:
            return None  # signed in before the password was changed or a sign-in method removed
        if (account is not None and member_session_max_age and membership_gate(account.identities, sign_in_providers or {})
                and time.time() - issued > member_session_max_age):
            return None  # a new SWITCH sign-in is needed to recheck current affiliation
        return account

    def _current_user(request: Request) -> Account | None:
        return _user_from_cookie(request.cookies.get(SESSION_COOKIE))

    def _is_authenticated(headers: dict[str, str]) -> bool:
        return _user_from_cookie(user_cookie_value(headers, SESSION_COOKIE)) is not None

    def _actor(request: Request, supplied: str) -> str:
        """The audit trail must name who really acted: a logged-in user's
        username wins over whatever the form field says."""
        user = _current_user(request)
        return user.username if user is not None else supplied

    def _who(request: Request) -> tuple[str, bool]:
        """(whom to count against, exempt from per-user limits)."""
        account = _current_user(request)
        if account is None:
            return f"ip:{_client_ip(request)}", False
        return f"u:{account.user_id}", usage.limits.exempts(account.user_id, account.email)  # type: ignore[union-attr]

    def _refusal_text(request: Request, refusal: Refusal) -> str:
        lang = resolve_language(request.cookies.get(LANGUAGE_COOKIE))
        return str(translate(lang, refusal.key, n=refusal.limit))

    def _writing(repo: DHRARepo) -> Any:
        return usage.writing(repo) if usage is not None else nullcontext()

    def _require_room(request: Request, repo: DHRARepo, **new: Any) -> None:
        if usage is not None and (refusal := usage.room(repo, _who(request)[1], **new)) is not None:
            raise HTTPException(status_code=413, detail=_refusal_text(request, refusal))

    def _active_project(request: Request, account: Account | None) -> tuple[str, str] | None:
        """(project id, role) the signed-in person is working in. The cookie
        only names a project; membership is checked on every request."""
        wanted = request.headers.get(PROJECT_HEADER) or request.cookies.get(PROJECT_COOKIE, "")  # the tab's address first
        if projects is None or account is None or not wanted:
            return None
        role = projects.role(wanted, account.user_id)
        return None if role is None else (wanted, role)

    def _project_repo(project_id: str) -> DHRARepo:
        if project_id not in _project_repos:
            _project_repos[project_id] = DHRARepo(projects.store_path(project_id))  # type: ignore[union-attr]
        return _project_repos[project_id]

    def _current_repo(request: Request) -> DHRARepo:
        """No accounts configured, or no valid session -> the shared
        `repo` (the public/guest corpus -- unauthenticated visitors keep
        using the site exactly as before accounts existed). A logged-in
        account -> that account's own store, lazily constructed once and
        cached per user id for the life of this process (DHRARepo
        construction is cheap -- two mkdirs and a touch -- but there's no
        reason to repeat it every request)."""
        account = _current_user(request)
        if account is None:
            return repo
        active = _active_project(request, account)
        return _project_repo(active[0]) if active else _repo_of(account)

    def _repo_of(account: Account) -> DHRARepo:
        if account.user_id not in _user_repos:
            _user_repos[account.user_id] = DHRARepo(account_store.user_store_path(account.user_id))  # type: ignore[union-attr]
        return _user_repos[account.user_id]

    def _forget_everywhere(user_id: str) -> None:
        if projects is not None:
            projects.forget_user(user_id)
        _forget_user(user_id)

    def _may_write(user_id: str, store: DHRARepo) -> bool:
        """Whether this account may still add to that store (its own always)."""
        project_id = next((pid for pid, r in _project_repos.items() if r is store), None)
        return project_id is None or projects.role(project_id, user_id) in ("owner", "editor")  # type: ignore[union-attr]

    def _cookie_secure(request: Request) -> bool:
        if security.cookie_secure is not None:
            return security.cookie_secure
        return is_https(_header_dict(request), request.url.scheme, security.trust_proxy)

    def _set_session_cookie(resp: RedirectResponse, account: Account, request: Request) -> RedirectResponse:
        if _serializer is None:
            raise RuntimeError("sessions require a configured account store")
        resp.set_cookie(
            SESSION_COOKIE,
            session_cookie_value(_serializer, account.user_id),
            max_age=SESSION_MAX_AGE,
            httponly=True,
            samesite="lax",
            secure=_cookie_secure(request),
        )
        return resp

    def _ctx(active: str, request: Request, *, lang: str | None = None, **extra: Any) -> dict[str, Any]:
        """`lang=None` (every pre-existing call site): derived from the
        `dhra_lang` cookie, as before -- one URL, language picked client-side.
        `lang=<code>` (the content routes below): the URL itself is the
        language -- real, distinct, crawlable pages per language, which a
        cookie-only switch can never give a search engine (it never sends
        cookies, so it would only ever see English)."""
        if lang is None:
            lang = resolve_language(request.cookies.get(LANGUAGE_COOKIE))
        segments = request.url.path.split("/", 2)
        first_segment = segments[1] if len(segments) > 1 else ""
        lang_url_based = first_segment in LANGUAGES
        if lang_url_based:
            rest = "/" + (segments[2] if len(segments) > 2 else "")
            lang_urls = {code: f"/{code}{rest}" for code in LANGUAGES}
        else:
            lang_urls = {code: f"/lang/{code}" for code in LANGUAGES}
        current_repo = _current_repo(request)
        return {
            "active": active,
            "corpus_version": current_repo.corpus_version().manifest_hash[:12],
            "demo_banner": demo_banner,
            "lang": lang,
            "lang_urls": lang_urls,
            "lang_url_based": lang_url_based,
            "t": lambda key, **kw: translate(lang, key, **kw),
            "current_user": _current_user(request),
            "accounts_enabled": account_store is not None,
            "active_project": ((projects.get(p[0]).name, p[1]) if (p := _active_project(request, _current_user(request))) else None),
            "compliance_here": bool(service_url()),
            "can_mail_report": mailer is not None and bool(getattr(_current_user(request), "email", None)),
            "admin": account_store is not None and is_admin(_current_user(request)),
            "sign_in_providers": [] if account_store is None else [(p.id, p.label) for p in sign_in_providers.values()],
            "email_signup": mailer is not None,
            "username_signup": username_signup,
            "llm_profiles": [(p.id, p.label) for p in _allowed_profiles(request)],
            # only a choice can be "gone"; without one the menu asks to choose
            "llm_unavailable": _choice_unavailable(request) if request.cookies.get(LLM_COOKIE) else "",
            "llm_selected": (_selected_profile(request).id if _selected_profile(request) else ""),
            "htr_models": usable(_model_registry(), "htr"),
            "llm_models": usable(_model_registry(), "llm"),
            **extra,
        }

    def _valid_lang(lang: str) -> str:
        if lang not in LANGUAGES:
            raise HTTPException(status_code=404, detail="unknown language")
        return lang

    def _safe_back(request: Request) -> str:
        dest = "/"
        ref = urlsplit(request.headers.get("referer") or "")
        if ref.netloc and ref.netloc.lower() == request.headers.get("host", "").lower() and ref.path.startswith("/") and not ref.path.startswith("//"):
            dest = ref.path + (f"?{ref.query}" if ref.query else "")
        return dest

    @app.get("/lang/{code}")
    def set_language(code: str, request: Request) -> RedirectResponse:
        # Only ever bounce back to a path on this site: the Referer is chosen
        # by whichever page linked here, so redirecting to it verbatim
        # would be an open redirect.
        resp = RedirectResponse(_safe_back(request), status_code=303)
        resp.set_cookie(LANGUAGE_COOKIE, resolve_language(code), max_age=60 * 60 * 24 * 365, samesite="lax")
        return resp

    @app.post("/llm/select")
    def select_llm(request: Request, profile: str = Form(...)) -> RedirectResponse:
        if profile not in {p.id for p in _allowed_profiles(request)}:
            raise HTTPException(status_code=400, detail="unknown model")
        resp = RedirectResponse(_safe_back(request), status_code=303)
        resp.set_cookie(LLM_COOKIE, profile, max_age=60 * 60 * 24 * 365, httponly=True, samesite="lax", secure=_cookie_secure(request))
        return resp

    # --- Signup / login / logout --------------------------------------------

    def _require_signup_open() -> None:
        if security.signup_closed:
            raise HTTPException(status_code=403, detail="Sign-up is closed on this deployment; ask an administrator for an account.")

    def _require_accounts() -> AccountStore:
        if account_store is None:
            raise HTTPException(status_code=404, detail="Accounts are not enabled on this deployment.")
        return account_store

    @app.get("/signup", response_class=HTMLResponse)
    def signup_form(request: Request) -> HTMLResponse:
        _require_accounts()
        _require_signup_open()
        return templates.TemplateResponse(request, "signup.html", _ctx("", request, error=None))

    @app.post("/signup", response_model=None)
    def signup_submit(
        request: Request, username: str = Form(...), password: str = Form(...), password_confirm: str = Form(...)
    ) -> HTMLResponse | RedirectResponse:
        store = _require_accounts()
        _require_signup_open()
        if not username_signup:
            raise HTTPException(status_code=403, detail="Sign up with an e-mail address or an external account.")
        ip_key = _client_ip(request)
        if _signup_limiter.blocked(ip_key):
            return templates.TemplateResponse(request, "signup.html", _ctx("", request, error="Too many sign-up attempts. Please try again later."), status_code=429, headers={"Retry-After": str(_signup_limiter.retry_after(ip_key))})
        _signup_limiter.record(ip_key)
        if password != password_confirm:
            return templates.TemplateResponse(request, "signup.html", _ctx("", request, error="Passwords don't match."))
        if "@" in username:  # an address belongs to whoever can prove they read its mail
            return templates.TemplateResponse(request, "signup.html", _ctx("", request, error="A user name cannot contain @."))
        lang = resolve_language(request.cookies.get(LANGUAGE_COOKIE))
        try:
            with usage.new_account() as allowed:  # type: ignore[union-attr]  # accounts are enabled here
                if not allowed:
                    return templates.TemplateResponse(request, "signup.html", _ctx("", request, error=str(translate(lang, "auth.signup_limit"))), status_code=429)
                account = store.create_account(username, password)
        except AccountsError as exc:
            return templates.TemplateResponse(request, "signup.html", _ctx("", request, error=str(exc)))
        return _set_session_cookie(RedirectResponse("/", status_code=303), account, request)

    @app.get("/login", response_class=HTMLResponse)
    def login_form(request: Request) -> HTMLResponse:
        _require_accounts()
        return templates.TemplateResponse(request, "login.html", _ctx("", request, error=None))

    @app.post("/login", response_model=None)
    def login_submit(request: Request, username: str = Form(...), password: str = Form(...)) -> HTMLResponse | RedirectResponse:
        store = _require_accounts()
        # counted per account, however it was typed (address or user name)
        found = store.find_login(username)
        user_key = f"user:{found.user_id}" if found is not None else f"name:{username.strip().lower()}"
        ip_key = f"ip:{_client_ip(request)}"
        if _login_limiter_user.blocked(user_key) or _login_limiter_ip.blocked(ip_key):
            wait = max(_login_limiter_user.retry_after(user_key), _login_limiter_ip.retry_after(ip_key))
            return templates.TemplateResponse(
                request, "login.html", _ctx("", request, error="Too many failed attempts. Please wait a few minutes and try again."),
                status_code=429, headers={"Retry-After": str(wait)},
            )
        try:
            account = store.authenticate(username, password)
        except AccountsError as exc:
            _login_limiter_user.record(user_key)
            _login_limiter_ip.record(ip_key)
            log.warning('{"event":"login_failed"}')
            return templates.TemplateResponse(request, "login.html", _ctx("", request, error=str(exc)))
        _login_limiter_user.reset(user_key)
        if gate := membership_gate(account.identities, sign_in_providers or {}):
            allowed = {d for pid in gate for d in sign_in_providers[pid].affiliations} - {"*"}
            lang = resolve_language(request.cookies.get(LANGUAGE_COOKIE))
            refused = str(translate(lang, "auth.not_member", allowed=", ".join(sorted(allowed)) or "SWITCH").unescape())
            return templates.TemplateResponse(request, "login.html", _ctx("", request, error=refused), status_code=403)
        return _set_session_cookie(RedirectResponse("/", status_code=303), account, request)

    @app.post("/logout")
    def logout(request: Request) -> RedirectResponse:
        resp = RedirectResponse("/", status_code=303)
        session = session_from_cookie(_serializer, request.cookies.get(SESSION_COOKIE)) if _serializer is not None else None
        if session is not None and account_store is not None:
            # sessions are stateless: end the signed (user, session id) so every spelling of the cookie stops working
            account_store.end_session(*session, time.time() + SESSION_MAX_AGE)
        resp.delete_cookie(SESSION_COOKIE, secure=_cookie_secure(request), httponly=True, samesite="lax")
        forget_sign_in_flow(resp)
        return resp

    def _forget_user(user_id: str) -> None:
        _user_repos.pop(user_id, None)
        usage.ledger.forget(f"u:{user_id}")  # type: ignore[union-attr]

    if account_store is not None:
        register_auth_routes(app, AuthContext(
            store=account_store, secret=session_secret or secrets.token_urlsafe(32), templates=templates, ctx=_ctx,
            current_user=_current_user,
            signed_in_at=lambda r: session_issued_at(_serializer, r.cookies[SESSION_COOKIE]),
            session_id=lambda r: session_from_cookie(_serializer, r.cookies[SESSION_COOKIE])[1],
            session_alive=_session_account,
            start_session=_set_session_cookie,
            lang=lambda r: resolve_language(r.cookies.get(LANGUAGE_COOKIE)),
            client_ip=_client_ip, cookie_secure=_cookie_secure,
            user_repo=lambda account: _repo_of(account),
            forget_user=_forget_everywhere,
            usage=usage,
            signup_closed=security.signup_closed, public_url=public_url, mailer=mailer,
            providers=sign_in_providers, oidc=oidc_client or OIDCClient(),
        ))

    # --- Dashboard (was the empty state of search.html; search itself is
    # now /evidence -- see doc review: the homepage should read as a
    # research workspace, not a bare search box) --------------------------

    def _page_paths() -> set[str]:
        """The pages this deployment has (the project pages exist only with accounts), so a path never links to a 404."""
        found = {getattr(r, "path", "") for r in app.routes}
        return found if account_store is not None else found - {"/projects"}  # the route exists but answers 404 without accounts

    def _dashboard_page(request: Request, lang: str | None) -> HTMLResponse:
        repo = _current_repo(request)
        projection = repo.projection()
        claims = list(projection.claims.values())
        n_contested = sum(1 for c in claims if c.status == Status.CONTESTED)
        recent = list(reversed(audit_narrative(repo.events)[-8:]))
        chosen = normalize_role(request.query_params.get("role"))  # a choice made now: a cookie only, never a write to an account
        user = _current_user(request)
        role = chosen or (user.role if user is not None and user.role else "") or normalize_role(request.cookies.get(ROLE_COOKIE))
        response = templates.TemplateResponse(
            request,
            "dashboard.html",
            _ctx(
                "overview",
                request,
                lang=lang,
                n_sources=len(projection.active_item_ids()),
                n_claims=len(claims),
                n_contested=n_contested,
                recent=recent,
                role=role,
                roles=ROLES,
                role_path=tuple(step for step in ROLE_PATHS.get(role, ()) if step[0] in _page_paths()),
            ),
        )
        if chosen and user is None:  # signed in, the account decides and a link must not leave a cookie behind; a preference, not a credential: no secure/httponly secret is needed, but it is not readable by scripts
            response.set_cookie(ROLE_COOKIE, chosen, max_age=60 * 60 * 24 * 365, samesite="lax", httponly=True)
        return response

    @app.post("/role")
    def set_role(request: Request, role: str = Form(...)) -> RedirectResponse:
        """Keeps the role with a signed-in account so that it follows the person. A POST, so the origin check that
        guards every change applies; a link or image on another site cannot make it."""
        chosen = normalize_role(role)
        if not chosen:
            raise HTTPException(status_code=400, detail="unknown role")
        user = _current_user(request)
        if user is not None and account_store is not None:
            account_store.set_role(user.user_id, chosen)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(ROLE_COOKIE, chosen, max_age=60 * 60 * 24 * 365, samesite="lax", httponly=True)
        return response

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request) -> HTMLResponse:
        return _dashboard_page(request, lang=None)

    @app.get("/{lang}/", response_class=HTMLResponse)
    def home_lang(request: Request, lang: str) -> HTMLResponse:
        lang = _valid_lang(lang)
        resp = _dashboard_page(request, lang=lang)
        resp.set_cookie(LANGUAGE_COOKIE, lang, max_age=60 * 60 * 24 * 365, samesite="lax")
        return resp

    # --- Evidence search (section 12: evidence above, narrative below;
    # was search.html's q-driven view) -------------------------------------

    def _evidence_page(request: Request, q: str | None, lang: str | None, *, suggestions: list[str] | None = None,
                       error: str = "", status: int = 200) -> HTMLResponse:
        repo = _current_repo(request)
        response = None
        picked = request.query_params.getlist("v")
        variants = parse_variants("\n".join([request.query_params.get("variants", ""), *picked]), exclude=q or "")
        if q and suggestions is None and not error:
            response = evidence_search(repo, q, variants=variants or None)
        return templates.TemplateResponse(request, "evidence.html", _ctx(
            "evidence", request, lang=lang, q=q or "", response=response, variants=variants, suggestions=suggestions or [],
            error=error, llm_configured=_llm_client_or_none(request) is not None), status_code=status)

    @app.post("/evidence/variants", response_class=HTMLResponse)
    def evidence_variants(request: Request, q: str = Form("")) -> HTMLResponse:
        client = _require_llm(request, "routine")
        if not q.strip():
            return _evidence_page(request, q, None, error="Enter a search term first.", status=400)
        try:
            found = suggest_variants(_current_repo(request), client, q.strip())
        except LLMError as exc:
            return _evidence_page(request, q, None, error=str(exc), status=502)
        return _evidence_page(request, q, None, suggestions=found, error="" if found else "The model proposed no variants.")

    @app.get("/evidence", response_class=HTMLResponse)
    def evidence_page(request: Request, q: str | None = None) -> HTMLResponse:
        return _evidence_page(request, q, lang=None)

    @app.get("/{lang}/evidence", response_class=HTMLResponse)
    def evidence_page_lang(request: Request, lang: str, q: str | None = None) -> HTMLResponse:
        lang = _valid_lang(lang)
        resp = _evidence_page(request, q, lang=lang)
        resp.set_cookie(LANGUAGE_COOKIE, lang, max_age=60 * 60 * 24 * 365, samesite="lax")
        return resp

    @app.get("/robots.txt", response_class=Response)
    def robots_txt(request: Request) -> Response:
        origin = f"{request.url.scheme}://{request.url.netloc}"
        return Response(f"User-agent: *\nAllow: /\n\nSitemap: {origin}/sitemap.xml\n", media_type="text/plain")

    @app.get("/sitemap.xml", response_class=Response)
    def sitemap_xml(request: Request) -> Response:
        origin = f"{request.url.scheme}://{request.url.netloc}"
        # single-language pages (cookie-switched only, not worth a separate
        # crawlable URL per language)
        single_lang_paths = ["/events", "/ingest", "/claims", "/aggregate", "/exclusions", "/trace", "/sources", "/teaching"]
        # real per-language URLs -- these are what actually let Google index
        # the German/French content separately, which a cookie never could
        content_paths = [
            "/", "/chat", "/tutorial", "/assistant", "/updates", "/evidence",
            "/how-it-works", "/about", "/evidence-based-research",
            "/digital-humanities-research", "/research-assistant", "/claims-and-evidence",
            "/digital-humanities-ai", "/historical-document-research", "/documentation", "/blog", "/welcome",
            "/privacy", "/terms",
        ]
        # One canonical loc per page (no trailing slashes anywhere in this
        # app's routes), deduplicated across the two lists. The interpreter
        # is deliberately excluded: any URL under /interpreter is the
        # mounted sub-app's own (a live-speech demo utility, not content).
        all_paths = set(single_lang_paths) | {f"/{code}{p}" for code in LANGUAGES for p in content_paths}
        urls = "".join(f"<url><loc>{origin}{p}</loc></url>" for p in sorted(all_paths))
        xml = '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + urls + '</urlset>'
        return Response(xml, media_type="application/xml")

    def _llm_profiles() -> list[LLMProfile]:
        """Configured models (DHRA_GLM_* as `default` + DHRA_LLM_MODELS).
        A broken DHRA_LLM_MODELS must not take every page down at request
        time: it is validated at startup (below) and degrades to "none"."""
        try:
            return load_profiles()
        except ValueError:
            return []

    def _allowed_profiles(request: Request) -> list[LLMProfile]:
        account = _current_user(request)
        if demo:
            return []
        server = [p for p in _llm_profiles() if _may_use_model(account, p.id, p.config.base_url, p.config.location)]
        return server + _own_profiles(request)

    def _may_use_model(account: Account | None, model_id: str, base_url: str, location: str = "") -> bool:
        return may_use(model_id, account, sign_in_providers or {}, base_url=base_url, location=location, single_user=single_user)

    def _connection_store(request: Request) -> ConnectionStore | None:
        """None where keys must not be kept: on a server with accounts, for
        visitors who are not signed in and as long as no master key is set up."""
        if account_store is not None:
            account = _current_user(request)
            if account is None or master is None:
                return None
            return ConnectionStore(_repo_of(account).root, master, (previous_master or "", session_secret or "",
                                                                      os.environ.get("DHRA_SESSION_SECRET_PREVIOUS", "")))
        try:
            local = master or session_secret or local_secret(repo.root)
        except OCRError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return ConnectionStore(repo.root, local, (previous_master or "", session_secret or ""))

    def _own_profiles(request: Request) -> list[LLMProfile]:
        if os.environ.get("DHRA_BYOK_POLICY", "allow").strip().lower() == "disabled":
            return []
        if (account_store is not None and (_current_user(request) is None or master is None)):
            return []
        try:
            store = _connection_store(request)
            connections = store.list() if store is not None else []
        except (HTTPException, ValueError, OSError, KeyError):
            return []
        # the listing needs no key: it is read only when the model is actually asked
        return [LLMProfile(f"own:{c.id}", f"{c.label} ({c.model}, own key)",
                           LLMConfig(c.base_url, "", c.model, profile=f"own:{c.id}", location="external")) for c in connections]

    def _route(request: Request, task: str) -> tuple[LLMProfile | None, str]:
        """The cookie only carries an id, matched against what this person may
        use. A choice that is not (or no longer) available selects nothing:
        another model, possibly at another provider, must never stand in
        silently. Which model a task goes to is the operator's assignment
        (dhra.capabilities). Backend addresses and keys never leave the server."""
        profile, why = capabilities.route(task, _allowed_profiles(request), _llm_profiles(), request.cookies.get(LLM_COOKIE) or "")
        return profile, why

    def _selected_profile(request: Request, task: str = "reasoning") -> LLMProfile | None:
        return _route(request, task)[0]

    def _choice_unavailable(request: Request, task: str = "reasoning") -> str:
        """The translation key saying why the chosen model cannot serve, or ""."""
        profile, why = _route(request, task)
        if profile is not None or not _allowed_profiles(request):
            return ""
        return why if why != "models.llm_gone" or request.cookies.get(LLM_COOKIE) else ""

    def _llm_client_or_none(request: Request, task: str = "reasoning") -> LLMClient | None:
        profile = _selected_profile(request, task)
        if profile is None:
            return None
        if profile.id.startswith("own:"):  # the person's own account pays; the server's budget is not touched
            try:
                return _connection_store(request).llm_client(profile.id[4:], profile.id)  # type: ignore[union-attr]
            except OCRError:
                return None
        if usage is None:
            return LLMClient(profile.config)

        def ask(characters: int, estimated_tokens: int) -> str | None:
            active = _active_project(request, _current_user(request))
            refusal = usage.llm(*_who(request), characters=characters, estimated_tokens=estimated_tokens,
                                project_id=active[0] if active else None)
            return None if refusal is None else _refusal_text(request, refusal)

        return LimitedLLMClient(profile.config, ask, usage.model_slot, lambda: usage.pause(*_who(request)))

    def _websearch_client_or_none() -> WebSearchClient | None:
        try:
            return WebSearchClient(WebSearchConfig.from_env())
        except WebSearchError:
            return None

    # --- Chat (grounded: no evidence, no LLM call, no answer -- I10's
    # spirit, applied to a conversational surface). Stateless on the
    # server -- see dhra.chat's module docstring for why a public,
    # accountless demo deployment needs that. ------------------------------

    def _quota_row(request: Request) -> dict | None:
        """Today's model requests of the signed-in person against their tier's share, for the line under the chat."""
        if usage is None or _current_user(request) is None:
            return None
        who, exempt = _who(request)
        snapshot = usage.snapshot(who, exempt)
        row = snapshot["rows"][0]
        return {**row, "tier": snapshot["tier"], "resets": snapshot["resets"]} if row["soft"] else None

    def _chat_page(request: Request, lang: str | None) -> HTMLResponse:
        return templates.TemplateResponse(
            request, "chat.html", _ctx("chat", request, lang=lang, history=[], history_json="[]", quota_row=_quota_row(request),
                                       llm_configured=_llm_client_or_none(request) is not None)
        )

    @app.get("/chat", response_class=HTMLResponse)
    def chat_get(request: Request) -> HTMLResponse:
        return _chat_page(request, lang=None)

    @app.get("/{lang}/chat", response_class=HTMLResponse)
    def chat_get_lang(request: Request, lang: str) -> HTMLResponse:
        lang = _valid_lang(lang)
        resp = _chat_page(request, lang=lang)
        resp.set_cookie(LANGUAGE_COOKIE, lang, max_age=60 * 60 * 24 * 365, samesite="lax")
        return resp

    @app.post("/chat", response_class=HTMLResponse)
    def chat_post(request: Request, message: str = Form(...), history_json: str = Form("[]"), llm_model_id: str = Form("")) -> HTMLResponse:
        repo = _current_repo(request)
        history = _clean_history(history_json)
        client = _llm_client_or_none(request)
        model_error = None
        if why := _choice_unavailable(request):
            model_error = str(translate(resolve_language(request.cookies.get(LANGUAGE_COOKIE)), why))
        if llm_model_id:
            # A registry model was chosen: never answer with a different
            # model than the one asked for -- degrade to evidence-only and
            # say why.
            if not any(m.id == llm_model_id for m in usable(_model_registry(), "llm")):
                llm_model_id, model_error = "", "unknown or disabled model"
            else:
                try:
                    require_gateway()
                except ModelGatewayError as exc:
                    client, model_error = None, str(exc)
        lang = resolve_language(request.cookies.get(LANGUAGE_COOKIE))
        result = chat_answer(repo, client, question=message, history=history, lang=lang, style=answer_style())

        # Evidence-first cards need score/rationale/source alongside the
        # excerpt -- Passage already carries all three, this just stops
        # dropping them on the way into the round-tripped history JSON.
        projection = repo.projection()
        evidence_dicts = [
            {
                "text": p.text,
                "locator": {"item_id": p.locator.item_id, "rep_id": p.locator.rep_id, "start": p.locator.start, "end": p.locator.end},
                "score": p.score,
                "rationale": p.rationale,
                "source_label": projection.items[p.locator.item_id].acquisition.source_id if p.locator.item_id in projection.items else None,
            }
            for p in result.evidence
        ]
        new_turns = [
            {"role": "user", "text": message},
            {"role": "assistant", "text": result.answer, "evidence": evidence_dicts, "absence_note": result.absence_note, "llm_error": result.llm_error, "search_error": result.search_error, "state": result.state,
             "question": message, "lang": lang, "structured": result.structured},
        ]
        return _chat_answer_page(request, repo, history + new_turns, configured=client is not None or model_error is not None,
                                 model_error=model_error, selected=llm_model_id)

    def _judge_turns(repo: DHRARepo, turns: list[dict], strict: bool) -> list[dict]:
        """Each model answer with its checks, made anew from the answer and the sources as they are now. An earlier answer keeps
        its warnings when the conversation goes on, and a check that came back through the form is never believed."""
        out, decisions = [], human_decisions(repo)
        for turn in turns:
            if turn["role"] != "assistant" or not turn.get("text"):
                out.append(turn)
                continue
            passages = []
            for p in turn["evidence"]:
                locator = Locator(**p["locator"])
                try:
                    passages.append(Passage(locator=locator, text=repo.resolve(locator).text, score=0.0, rationale=""))
                except ValueError:  # the source is gone: nothing can rest on it any more
                    continue
            structured, places = turn.get("structured"), {claim_answers.place(p): p.locator for p in passages}
            check = check_turn(repo, turn["text"], structured, passages, question=turn.get("question", ""), lang=turn.get("lang", "en"))
            for row in check.get("rows", []):
                locator = places.get(row["place"])
                row["form_place"] = f"{locator.item_id},{locator.rep_id},{locator.start},{locator.end}" if locator else ""
                row["approval"] = approval_state(repo, row["claim"], locator, decisions)[0] if locator else ""
            out.append({**turn, "check": check, "strict": strict, "segments": None if structured else mark_unsourced(turn["text"]),
                        "problem": bool(check["unknown"] or check["unverified_quotes"])})
        return out

    def _chat_answer_page(request: Request, repo: DHRARepo, turns: list[dict], *, configured: bool, model_error: str | None = None,
                          selected: str = "", second: dict | None = None, second_error: str = "") -> HTMLResponse:
        strict = chat_is_strict(getattr(_selected_profile(request), "id", "") if configured else "")
        return templates.TemplateResponse(
            request,
            "chat.html",
            _ctx("chat", request, history=_judge_turns(repo, turns, strict), history_json=json.dumps(turns), quota_row=_quota_row(request), source_roles=source_roles.roles(repo), llm_configured=configured, model_error=model_error, selected_llm_model=selected,
                 second=second, second_error=second_error),
        )

    @app.post("/chat/second-look", response_class=HTMLResponse)
    def chat_second_look(request: Request, history_json: str = Form("[]"), turn: int = Form(...)) -> HTMLResponse:
        """A model reads the claims of one answer beside their passages and says which to check first (`dhra.second_look`). It is
        asked only when the person presses the button, and nothing it says is recorded as support."""
        repo = _current_repo(request)
        turns = _clean_history(history_json)
        if not 0 <= turn < len(turns) or not turns[turn].get("text"):
            raise HTTPException(status_code=400, detail="There is no such answer in this conversation.")
        client = _llm_client_or_none(request)
        if client is None:
            return _chat_answer_page(request, repo, turns, configured=False, second_error="second.no_model")
        judged = _judge_turns(repo, turns, False)[turn]
        pairs = _claims_with_places(judged)[:second_look.MAX_PAIRS]
        if not pairs:
            return _chat_answer_page(request, repo, turns, configured=True, second_error="second.nothing")
        try:
            found = second_look.look(repo, client, pairs)
        except LLMError as exc:  # the backend failed, a limit was reached, or the material may not be sent there
            return _chat_answer_page(request, repo, turns, configured=True, model_error=str(exc))
        rows = [{"claim": c, "place": f"{l.item_id},{l.rep_id},{l.start},{l.end}", "text": repo.resolve(l).text, **f} for (c, l), f in zip(pairs, found)]
        order = {second_look.LOOK_FIRST: 0, second_look.NOT_READ: 1, second_look.NOTHING_NOTED: 2}
        return _chat_answer_page(request, repo, turns, configured=True, second={
            "turn": turn, "model": client.config.profile or client.config.model, "rows": sorted(rows, key=lambda r: order[r["state"]])})

    def _claims_with_places(turn: dict) -> list[tuple[str, Locator]]:
        """The claims of a judged answer that have a valid place, one pair for each place."""
        if turn.get("structured"):
            wanted = [(r["claim"], r["place"]) for r in turn["check"]["rows"] if r["valid_place"]]
        else:
            valid = {c["locator"] for c in turn["check"]["cited"]}
            wanted = [(s, p) for s, places in cited_statements(turn["text"]) for p in places if p in valid]
        out = []
        for claim, where in wanted:
            item_id, _, rest = where.partition("/")
            rep_id, _, span = rest.partition(":")
            start, _, end = span.partition("-")
            out.append((claim, Locator(item_id, rep_id, int(start), int(end))))
        return out

    # --- Ingestion: manual_upload only (real network acquisition, e.g.
    # Zenodo, is ASK-gated and only reachable via dhra.mcp_server so far --
    # OPEN_QUESTIONS.md #23) ---------------------------------------------

    @app.get("/ingest", response_class=HTMLResponse)
    def ingest_form(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request, "ingest.html", _ctx("ingest", request))

    @app.post("/ingest")
    def ingest_submit(
        request: Request,
        source_id: str = Form(...),
        access_basis: str = Form("public_domain"),
        licence_id: str = Form(""),
        original_reference: str = Form(""),
        text: str = Form(""),
        model_id: str = Form(""),
        read_later: str = Form(""),
        redistributable: str = Form(""),
        file: UploadFile | None = None,
    ) -> RedirectResponse:
        repo = _current_repo(request)
        if any(len(v) > _MAX_METADATA_CHARS for v in (source_id, access_basis, licence_id, original_reference)):
            raise HTTPException(status_code=400, detail=f"source details are limited to {_MAX_METADATA_CHARS} characters each")
        kwargs: dict[str, Any] = {
            "source_id": source_id,
            "access_basis": access_basis,
            "licence_id": licence_id or None,
            "original_reference": original_reference or None,
            "redistributable": {"yes": True, "no": False}.get(redistributable),
        }
        read_next = False  # an image or scan that still has no text
        with _writing(repo), _readable_upload():
            if file is not None and file.filename:
                data = file.file.read()
                if not data:
                    raise HTTPException(status_code=400, detail="This file is empty.")
                name = file.filename.lower()
                is_text = not name.endswith((".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".xml", ".tei"))
                _require_room(request, repo, new_files=len(data), new_text=len(data) if is_text else 0, new_source=True)
                def extracted(size: int) -> None:  # text hidden in a PDF or XML counts like any other text
                    _require_room(request, repo, new_files=len(data), new_text=size, new_source=True)

                if name.endswith(".pdf"):
                    try:
                        with text_budget(extracted):
                            item_id, rep_id = repo.ingest_pdf(data, **kwargs)
                    except ConverterError as exc:  # the reading service is down or busy: say so, nothing was stored
                        raise HTTPException(status_code=503, detail="The document converter is not answering right now, so the PDF was not read. Nothing was saved; try again in a moment.") from exc
                    read_next = not repo.projection().representations[rep_id].text.strip()
                elif name.endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff")):
                    transcriber = None
                    if model_id:
                        entry = next((m for m in usable(_model_registry(), "htr") if m.id == model_id), None)
                        if entry is None:
                            raise HTTPException(status_code=400, detail="unknown or disabled model")
                        transcriber = GatewayTranscriber(entry)
                    if transcriber is None and (read_later or not tesseract_languages()):
                        with _readable_upload():
                            try:
                                prepare_image(data)  # refuse what no engine could ever read
                            except OCRError as exc:
                                raise HTTPException(status_code=400, detail=str(exc)) from exc
                        transcriber, read_next = UnreadTranscriber(), True
                    try:
                        item_id, _rep_id = repo.ingest_image(data, transcriber=transcriber, **kwargs)
                    except ModelGatewayError as exc:
                        raise HTTPException(status_code=503, detail=str(exc)) from exc
                elif name.endswith((".xml", ".tei")):
                    with text_budget(extracted):
                        item_id, _rep_id = ingest_xml(repo, data, **kwargs)
                else:
                    item_id, _rep_id = repo.ingest_text(data.decode("utf-8", errors="replace"), **kwargs)
            elif text.strip():
                size = len(text.encode("utf-8"))
                _require_room(request, repo, new_files=size, new_text=size, new_source=True)
                item_id, _rep_id = repo.ingest_text(text, **kwargs)
            else:
                raise HTTPException(status_code=400, detail="provide either text or a file")
        return RedirectResponse(f"/ocr/{item_id}" if read_next else f"/item/{item_id}", status_code=303)

    # --- Locator resolution (section 4.6: resolves in one call, or it's a bug) --

    @app.get("/locator/{item_id}/{rep_id}/{start}/{end}", response_class=HTMLResponse)
    def locator_detail(request: Request, item_id: str, rep_id: str, start: int, end: int) -> HTMLResponse:
        repo = _current_repo(request)
        locator = Locator(item_id=item_id, rep_id=rep_id, start=start, end=end)
        try:
            passage = repo.resolve(locator)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        projection = repo.projection()
        item = projection.items.get(item_id)
        rep = projection.representations.get(rep_id)
        thread = annotations_for(repo, target_type="item", target_id=item_id)
        is_image = bool(item and item.media_type.startswith("image/"))
        return templates.TemplateResponse(
            request,
            "locator.html",
            _ctx("evidence", request, locator=locator, passage=passage, item=item, rep=rep, is_image=is_image, thread=thread,
                 source_role=source_roles.roles(repo).get(item_id), role_names=source_roles.ROLES,
                 place_relations=relation_records.at_place(repo, locator)[0], place_events=relation_records.occurrences(repo)),
        )

    @app.post("/source-role")
    def source_role_set(request: Request, item_id: str = Form(...), role: str = Form(""), note: str = Form(""), back: str = Form(""),
                        actor: str = Form("researcher")) -> RedirectResponse:
        repo = _current_repo(request)
        _require_room(request, repo, new_text=len(note.encode()))
        try:
            with _writing(repo):
                source_roles.set_role(repo, item_id=item_id.strip(), role=role, note=note, actor=_actor(request, actor))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        # back to the passage the person was reading; only a local passage address is followed
        return RedirectResponse(back if re.fullmatch(r"/locator/[A-Za-z0-9]+/[A-Za-z0-9]+/\d+/\d+", back) else "/", status_code=303)

    @app.get("/item/{item_id}")
    def item_redirect(request: Request, item_id: str) -> RedirectResponse:
        """Drill-down target for aggregate buckets (section 8.4): every
        element of an aggregate must open to its passages in one action."""
        repo = _current_repo(request)
        projection = repo.projection()
        rep_ids = projection.reps_by_item.get(item_id, [])
        if not rep_ids:
            raise HTTPException(status_code=404, detail="item has no representations")
        latest = next((r for r in reversed(rep_ids) if projection.representations[r].text.strip()), rep_ids[-1])
        rep = projection.representations[latest]
        return RedirectResponse(f"/locator/{item_id}/{latest}/0/{len(rep.text)}", status_code=307)

    @app.get("/blob/{item_id}")
    def blob(request: Request, item_id: str) -> Response:
        repo = _current_repo(request)
        projection = repo.projection()
        item = projection.items.get(item_id)
        if item is None:
            raise HTTPException(status_code=404, detail="no such item")
        data = repo.blobs.get(item.blob_sha256)
        # Uploaded bytes are untrusted. Only raster images are shown in the page; everything else (TEI/XML, which a
        # browser would render and whose XHTML <script> it would RUN on this site's origin, PDF, text) is a download,
        # and nothing served from here may run script or load anything, whatever type it claims.
        inline = item.media_type in _INLINE_BLOB_TYPES
        headers = {"Content-Security-Policy": "default-src 'none'; sandbox", "X-Content-Type-Options": "nosniff"}
        if not inline:
            headers["Content-Disposition"] = f'attachment; filename="{item_id}{_BLOB_EXT.get(item.media_type, ".bin")}"'
        return Response(content=data, media_type=item.media_type if inline else "application/octet-stream", headers=headers)

    @app.post("/annotate")
    def annotate(request: Request, target_type: str = Form(...), target_id: str = Form(...), text: str = Form(...), actor: str = Form(...)) -> RedirectResponse:
        repo = _current_repo(request)
        add_annotation(repo, target_type=target_type, target_id=target_id, text=text, actor=_actor(request, actor))
        if target_type == "item":
            projection = repo.projection()
            rep_id = projection.reps_by_item.get(target_id, [None])[0]
            if rep_id:
                rep = projection.representations[rep_id]
                return RedirectResponse(f"/locator/{target_id}/{rep_id}/0/{len(rep.text)}", status_code=303)
        return RedirectResponse("/", status_code=303)

    # --- Sources (SOURCES > Corpus: browse framing, vs. Analysis's bias-
    # report framing on the same underlying aggregate_by_source data) -----

    @app.get("/sources", response_class=HTMLResponse)
    def sources(request: Request) -> HTMLResponse:
        repo = _current_repo(request)
        result = aggregate_by_source(repo, expected_languages=expected_languages)
        return templates.TemplateResponse(request, "sources.html", _ctx("sources", request, result=result))

    # --- Exclusions (section 12: grouped by reason, one-click restore) -----

    @app.get("/exclusions", response_class=HTMLResponse)
    def exclusions(request: Request) -> HTMLResponse:
        repo = _current_repo(request)
        projection = repo.projection()
        grouped: dict[str, list] = {group: [] for group in EXCLUSION_DISPLAY_GROUPS}
        for item_id, excl in projection.active_exclusions.items():
            group = _REASON_TO_GROUP.get(excl.reason, "other")
            grouped[group].append((item_id, excl))
        return templates.TemplateResponse(request, "exclusions.html", _ctx("exclusions", request, grouped=grouped))

    @app.post("/exclusions/{item_id}/restore")
    def restore(request: Request, item_id: str, actor: str = Form("researcher")) -> RedirectResponse:
        repo = _current_repo(request)
        repo.restore_item(item_id=item_id, actor=_actor(request, actor))
        return RedirectResponse("/exclusions", status_code=303)

    # --- Literature watch (external, OpenAlex -- section 6 monitoring, ------
    # extended past the corpus boundary; see literature_watch.py docstring) --

    def _updates_page(request: Request, error: str, lang: str | None) -> HTMLResponse:
        repo = _current_repo(request)
        return templates.TemplateResponse(
            request,
            "updates.html",
            _ctx(
                "updates",
                request,
                lang=lang,
                queries=list_watch_queries(repo),
                candidates=list_candidates(repo),
                dismissed=list_dismissed_candidates(repo),
                error=error or None,
            ),
        )

    @app.get("/updates", response_class=HTMLResponse)
    def updates(request: Request, error: str = "") -> HTMLResponse:
        return _updates_page(request, error, lang=None)

    @app.get("/{lang}/updates", response_class=HTMLResponse)
    def updates_lang(request: Request, lang: str, error: str = "") -> HTMLResponse:
        lang = _valid_lang(lang)
        resp = _updates_page(request, error, lang=lang)
        resp.set_cookie(LANGUAGE_COOKIE, lang, max_age=60 * 60 * 24 * 365, samesite="lax")
        return resp

    @app.post("/updates/queries")
    def updates_add_query(request: Request, query_text: str = Form(...), actor: str = Form("researcher")) -> RedirectResponse:
        repo = _current_repo(request)
        add_watch_query(repo, query_text=query_text, actor=_actor(request, actor))
        return RedirectResponse("/updates", status_code=303)

    @app.post("/updates/queries/{watch_id}/remove")
    def updates_remove_query(request: Request, watch_id: str, actor: str = Form("researcher")) -> RedirectResponse:
        repo = _current_repo(request)
        remove_watch_query(repo, watch_id, actor=_actor(request, actor))
        return RedirectResponse("/updates", status_code=303)

    @app.post("/updates/check")
    def updates_check(request: Request) -> RedirectResponse:
        repo = _current_repo(request)
        try:
            check_for_updates(repo)
        except LiteratureWatchError as exc:
            return RedirectResponse(f"/updates?error={quote(str(exc))}", status_code=303)
        return RedirectResponse("/updates", status_code=303)

    @app.post("/updates/candidates/{work_id}/dismiss")
    def updates_dismiss(request: Request, work_id: str, actor: str = Form("researcher")) -> RedirectResponse:
        repo = _current_repo(request)
        dismiss_candidate(repo, work_id, actor=_actor(request, actor))
        return RedirectResponse("/updates", status_code=303)

    @app.post("/updates/candidates/{work_id}/restore")
    def updates_restore(request: Request, work_id: str, actor: str = Form("researcher")) -> RedirectResponse:
        repo = _current_repo(request)
        restore_candidate(repo, work_id, actor=_actor(request, actor))
        return RedirectResponse("/updates", status_code=303)

    # --- Event watch (conferences / workshops / CFPs from RSS/Atom feeds) ---
    # Feeds are an operator decision (CLI) -- no URL field here, on purpose
    # (SSRF on a multi-user server; see event_watch.py docstring).

    @app.get("/events", response_class=HTMLResponse)
    def events_page(request: Request, error: str = "", warnings: str = "") -> HTMLResponse:
        repo = _current_repo(request)
        candidates = event_watch.list_event_candidates(repo)
        candidates.sort(key=lambda c: (c.deadline or c.event_date or "9999", c.title))
        return templates.TemplateResponse(
            request,
            "events.html",
            _ctx(
                "events",
                request,
                keywords=event_watch.list_keywords(repo),
                feeds=event_watch.list_feeds(repo),
                candidates=candidates,
                dismissed=[c for c in event_watch.list_event_candidates(repo, include_dismissed=True) if c not in candidates],
                error=error or None,
                warnings=warnings or None,
            ),
        )

    @app.post("/events/keywords")
    def events_add_keyword(request: Request, text: str = Form(...), actor: str = Form("researcher")) -> RedirectResponse:
        repo = _current_repo(request)
        try:
            event_watch.add_keyword(repo, text=text[:200], actor=_actor(request, actor))
        except event_watch.EventWatchError as exc:
            return RedirectResponse(f"/events?error={quote(str(exc))}", status_code=303)
        return RedirectResponse("/events", status_code=303)

    @app.post("/events/keywords/{keyword_id}/remove")
    def events_remove_keyword(request: Request, keyword_id: str, actor: str = Form("researcher")) -> RedirectResponse:
        event_watch.remove_keyword(_current_repo(request), keyword_id, actor=_actor(request, actor))
        return RedirectResponse("/events", status_code=303)

    @app.post("/events/check")
    def events_check(request: Request) -> RedirectResponse:
        repo = _current_repo(request)
        try:
            _, errors = event_watch.check_events(repo)
        except event_watch.EventWatchError as exc:
            return RedirectResponse(f"/events?error={quote(str(exc))}", status_code=303)
        if errors:
            return RedirectResponse(f"/events?warnings={quote('; '.join(errors))}", status_code=303)
        return RedirectResponse("/events", status_code=303)

    @app.post("/events/{event_id}/dismiss")
    def events_dismiss(request: Request, event_id: str, actor: str = Form("researcher")) -> RedirectResponse:
        event_watch.dismiss_event(_current_repo(request), event_id, actor=_actor(request, actor))
        return RedirectResponse("/events", status_code=303)

    @app.post("/events/{event_id}/restore")
    def events_restore(request: Request, event_id: str, actor: str = Form("researcher")) -> RedirectResponse:
        event_watch.restore_event(_current_repo(request), event_id, actor=_actor(request, actor))
        return RedirectResponse("/events", status_code=303)

    @app.get("/events/report.md")
    def events_report(request: Request, days: int = 90) -> Response:
        """Read-only preview: does not mark itself as 'the last report'."""
        report = event_watch.build_report(
            _current_repo(request), horizon_days=max(1, min(days, 730)), since_last=False, mark_generated=False
        )
        return Response(report, media_type="text/markdown; charset=utf-8")

    # --- Aggregate + bias (section 12: bias shown before aggregate data) ---

    @app.get("/aggregate", response_class=HTMLResponse)
    def aggregate(request: Request) -> HTMLResponse:
        repo = _current_repo(request)
        result = aggregate_by_source(repo, expected_languages=expected_languages)
        return templates.TemplateResponse(request, "aggregate.html", _ctx("analysis", request, result=result))

    # --- Claims (section 12: status as a code, never a number) -------------

    @app.get("/claims", response_class=HTMLResponse)
    def claims_list(request: Request) -> HTMLResponse:
        repo = _current_repo(request)
        projection = repo.projection()
        claims = sorted(projection.claims.values(), key=lambda c: c.claim_id)
        return templates.TemplateResponse(request, "claims.html",
                                          _ctx("claims", request, claims=claims, stale=set(needs_review(repo)["claims"])))

    @app.get("/claims/new", response_class=HTMLResponse)
    def claim_new(request: Request, item_id: str = "", rep_id: str = "", start: str = "", end: str = "") -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "claim_new.html",
            _ctx("claims", request, item_id=item_id, rep_id=rep_id, start=start, end=end),
        )

    @app.get("/claims/{claim_id}", response_class=HTMLResponse)
    def claim_detail(request: Request, claim_id: str) -> HTMLResponse:
        repo = _current_repo(request)
        assessment = repo.get_claim_assessment(claim_id)
        if assessment is None:
            raise HTTPException(status_code=404, detail="no such claim")
        history = repo.claim_history(claim_id)
        provenance = claim_provenance(repo, assessment)
        proposal = repo.descent_proposal(claim_id)
        excluded = repo.projection().active_exclusions
        def confirmed(members: list[str]) -> bool:  # all but one set aside as members of the cluster
            collapsed = [m for m in members if m in excluded and excluded[m].reason == ExclusionReason.DESCENT_CLUSTER_MEMBER]
            return len(collapsed) == len(members) - 1

        clusters = [{**c, "confirmed": confirmed(c["members"])} for c in (proposal or {}).get("clusters", [])]
        sources = sorted({l.item_id for l in repo.independence_inputs(claim_id)})
        return templates.TemplateResponse(
            request, "claim_detail.html",
            _ctx("claims", request, assessment=assessment, history=history, provenance=provenance, source_roles=source_roles.roles(repo), clusters=clusters, sources=sources,
                 judgements=repo.claim_judgements(claim_id), stale=claim_id in repo.claims_needing_reassessment(),
                 review_reasons=needs_review(repo)["claims"].get(claim_id, [])),
        )

    @app.get("/claims/{claim_id}/compare", response_class=HTMLResponse)
    def claim_compare(request: Request, claim_id: str, before: str = "", after: str = "") -> HTMLResponse:
        """Read-only: writes no event. A claim of another project is simply not found."""
        repo = _current_repo(request)
        try:
            chosen = (int(before) if before.strip() else None, int(after) if after.strip() else None)
        except ValueError:
            raise HTTPException(status_code=400, detail="An assessment is chosen by its sequence number.") from None
        try:
            result = compare_assessments(repo, claim_id, *chosen)
        except CompareError as exc:
            raise HTTPException(status_code=404 if exc.kind == "not_found" else 400, detail=str(exc)) from exc
        return templates.TemplateResponse(request, "claim_compare.html", _ctx("claims", request, claim_id=claim_id, result=result))

    def _parse_locators(repo: DHRARepo, raw: str) -> list[Locator]:
        """One 'item_id,rep_id,start,end' per line -- the plain-text
        locator-entry format the claim form posts."""
        locators = []
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = [p.strip() for p in line.split(",")]
            if len(parts) != 4:
                raise HTTPException(status_code=400, detail=f"malformed locator line: {line!r}")
            item_id, rep_id, start, end = parts
            try:
                locator = Locator(item_id=item_id, rep_id=rep_id, start=int(start), end=int(end))
                repo.resolve(locator)  # a claim must never be stored with evidence that is not there
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=f"locator does not point to a passage: {line!r}") from exc
            locators.append(locator)
        return locators

    @app.post("/claims/assess")
    def claim_assess(
        request: Request,
        claim_id: str = Form(...),
        claim_text: str = Form(...),
        actor: str = Form("researcher"),
        supporting: str = Form(""),
        contradicting: str = Form(""),
        negating: str = Form(""),
        run_independence: bool = Form(False),
        removal_reason: str = Form(""),
        about_literature: bool = Form(False),
    ) -> RedirectResponse:
        repo = _current_repo(request)
        supporting_locs = _parse_locators(repo, supporting)
        contradicting_locs = _parse_locators(repo, contradicting)
        negating_locs = _parse_locators(repo, negating)

        if len(claim_text) > MAX_CLAIM_CHARS:
            raise HTTPException(status_code=400, detail=f"A claim is limited to {MAX_CLAIM_CHARS} characters.")
        _require_room(request, repo, new_text=len((claim_text + removal_reason).encode()))
        with _claim_errors():
            if run_independence and supporting_locs and not about_literature:
                repo.assess_claim_with_independence(claim_id=claim_id, claim_text=claim_text, supporting=supporting_locs,
                                                    contradicting=contradicting_locs, negating=negating_locs,
                                                    actor=_actor(request, actor), removal_reason=removal_reason)
            else:
                repo.assess_claim(
                    claim_id=claim_id,
                    claim_text=claim_text,
                    supporting=supporting_locs,
                    contradicting=contradicting_locs,
                    negating=negating_locs,
                    actor=_actor(request, actor),
                    removal_reason=removal_reason,
                    about_literature=about_literature,
                )
        return RedirectResponse(f"/claims/{claim_id}", status_code=303)

    @contextmanager
    def _claim_errors():
        """A refused assessment (no status rise without new evidence, empty
        grounds) is the researcher's to read, not a server error."""
        try:
            yield
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/claims/{claim_id}/independence")
    def claim_independence(request: Request, claim_id: str, item_ids: list[str] = Form([]), grounds: str = Form(""),
                           actor: str = Form("researcher")) -> RedirectResponse:
        repo = _current_repo(request)
        current = repo.get_claim_assessment(claim_id)
        if current is None:
            raise HTTPException(status_code=404, detail="no such claim")
        with _claim_errors():
            supporting = repo.independence_inputs(claim_id)
            if not set(item_ids) <= {l.item_id for l in supporting}:
                raise ValueError("Choose among the sources supporting this claim.")
            repo.check_judgement_can_count(claim_id)
            _require_room(request, repo, new_text=len(grounds.encode()))
            repo.assert_independence(item_ids=item_ids, grounds=grounds, actor=_actor(request, actor))
            repo.assess_claim_with_independence(claim_id=claim_id, claim_text=current.claim_text, supporting=supporting,
                                                contradicting=list(current.contradicting), negating=list(current.negating),
                                                actor=_actor(request, actor))
        return RedirectResponse(f"/claims/{claim_id}", status_code=303)

    @app.post("/claims/{claim_id}/candidates", response_class=HTMLResponse)
    def claim_candidates(request: Request, claim_id: str) -> HTMLResponse:
        repo = _current_repo(request)
        config = _embedding_config(request)
        if config is None:
            raise HTTPException(status_code=409, detail=str(translate(resolve_language(request.cookies.get(LANGUAGE_COOKIE)), "candidates.unavailable")))
        sources = [l.item_id for l in repo.independence_inputs(claim_id)]
        if len(set(sources)) < 2:
            raise HTTPException(status_code=400, detail="This claim has fewer than two sources.")
        if usage is not None and (refusal := usage.llm(*_who(request), characters=0)) is not None:
            raise HTTPException(status_code=429, detail=_refusal_text(request, refusal))
        try:
            found = descent_candidates.propose(repo, Embedder(config), sources)
        except SemanticError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return templates.TemplateResponse(request, "candidates.html", _ctx("claims", request, claim_id=claim_id, found=found, model=config.model))

    @app.post("/claims/{claim_id}/withdraw-independence")
    def claim_withdraw(request: Request, claim_id: str, judgement_id: str = Form(...), reason: str = Form(""),
                       actor: str = Form("researcher")) -> RedirectResponse:
        repo = _current_repo(request)
        if judgement_id not in {j["judgement_id"] for j in repo.claim_judgements(claim_id)}:
            raise HTTPException(status_code=404, detail="this claim does not rest on that judgement")
        _require_room(request, repo, new_text=len(reason.encode()))
        with _claim_errors():
            repo.withdraw_independence(judgement_id=judgement_id, reason=reason, actor=_actor(request, actor))
        return RedirectResponse(f"/claims/{claim_id}", status_code=303)

    @app.post("/claims/{claim_id}/representative")
    def claim_representative(request: Request, claim_id: str, representative: str = Form(...),
                             actor: str = Form("researcher")) -> RedirectResponse:
        with _claim_errors():
            _current_repo(request).confirm_descent_cluster(claim_id=claim_id, representative=representative, actor=_actor(request, actor))
        return RedirectResponse(f"/claims/{claim_id}", status_code=303)

    # --- Trace / Research Audit Trail (section 12: decision-level trace
    # one interaction away) --------------------------------------------------

    @app.get("/trace", response_class=HTMLResponse)
    def trace(request: Request, task: str | None = None) -> HTMLResponse:
        repo = _current_repo(request)
        summary = trace_summary(repo.events, task)
        decisions = trace_decisions(repo.events, task)
        raw = trace_raw(repo.events, task) if task else []
        narrative = audit_narrative(repo.events, task)
        return templates.TemplateResponse(
            request,
            "trace.html",
            _ctx("trace", request, task=task, summary=summary, decisions=decisions, raw=raw, narrative=narrative),
        )

    @app.get("/trace/export", response_class=Response)
    def trace_export(request: Request, task: str | None = None) -> Response:
        repo = _current_repo(request)
        narrative = audit_narrative(repo.events, task)
        lines = [f"{e.ts}\t{e.type}\t{e.text}" for e in narrative]
        return Response("\n".join(lines) + "\n", media_type="text/plain")

    def _tutorial_page(request: Request, lang: str | None) -> HTMLResponse:
        return templates.TemplateResponse(request, "tutorial.html", _ctx("tutorial", request, lang=lang))

    @app.get("/tutorial", response_class=HTMLResponse)
    def tutorial(request: Request) -> HTMLResponse:
        return _tutorial_page(request, lang=None)

    @app.get("/{lang}/tutorial", response_class=HTMLResponse)
    def tutorial_lang(request: Request, lang: str) -> HTMLResponse:
        lang = _valid_lang(lang)
        resp = _tutorial_page(request, lang=lang)
        resp.set_cookie(LANGUAGE_COOKIE, lang, max_age=60 * 60 * 24 * 365, samesite="lax")
        return resp

    # --- Content pages (SEO -- real crawlable content, not just app chrome).
    # Registered from one table instead of a route-pair per page -- eleven
    # pages (three from the v2 pass, eight added after it: the doc review's
    # remaining keyword pages, a documentation index, a blog with a real
    # inaugural post, and a marketing landing page now that accounts exist
    # to give "sign up" somewhere real to send a first-time visitor). -------

    CONTENT_PAGES: list[tuple[str, str]] = [
        ("how-it-works", "how_it_works.html"),
        ("about", "about.html"),
        ("evidence-based-research", "evidence_based_research.html"),
        ("digital-humanities-research", "digital_humanities_research.html"),
        ("research-assistant", "research_assistant_overview.html"),
        ("claims-and-evidence", "claims_and_evidence.html"),
        ("digital-humanities-ai", "digital_humanities_ai.html"),
        ("historical-document-research", "historical_document_research.html"),
        ("documentation", "documentation.html"),
        ("blog", "blog.html"),
        ("welcome", "welcome.html"),
        ("privacy", "privacy.html"),
        ("terms", "terms.html"),
    ]

    def _content_page(request: Request, template_name: str, lang: str | None) -> HTMLResponse:
        return templates.TemplateResponse(request, template_name, _ctx("", request, lang=lang))

    def _register_content_page(slug: str, template_name: str) -> None:
        async def page(request: Request) -> HTMLResponse:
            return _content_page(request, template_name, lang=None)

        async def page_lang(request: Request, lang: str) -> HTMLResponse:
            lang = _valid_lang(lang)
            resp = _content_page(request, template_name, lang=lang)
            resp.set_cookie(LANGUAGE_COOKIE, lang, max_age=60 * 60 * 24 * 365, samesite="lax")
            return resp

        app.add_api_route(f"/{slug}", page, methods=["GET"], response_class=HTMLResponse)
        app.add_api_route(f"/{{lang}}/{slug}", page_lang, methods=["GET"], response_class=HTMLResponse)

    for _slug, _template_name in CONTENT_PAGES:
        _register_content_page(_slug, _template_name)

    # --- Onboarding (stateless -- no accounts to save progress against;
    # step tracked entirely via ?step=N, see start.html) --------------------

    @app.get("/start", response_class=HTMLResponse)
    def start(request: Request, step: int = 1, topic: str = "", action: str = "") -> HTMLResponse:
        repo = _current_repo(request)
        projection = repo.projection()
        return templates.TemplateResponse(
            request,
            "start.html",
            _ctx(
                "",
                request,
                step=step,
                topic=topic,
                action=action,
                n_sources=len(projection.active_item_ids()),
                n_claims=len(projection.claims),
            ),
        )

    # --- Research & Teaching assistant (LLM-backed, section 10's boundary:
    # the model only ever proposes -- see dhra.llm/research_assistant/
    # teaching/peer_review). Split into two routes/nav sections (v2): -------

    def _assistant_page(request: Request, lang: str | None) -> HTMLResponse:
        repo = _current_repo(request)
        return templates.TemplateResponse(
            request,
            "assistant.html",
            _ctx(
                "research_assistant",
                request,
                lang=lang,
                llm_configured=_llm_client_or_none(request) is not None,
                research_drafts=list_drafts(repo, kinds=RESEARCH_DRAFT_KINDS),
            ),
        )

    @app.get("/assistant", response_class=HTMLResponse)
    def assistant(request: Request) -> HTMLResponse:
        return _assistant_page(request, lang=None)

    @app.get("/{lang}/assistant", response_class=HTMLResponse)
    def assistant_lang(request: Request, lang: str) -> HTMLResponse:
        lang = _valid_lang(lang)
        resp = _assistant_page(request, lang=lang)
        resp.set_cookie(LANGUAGE_COOKIE, lang, max_age=60 * 60 * 24 * 365, samesite="lax")
        return resp

    @app.get("/teaching", response_class=HTMLResponse)
    def teaching(request: Request) -> HTMLResponse:
        repo = _current_repo(request)
        if not demo:
            purge_student_drafts(repo)
        profile = _selected_profile(request, "long_document")
        return templates.TemplateResponse(
            request,
            "teaching.html",
            _ctx(
                "teaching",
                request,
                llm_configured=_llm_client_or_none(request) is not None,
                student_ok=profile is not None and student_work_allowed(LLMClient(profile.config))
                and _active_project(request, _current_user(request)) is None,
                student_place=(profile.config.model if profile else ""), retention=retention_days(), flagged=needs_review(repo)["drafts"],
                websearch_configured=_websearch_client_or_none() is not None,
                teaching_drafts=list_drafts(repo, kinds=TEACHING_DRAFT_KINDS),
            ),
        )

    def _require_llm(request: Request, task: str = "reasoning") -> LLMClient:
        if why := _choice_unavailable(request, task):
            raise HTTPException(status_code=409, detail=str(translate(resolve_language(request.cookies.get(LANGUAGE_COOKIE)), why)))
        client = _llm_client_or_none(request, task)
        if client is None:
            raise HTTPException(status_code=503, detail="No LLM backend configured -- set DHRA_GLM_BASE_URL and DHRA_GLM_API_KEY (or DHRA_LLM_MODELS).")
        if usage is not None and (refusal := usage.llm(*_who(request), count=False)) is not None:
            raise HTTPException(status_code=429, detail=_refusal_text(request, refusal))
        return client

    @app.post("/assistant/research-questions")
    def assistant_research_questions(request: Request, context_query: str = Form(...), actor: str = Form(...)) -> RedirectResponse:
        repo = _current_repo(request)
        client = _require_llm(request)
        try:
            suggest_research_questions(repo, client, context_query=context_query, actor=_actor(request, actor))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return RedirectResponse("/assistant", status_code=303)

    @app.post("/assistant/disconfirm")
    def assistant_disconfirm(request: Request, claim_text: str = Form(...), actor: str = Form(...)) -> RedirectResponse:
        repo = _current_repo(request)
        client = _require_llm(request)
        try:
            propose_and_run_disconfirmation(repo, client, claim_text=claim_text, actor=_actor(request, actor))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return RedirectResponse("/assistant", status_code=303)

    @app.post("/assistant/peer-review")
    def assistant_peer_review(request: Request, paper_text: str = Form(...), actor: str = Form(...)) -> RedirectResponse:
        repo = _current_repo(request)
        client = _require_llm(request, "long_document")
        try:
            review_paper(repo, client, paper_text=paper_text, actor=_actor(request, actor))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return RedirectResponse("/assistant", status_code=303)

    @app.post("/teaching/exam-questions")
    def teaching_exam_questions(request: Request, source_text: str = Form(...), n_questions: int = Form(5), actor: str = Form(...)) -> RedirectResponse:
        repo = _current_repo(request)
        client = _require_llm(request)
        try:
            draft_exam_questions(repo, client, source_text=source_text, n_questions=n_questions, actor=_actor(request, actor))
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return RedirectResponse("/teaching", status_code=303)

    @app.post("/teaching/rubric")
    def teaching_rubric(request: Request, paper_text: str = Form(...), rubric_text: str = Form(...), actor: str = Form(...)) -> RedirectResponse:
        repo = _current_repo(request)
        if _active_project(request, _current_user(request)) is not None:
            raise HTTPException(status_code=403, detail=str(translate(resolve_language(request.cookies.get(LANGUAGE_COOKIE)), "student.not_here")))
        client = _require_llm(request, "long_document")
        if not student_work_allowed(client):
            raise HTTPException(status_code=403, detail=str(translate(resolve_language(request.cookies.get(LANGUAGE_COOKIE)), "student.not_here")))
        try:
            assess_paper_against_rubric(repo, client, paper_text=paper_text, rubric_text=rubric_text, actor=_actor(request, actor))
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return RedirectResponse("/teaching", status_code=303)

    @app.post("/teaching/reading-list")
    def teaching_reading_list(request: Request, course_topic: str = Form(...), actor: str = Form(...)) -> RedirectResponse:
        repo = _current_repo(request)
        client = _require_llm(request)
        try:
            draft_reading_list(repo, client, course_topic=course_topic, actor=_actor(request, actor), websearch_client=_websearch_client_or_none())
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return RedirectResponse("/teaching", status_code=303)

    @app.get("/presentation", response_class=HTMLResponse)
    def presentation_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "presentation.html",
            _ctx(
                "presentation",
                request,
                llm_configured=_llm_client_or_none(request) is not None,
                pres_languages=list(PRESENTATION_LANGUAGES.values()),
            ),
        )

    @app.post("/presentation")
    def presentation_make(request: Request, topic: str = Form(...), pres_lang: str = Form("en"), n_slides: int = Form(6)) -> Response:
        repo = _current_repo(request)
        client = _require_llm(request)
        try:
            data = make_presentation(repo, client, topic=topic, lang=pres_lang, n_slides=n_slides)
        except PresentationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            headers={"Content-Disposition": f'attachment; filename="dhra-presentation-{pres_lang}.pptx"'},
        )

    register_ocr_routes(app, OCRContext(may_use=lambda request, p: _may_use_model(_current_user(request), p.id, p.base_url),
        store_for=_connection_store,
        templates=templates, ctx=_ctx, current_repo=_current_repo, current_user=_current_user, who=_who,
        personal_repo=lambda r: _repo_of(u) if (u := _current_user(r)) else repo, may_write=_may_write,
        usage=usage, writing=_writing, refusal_text=_refusal_text, actor=_actor, jobs=ocr_jobs,
        account_store=account_store,
        secret=master if account_store is not None else master or "local",
    ))
    register_team_routes(app, TeamContext(
        templates=templates, ctx=_ctx, current_repo=_current_repo, current_user=_current_user, who=_who,
        account_store=account_store, projects=projects, project_repo=_project_repo,
        forget_project=lambda pid: _project_repos.pop(pid, None), usage=usage, writing=_writing, refusal_text=_refusal_text,
        actor=_actor, llm=lambda r: _require_llm(r, "routine"), lang=lambda r: resolve_language(r.cookies.get(LANGUAGE_COOKIE)), mailer=mailer,
        cookie_secure=_cookie_secure,
    ))
    register_compliance_routes(app, ComplianceContext(
        templates=templates, ctx=_ctx, personal_repo=lambda r: _repo_of(u) if (u := _current_user(r)) else repo, who=_who,
        usage=usage, refusal_text=_refusal_text, lang=lambda r: resolve_language(r.cookies.get(LANGUAGE_COOKIE)),
        # the operator's own copy answers from the institution's model unless declared otherwise
        allowed=lambda r: _may_use_model(_current_user(r), "compliance", "",
                                         "" if os.environ.get("DHRA_COMPLIANCE_LOCATION") == "external" else "institutional"),
    ))
    def _embedding_config(request: Request) -> EmbedConfig | None:
        config = EmbedConfig.from_env()
        if config is None or not _may_use_model(_current_user(request), "embedding", config.base_url):
            return None
        return config

    def _rerank_config(request: Request) -> RerankConfig | None:
        config = RerankConfig.from_env()
        if config is None or not _may_use_model(_current_user(request), "reranker", config.base_url):
            return None
        return config

    @app.get("/models", response_class=HTMLResponse)
    def models_page(request: Request) -> HTMLResponse:
        try:
            assigned, problem = capabilities.assignments(), ""
            models = [capabilities.describe(p) for p in _allowed_profiles(request)]
        except (ValueError, OSError):
            assigned, models, problem = {}, [], str(translate(resolve_language(request.cookies.get(LANGUAGE_COOKIE)), "models.routing_broken"))
        routed = [(task, assigned.get(task, []), _selected_profile(request, task)) for task in capabilities.TASKS]
        return templates.TemplateResponse(request, "models.html", _ctx("models", request, models=models, routed=routed, problem=problem))

    if demo:
        app.add_middleware(ReadOnlyMiddleware, interpreter_enabled=demo_interpreter)

    if accounts_dir is not None:
        app.add_middleware(TabProjectMiddleware)  # added after every other layer, so it is the outermost: they see the stripped path

    register_import_routes(app, ImportContext(
        templates=templates, ctx=_ctx, current_repo=_current_repo, current_user=_current_user, who=_who, repo_of=_repo_of,
        account_store=account_store, usage=usage, writing=_writing, refusal_text=_refusal_text, embedding=_embedding_config,
        reranking=_rerank_config,
    ))
    register_work_routes(app, WorkContext(
        templates=templates, ctx=_ctx, current_repo=_current_repo, writing=_writing, require_room=_require_room, actor=_actor,
    ))
    def _may_continue(request: Request, store: DHRARepo) -> Callable[[], bool]:
        account = _current_user(request)
        return (lambda: True) if account is None else (lambda: _may_write(account.user_id, store))

    register_public_routes(app, templates=templates, ctx=_ctx, lang=lambda r: resolve_language(r.cookies.get(LANGUAGE_COOKIE)),
                           open_to_all=not demo)

    register_agent_routes(app, AgentContext(
        templates=templates, ctx=_ctx, current_repo=_current_repo, writing=_writing, require_room=_require_room, actor=_actor,
        llm=_require_llm, llm_available=lambda r: _llm_client_or_none(r) is not None, catalogues=enabled_providers,
        may_continue=_may_continue,
    ))

    @app.get("/standards", response_class=HTMLResponse)
    def standards_page(request: Request, problem: str = "") -> HTMLResponse:
        return templates.TemplateResponse(request, "standards.html", _ctx(
            "standards", request, people=orcid.known(_current_repo(request)), problem=problem), status_code=400 if problem else 200)

    @app.post("/standards/orcid", response_model=None)
    def standards_orcid(request: Request, person: str = Form(...), value: str = Form(""), actor: str = Form("researcher")) -> Response:
        repo = _current_repo(request)
        _require_room(request, repo, new_text=len(person) + 40)
        try:
            with _writing(repo):
                orcid.record(repo, person=person, value=value, actor=_actor(request, actor))
        except ValueError as exc:
            return standards_page(request, problem=str(exc))
        return RedirectResponse("/standards", status_code=303)

    @app.get("/export/prov.jsonld")
    def export_prov(request: Request) -> Response:
        return Response(standards.prov_jsonld(_current_repo(request)), media_type="application/ld+json",
                        headers={"Content-Disposition": 'attachment; filename="dhra-prov.jsonld"'})

    @app.get("/export/dublincore.xml")
    def export_dublin_core(request: Request) -> Response:
        return Response(standards.dublin_core(_current_repo(request)), media_type="application/xml",
                        headers={"Content-Disposition": 'attachment; filename="dhra-dublincore.xml"'})

    register_audio_routes(app, AudioContext(
        templates=templates, ctx=_ctx, current_repo=_current_repo, writing=_writing, require_room=_require_room, actor=_actor,
        # recordings of people never go into a store that visitors share
        may_record=lambda r: _current_user(r) is not None if account_store is not None else single_user,
        may_erase=lambda r: (_current_user(r) is not None and ((p := _active_project(r, _current_user(r))) is None or p[1] == "owner"))
        if account_store is not None else single_user,
    ))
    def _owns_workspace(request: Request) -> bool:
        if account_store is None:
            return single_user
        account = _current_user(request)
        return account is not None and ((p := _active_project(request, account)) is None or p[1] == "owner")

    register_integrity_routes(app, IntegrityContext(
        templates=templates, ctx=_ctx, current_repo=_current_repo, writing=_writing, require_room=_require_room, actor=_actor,
        may_declassify=_owns_workspace,
    ))
    register_scholarship_routes(app, ScholarshipContext(
        templates=templates, ctx=_ctx, current_repo=_current_repo, writing=_writing, require_room=_require_room, actor=_actor,
        llm=_require_llm, llm_available=lambda r: _llm_client_or_none(r) is not None,
    ))
    register_discovery_routes(app, DiscoveryContext(
        templates=templates, ctx=_ctx, current_repo=_current_repo, writing=_writing, require_room=_require_room, actor=_actor,
        who=lambda r: str(_who(r)[0]) if usage is not None else _client_ip(r), llm=lambda r: _require_llm(r, "routine"),
        readable_upload=_readable_upload, max_upload=security.max_upload_bytes,
    ))
    register_workflow_routes(app, DiscoveryContext(
        templates=templates, ctx=_ctx, current_repo=_current_repo, writing=_writing, require_room=_require_room, actor=_actor,
        who=lambda r: str(_who(r)[0]) if usage is not None else _client_ip(r), llm=lambda r: _require_llm(r, "routine"),
        readable_upload=_readable_upload, max_upload=security.max_upload_bytes,
    ))

    return app
