# DHRA — Digital Humanities Research Assistant

Local-first research system: assemble a corpus from heterogeneous sources,
retrieve evidence with full provenance, assess how strongly that evidence
supports a claim, and export a citable record of how it was all done.

Full spec: [`docs/DHRA_BUILD_SPEC.md`](docs/DHRA_BUILD_SPEC.md) (binding
unless shown wrong). Open design questions not yet resolved:
[`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md).

**The one-sentence test for every decision:** the system exists to make the
path from source to claim shorter to travel and easier to audit — never
shorter to travel at the cost of being harder to audit.

## Two ways to use DHRA

| Access | What you need | Where the data lives |
| --- | --- | --- |
| [Hosted web demo](https://dhra.onrender.com/) | A browser; nothing to install on your computer | The shared demo on Render. Data can reset on restart and is not suitable for confidential material. |
| Terminal (`dhra`) | Install DHRA locally or on a server; run `dhra --help` | The store directory selected with `--store` or `DHRA_STORE_DIR`. |

The terminal remains available for ingest, search, claim assessment, reports,
and starting a local web UI (`dhra web --port 8420`). A local terminal does
not sync with the hosted demo; both interfaces share data only when they can
access the same store directory. MCP is an additional agent integration, not
a third user access channel. See the in-app [Help](https://dhra.onrender.com/tutorial).

Platform feedback and error reports: [kutluhan.yilmaz@faculty.unibe.ch](mailto:kutluhan.yilmaz@faculty.unibe.ch).
Share the two-page [English / German brochure](src/dhra/web/static/dhra-brochure.pdf)
or edit its [HTML source](docs/DHRA_Brochure.html). Print A4 portrait,
double-sided, flipping on the long edge at 100% scale: English is the front,
German the back.
The brochure leaves the final web and installation addresses open until the
university VM is set up; replace its access placeholders before distribution.

## Status: Phase 4 (Practice) — all four spec phases now implemented

Phase 4 implemented per spec section 6 (below). Phases 0-3 are unchanged
and still pass their own exit tests. This is the spec's last phase
(section 17's build order ends here); what's left is the open questions
in [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md), not another phase.

- `src/dhra/methods_export.py` + `dhra.export`'s `methods_statement.json`
  — section 11.4's methods export, assembled entirely from real
  event-log state: corpus version/hash, acquisition sources with
  dates/access/licence, the transformation chain with tool versions,
  selection-criteria counts, exclusion summary by reason, the full query
  set actually run (`DHRARepo.log_tool_invocation`, now wired into
  `evidence.search`), model identities/versions/purposes (real, and
  truthfully empty — no LLM-calling layer exists yet), and limitations
  drawn from the bias report. Included in every `export_corpus()` bundle
  and read back by `reconstruct_from_export()`, same stdlib-only
  reconstruction path as everything else (I12).
- `src/dhra/drafting.py` — drafting under approval (`PermissionClass.PREPARE`):
  create/approve/reject, ephemeral and non-reproducible (section 10.2).
  No send/submit/publish function exists anywhere in the module — section
  15's anti-requirement ("automatic sending, submitting or publishing of
  anything") holds structurally, not just by convention, and is checked
  as such in the tests.
- `src/dhra/annotation.py` — comment threads on any target (item, claim,
  ...), addition/resolution as events. "Shared" means what local-first
  actually gives for free (the event log is the shared medium) — no
  account/permissions system; see
  [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md#open-questions-phase-4) #19.
- `src/dhra/monitoring.py` — saved queries, re-run on demand
  (`check_monitor`/`check_monitors`), reporting only genuinely new
  matches since the last check. No scheduler/daemon (#20) — there is
  nowhere honest for one to live in a local-first prototype.
- **"Teaching support"** (#18) — built as `src/dhra/teaching.py`: exam
  question drafting and a first-pass, per-criterion rubric reading of
  student work, both `PermissionClass.PREPARE` drafts for the instructor
  to approve or edit; `assess_paper_against_rubric` never assigns a
  grade (checked in `tests/acceptance/test_llm_features.py`). Not built:
  anonymised/synthetic example corpora for classroom use, and a
  restricted "training mode" — neither was asked for.

**Exit test** (`tests/acceptance/test_phase4.py`): "a generated methods
statement contains everything Section 11.4 requires and round-trips
through the export test" — verified field-by-field against a realistic
seeded corpus (two sources, one excluded item, one access failure, two
real queries run), and verified to survive `export_corpus` →
`reconstruct_from_export` with matching `corpus_version` and a clean
checksum/manifest-hash pass.

```bash
pip install -e ".[dev]"
pytest tests/acceptance/test_phase4.py
```

## Web UI

Section 12's UI requirements, actually enforced (`tests/acceptance/test_web.py`
checks against a live `TestClient`, not just that routes exist):
evidence always renders above narrative and narrative never renders without
it; epistemic status is always a hover-tooltipped code (`E1`..`E8`), never a
bare number, anywhere; the bias report is part of the same response as
aggregate buckets, so it cannot be skipped; exclusions are grouped by reason
with one-click restore; there is no delete route anywhere in the app
(checked against the live route table, section 15). Server-rendered Jinja2 +
vanilla JS, no frontend framework (section 16).

```bash
pip install -e ".[dev]"
dhra --store path/to/store web --port 8420
# then open http://127.0.0.1:8420
```

Covers search, locator/provenance detail (with inline image display and
annotation threads), claim assessment (a plain-text `item_id,rep_id,start,end`
per line for evidence locators — a real, working v1, not yet a
click-to-select UI), exclusions, the source aggregate + bias report, and the
decision trace, plus an in-app `/tutorial` walkthrough pairing every feature
with its terminal equivalent. Not built: a UI for triggering `dhra.zenodo`
acquisitions (the MCP server already covers agent-driven acquisition; a
human "approve this request" button is future work), and there is no
account/session system — same caveat as `dhra.annotation`'s "the event log
is the shared medium" (OPEN_QUESTIONS.md #19).

### Interface languages (English / German / French / Italian)

`dhra.web.i18n` — a language switcher (EN | DE | FR | IT; hovering shows each language's own name) in the sidebar, backed
by a `dhra_lang` cookie (`GET /lang/{code}`, no URL prefix per route). Scope
is deliberately the **UI chrome only** — nav, headings, labels, buttons, the
`/tutorial` walkthrough, and the E1-E8 status-code tooltip meanings — never
the corpus/evidence text itself (translating a researcher's primary sources
would be a fidelity violation, not a UI nicety) and never the
dynamically-generated domain text from `dhra.evidence`/`dhra.bias`/`dhra.chat`/
the LLM-backed modules (evidence rationale strings, absence notes, bias
warnings, claim notes, GLM answers) — those are produced by core modules
shared with the CLI and MCP server, and localizing them would mean threading
a `lang` parameter through the whole domain layer, a materially bigger
project than a translated web chrome. `dhra ingest`/`dhra search`/etc.
command examples inside the tutorial's `<pre><code>` blocks stay
untranslated on purpose too — literal, copy-pasteable shell commands,
identical in every language. The CLI and MCP server remain English-only.
`tests/acceptance/test_i18n.py` checks all four interface languages (EN, DE, FR, IT) carry the same
key set and that language switching actually changes rendered pages.

## Desktop download (no terminal required)

`src/dhra/desktop.py` (packaged via `desktop.spec` + PyInstaller) is a
double-click launcher for people who've never opened a terminal: it picks a
default store under `~/DHRA/store`, starts the web server, and opens the
browser for you. `.github/workflows/desktop-build.yml` builds real
Windows/macOS/Linux executables on GitHub's own runners (PyInstaller
doesn't cross-compile, so this can't be built from one machine) — run it
manually from the Actions tab, or push a `v*` tag to also attach the
binaries to a GitHub Release.

Honest limitations, not solved here: the executable bundles DHRA's Python
code, but not the external `pdftotext` (poppler) / Tesseract OCR binaries
PDF and image ingestion shell out to — those still need to be installed
separately, same as the pip-installed CLI. There's no native app window,
just your default browser. And an unsigned Windows/macOS build shows an OS
security warning on first run until someone buys a code-signing
certificate — real money, not something built into this repo.

```bash
pip install -e ".[desktop-build]"
pyinstaller desktop.spec
# -> dist/dhra-desktop (or dhra-desktop.exe on Windows)
```

## Reading scans and handwriting (OCR / HTR)

Images and scanned PDFs can be read page by page in the background (`/ocr/<item>`, progress under `/jobs`) with
Tesseract, with a vision model the operator configures (`DHRA_OCR_MODELS`, see `dhra/ocr.py`), or with a person's own
API key (`/connections`): Claude through the official SDK (default `claude-fable-5-2`) or any OpenAI-compatible service
with a public https address. Each run adds a new representation; a model reading is marked as unverified, every page
sent to a model is logged as `model.invoked`, and sending needs an explicit confirmation. Keys are stored encrypted
outside the event log. The encryption secret is `DHRA_SESSION_SECRET` (required for own keys on a multi-user
server); a single-user installation without it keeps a key file in `~/.config/dhra` (`DHRA_KEY_DIR`), outside the
data. Citing by selection, correcting next to the page image, spelling variants and exports (methods statement as
Word or printable page; corpus zip, optionally without non-redistributable content): `docs/tr/calisma.md`.
Turkish notes: [`docs/tr/ocr_htr.md`](docs/tr/ocr_htr.md).

## Search by meaning, bulk import, administration

`/meaning` (needs `DHRA_EMBED_BASE_URL`, `DHRA_EMBED_MODEL`, `DHRA_EMBED_API_KEY`) ranks candidate passages across
languages; they are never presented as evidence of a mention. `/import` takes ZIP archives (PAGE XML pairs with its
image) and IIIF manifests. `/admin` is a read-only operator view for the accounts listed in `DHRA_ADMINS`. Turkish
notes: [`docs/tr/arama_ice_aktarma_yonetim.md`](docs/tr/arama_ice_aktarma_yonetim.md).

## Projects, entities, archives

`/projects` (accounts) are shared stores with owner/editor/reader roles. On a source a model can propose people,
places and dates; only literally quoted and humanly accepted ones become assertions (`/entities`: timeline, places,
GeoJSON). `/archives` fetches Zenodo record metadata after an on-screen approval and reads Zotero libraries
(read-only). Reports go by mail from `/events` or by `dhra events report --telegram`. Turkish notes:
[`docs/tr/ekip_varliklar_arsivler.md`](docs/tr/ekip_varliklar_arsivler.md).

## Compliance assistant (DSG / DSA)

With `DHRA_COMPLIANCE_URL` pointing at an own copy of [dsg-compliance](https://github.com/Kutlu24/dsg-compliance),
`/compliance` asks it server-side and shows answer, model and passages. Without the variable the page does not exist.
Turkish note: [`docs/tr/compliance.md`](docs/tr/compliance.md).

## Event watch (conferences, workshops, CFPs)

`dhra.event_watch` scans public RSS/Atom feeds and iCalendar (`.ics`) files (defaults: WikiCFP history
category, H-Soz-Kult Termine) for your keywords and produces a periodic
Markdown report: deadlines in the next N days, then everything new since
the previous report, then new items with no readable date. Web page:
`/events`; terminal:

```bash
dhra events add "digital humanities"
dhra events feed-add https://www.clarin.eu/events.ics "CLARIN events"   # operator only
dhra events report --check --out ~/dhra-events.md             # put this in cron
```

Same rules as the literature watch: no daemon (schedule it with your own
cron), nothing ingested into the corpus, every feed/keyword/hit/report is an
event in the log. Dates are read best-effort from free text (EN/DE) and left
empty rather than guessed. Feed URLs are CLI-only and must be public http(s)
(private/loopback targets and redirects to them are refused). Keyword
matching is a literal case-insensitive substring on title + summary, so add
keywords in the feeds' languages (e.g. "Geschichte" for H-Soz-Kult).

## Terminal interface

Everything the web UI does, scriptable, against the same store
(`--store`, or `DHRA_STORE_DIR`):

```bash
dhra search "your query"
dhra ingest --source-id "my_archive" --text "..."
dhra ingest-dir ~/research/tokat-notes   # a local folder, once; run again to add only new or changed files (--dry-run first if unsure)
dhra claims assess my-claim --text "..." --supporting item_id,rep_id,start,end
dhra aggregate
dhra exclusions list
dhra trace
```

Two projects at once: the browser cookie names one active project, so open each project in its own tab from the
Projects page ("Open in a new tab"); the tab works under `/p/<project id>/` and its links keep that prefix.
Access and roles are checked as always; the research agent still runs one run at a time per server.

## Research-assistant features (LLM-backed)

`dhra.research_assistant`, `dhra.teaching`, `dhra.peer_review` — built
2026-09-18 after a real discussion among historians (Adrian, Tobias Hodel
and others) about what they'd want from an "agentic AI", mapped onto
DHRA's existing design. The model (GLM, OpenAI-compatible, via a
free-tier Z.AI API key the researcher obtains directly — `dhra.llm`)
only ever *proposes*; deterministic code still does the real work and
every call is logged (`model.invoked` events, feeding the methods
export):

- **`suggest_research_questions`** — runs a real `evidence.search()`,
  shows the model only those real excerpts, stores its suggestions as a
  reviewable `Draft`. Refuses to run with no evidence to reason from.
- **`draft_exam_questions` / `assess_paper_against_rubric`** — exam
  question drafts and a first-pass, per-criterion rubric reading (never
  a grade) from course material, both `PermissionClass.PREPARE` drafts
  for the instructor to approve or edit.
- **`review_paper`** — extracts candidate claims from a paper (a
  proposal) and finds real candidate evidence for each via literal
  corpus search (deterministic) — never assigns an epistemic status
  itself; that stays a separate, manual `assess_claim` step, per section
  10's boundary.
- **`propose_and_run_disconfirmation`** (`dhra.disconfirm`, added
  2026-09-20) — the model proposes 2-4 literal, refutation-oriented
  search phrases for a claim; `disconfirm_search` (deterministic,
  unchanged) runs them for real and the outcome is stored as a
  reviewable draft — same "model proposes, deterministic code
  executes" shape as everything else here.
- **`draft_reading_list`**'s external-suggestions section (`dhra.teaching`)
  is grounded in real web search when `DHRA_SEARXNG_URL` points at a
  SearXNG instance (`dhra.websearch`, added 2026-09-20) — the model
  cites only titles/URLs actually present in real retrieved results,
  which are also shown verbatim in the draft. Falls back to the
  previous training-data-recall behaviour, clearly labelled unverified,
  when no web search backend is configured or it fails. See
  [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md#open-questions-llm-features--dhrallm-research_assistant-teaching-peer_review)
  #28.

Live as of 2026-09-18 on the demo deployment (a free-tier Z.AI API key,
`glm-4.5-flash` — `glm-4.6` is a paid model and 429s on a free key, see
[`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md#open-questions-llm-features--dhrallm-research_assistant-teaching-peer_review)
#24). A real backend failure (bad key, rate limit, timeout) degrades to
evidence-only with a plain warning rather than crashing the request —
`dhra.llm.LLMClient.complete` wraps `requests` failures as `LLMError`,
which every caller here and in `dhra.chat` catches. None of these three
modules are wired into the CLI/MCP server yet (#27) — only the web UI.

## Literature watch (external, OpenAlex)

`dhra.literature_watch`, `/updates`, `dhra watch ...` — saved keyword
queries re-run on demand against [OpenAlex](https://openalex.org)'s
open, keyless works API, reporting publications not seen on a previous
check. No scheduler/daemon (local-first, section 16): a check runs when
the researcher clicks **Check now** or invokes `dhra watch check`
themselves — from their own cron, if they want real periodicity — never
a background process pretending to watch continuously. `PermissionClass.READ`:
this only ever surfaces public bibliographic metadata (title, authors,
date, DOI, link), never ingests anything into the corpus.

```
dhra watch add "Ottoman manuscripts"
dhra watch check
dhra watch candidates
dhra watch dismiss <work_id>
```

## Phase 3 (Environment)

Phases 0-3's own sections below are unchanged from before Phase 4.

- `src/dhra/permissions.py` — `PermissionClass` (READ/PREPARE/ASK/ACT,
  section 9.1), `ApprovalRequired` carrying exact specifics (not "access
  external archive?" but the real summary), and event-sourced
  pre-approval (`approval.granted`/`approval.consumed`/`approval.denied`
  events) rather than MCP's native elicitation protocol — see
  [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md#open-questions-phase-3) #13.
- `src/dhra/source_registry.py` + [`config/sources.yaml`](config/sources.yaml)
  — real registry entry for Zenodo, in the spec's own YAML shape,
  including its actually-published rate limit (60 req/min, verified
  against `developers.zenodo.org` on 2026-09-17).
- `src/dhra/rate_limit.py` — a hard, blocking sliding-window limiter
  (`test_rate_limit_hard`, section 13.3): it raises, it does not warn
  and proceed.
- `src/dhra/zenodo.py` — real HTTP client (`requests`) for the Zenodo
  API, rate-limited and identified (`User-Agent`) on every call,
  wrapped as one `PermissionClass.ASK` tool
  (`acquire_from_zenodo`/`request_zenodo_acquisition`) that records
  every licence constraint on the resulting `Item` (I11) — never
  assumed from the registry alone.
- `src/dhra/mcp_server.py` — the tool layer exposed over the real `mcp`
  SDK (`mcp.server.mcpserver.MCPServer`; note the v1→v2 `FastMCP`
  rename, see the module docstring): `search_evidence`,
  `get_corpus_version`, `request_zenodo_acquisition`, `grant_approval`,
  `deny_approval`.
- `src/dhra/calendar.py` — real Gregorian/Julian/Hijri conversion via
  the `convertdate` library (not hand-rolled arithmetic), day/month/year
  precision producing either `converted_iso` or a `range_start`/
  `range_end` pair, never a bare ISO date from partial precision.
  Rumi/regnal calendars are left unconverted (no lookup tables yet).
- `src/dhra/interchange/` — `tei.py` (export, completing the round trip
  with `dhra.transcribe.TeiTranscriber`'s import direction) and
  `zotero.py` (export/import against Zotero's item JSON shape, offline —
  no live API sync).
- `src/dhra/evidence.py` — `search(..., variants=[...])`: orthographic
  variant expansion, caller-supplied, shown via
  `Response.variant_expansion` (never silent), each matching passage's
  rationale naming which spelling actually matched (section 8.2's own
  example, almost verbatim: "matched via orthographic variant 'shewed'").

**Exit test** (`tests/acceptance/test_phase3.py`): "a real acquisition
run against a real archive completes within published rate limits, with
permission checkpoints honoured and every licence constraint recorded
per item" — `test_live_zenodo_acquisition_end_to_end` (skipped by
default; network/external-service dependent) was run for real against
the live Zenodo API on 2026-09-17 and passed: real record
`10.5281/zenodo.6164620`, real `cc-by-4.0` licence recorded, approval
checkpoint actually enforced first. Run it yourself with:

```bash
pip install -e ".[dev]"
DHRA_LIVE_NETWORK_TESTS=1 pytest tests/acceptance/test_phase3.py -k live -v
```

Everything else in `test_phase3.py` (permissions, rate limiting,
calendar math, interchange, MCP tool wiring) runs by default, no network
needed.

```bash
pytest tests/acceptance/test_phase3.py
```

## Phase 2 (Critique)

Phases 0-2's own sections below are unchanged from before Phase 3.

- `src/dhra/independence.py` — the independence engine (section 7.3):
  recall-oriented candidate grouping (exact Jaccard over word 3-shingles,
  not MinHash — see [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md#open-questions-phase-2)
  #9), pairwise alignment (stdlib `difflib`), descent signal extraction
  (shared rare/error tokens — section 7.3's "single strongest available
  signal" — plus shared idiosyncratic phrasing), union-find cluster
  formation, and the three-way verdict
  (`INDEPENDENT`/`SHARED_DESCENT`/`UNDETERMINED`). `dedupe_by_descent()`
  is the "37 passages, 11 share a descent, count as one" collapse
  (section 18).
- `src/dhra/status.py` — extended: `assess_claim(independence_confirmed=...)`
  is the only path to `Status.CORROBORATED` (E2), and it's only ever set
  by `DHRARepo.assess_claim_with_independence()`, which actually ran the
  descent-clustering pipeline first. I6 now holds by *proof*, not by
  omission.
- `src/dhra/repo.py` — `assess_claim_with_independence()`: runs descent
  clustering over a claim's supporting locators, excludes
  non-representative cluster members reversibly
  (`ExclusionReason.DESCENT_CLUSTER_MEMBER`), collapses the supporting
  set, and only claims E2 when every remaining distinct-item pair was
  actually verdicted independent. `record_access_failure()`: a source
  that was tried and refused/failed is itself now an event (section
  9.2/11.4), feeding the bias report below.
- `src/dhra/bias.py` — `compute_bias_report()`: source concentration,
  period coverage gaps, expected-but-absent languages, and access
  failures, each a real, computed warning over the projection.
- `src/dhra/aggregate.py` — `aggregate_by_source()`: one real, drillable
  corpus map (items grouped by acquisition source, each bucket carrying
  its `item_ids`), with a `BiasReport` as a **mandatory** field of the
  response — there is no code path that returns aggregate data without
  one, which is how "shown *before* first aggregate results" (section
  12) is enforced without a UI/session layer to sequence it in yet.
- `src/dhra/disconfirm.py` — `disconfirm_search()`: runs
  caller-supplied refutation-oriented queries through the real search
  pipeline and reports which queries matched a passage (`has_query_matches()`; a match is not a refutation, its relation to the claim is for a researcher to assess). Query
  *generation* is explicitly the model's job (section 10) and isn't
  built here yet — same gap as claim-evidence-finding in
  [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md#open-questions-phase-2) #11.

**Exit test** (`tests/acceptance/test_phase2.py`): the seeded
`reprint_family` fixture (17 items: 11 reprints of one wire dispatch
sharing one garbled proper noun, plus 6 genuinely independent accounts)
collapses to exactly 7 witnesses, with the shared-error signal — the
actual garbled token — cited as the cluster's basis; the `skewed_corpus`
fixture (dominant source, uneven period coverage, an entirely absent
expected language, 2 access failures) produces a bias report carrying
all four findings as a mandatory part of the same response as the
aggregate data, never as a separate, skippable step. Plus E2 shown
reachable end-to-end (two genuinely independent accounts corroborate a
claim) and confirmed unreachable for the reprint family alone (collapses
to E5, not E2 — the whole point of the fixture).

```bash
pip install -e ".[dev]"
pytest tests/acceptance/test_phase2.py
```

## Phase 1 (Evidence)

- `src/dhra/transcribe.py` — pluggable `Transcriber` protocol. Real,
  working backends: `ManualTranscriber` (text), `TeiTranscriber` (TEI
  XML, stdlib `xml.etree`), `PdfToTextTranscriber` (shells out to the
  real system `pdftotext`), `TesseractTranscriber` (shells out to the
  real system `tesseract`, including real per-word confidence scoring).
  Only `eng` language data is installed — Ottoman/Arabic-script
  manuscript OCR needs its own trained data (Kraken/Transkribus, per
  section 16), not yet installed; see
  [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md#resolved-1) #6.
- `src/dhra/index.py` — literal, case-insensitive full-text search over
  representations via SQLite FTS5, rebuilt from the projection on every
  query (disposable, like `derived.db`). No orthographic variant
  expansion (section 8.2 is Phase 3 per the spec's own build order).
- `src/dhra/evidence.py` — `search()`: turns index hits into
  locator-bound `Passage`s with a stated rationale (section 8.1); a
  zero-hit result is qualified by the legibility of what was searched
  (mean character confidence, unreadable/below-quality exclusion counts)
  rather than an unqualified "no mentions found" (section 8.3).
- `src/dhra/response.py` — the two-channel `Response` contract (section
  10.1): `narrative` is rejected when `evidence` is empty (I10); every
  `Passage` is verbatim-checked against its stored representation before
  the response is built, raising (not warning) on mismatch (I2).
- `src/dhra/status.py` — the epistemic engine (section 7): `Status`
  E1–E8, `assess_claim()` (pure function, evidence sets → status — the
  model never assigns status itself, per section 10), the E6
  not-rendered-as-denial linter (I7), and a monotonicity guard rejecting
  a status rise unless the evidence set actually grew (rule 2). E2
  (CORROBORATED) is structurally unreachable in Phase 1 — there is no
  independence engine yet (that's Phase 2), so I6 holds by omission, not
  by a stub.
- `src/dhra/repo.py` — extended with `ingest_text`/`ingest_pdf`/
  `ingest_tei` (acquire + transcribe in one call) and
  `assess_claim`/`get_claim_assessment`/`claim_history`.

**Exit test** (`tests/acceptance/test_phase1.py`): traceability and
quotation fidelity both 100% across an adversarial text battery (smart
quotes, ligatures, soft hyphens, combining diacritics, RTL Arabic script);
absence-discipline passes (quality-qualified, non-denial E6). Plus the
section 13.2 claim-status tests that don't need Phase 2 (monotonicity,
demotion-on-contradiction, E2 unreachable) and real PDF/TEI ingestion
tests (`pdftotext` actually invoked, not mocked).

```bash
pip install -e ".[dev]"
pytest
```

Browser-based accessibility tests (axe-core via Playwright, `tests/acceptance/test_accessibility.py`) are excluded from the default run -- slow, and launch their own server process. Run them explicitly:

```bash
playwright install chromium
pytest -m e2e
```

## Phase 0 (Foundations)

Implemented per spec section 6:

- `src/dhra/models.py` — core entities (`Item`, `Acquisition`,
  `Representation`, `Quality`, `Assertion`, `DateClaim`, `Locator`,
  `ExclusionReason`) as frozen dataclasses. Nothing here is ever mutated
  in place.
- `src/dhra/store/blobs.py` — content-addressed, immutable blob store
  (I3, I4).
- `src/dhra/store/events.py` — append-only `events.jsonl`, the source of
  truth (section 5.1). No state change happens any other way.
- `src/dhra/store/projection.py` — `fold()`: pure replay of events into an
  in-memory `Projection`, plus `materialise_sqlite()` to build a disposable
  `derived.db` from it.
- `src/dhra/corpus.py` — `corpus_version_at(seq)`: immutable, hashed corpus
  manifests (I8). No single "active" representation per item — every
  representation of an included item is part of the corpus version;
  Phase 1 retrieval picks among them per query (resolved in
  [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md#resolved)).
- `src/dhra/trace.py` — the three-level activity trace (section 11.3).
- `src/dhra/export.py` — `export_corpus()` writes a self-describing,
  flat export; `reconstruct_from_export()` rebuilds state from it using
  **only stdlib**, no `dhra.models`/`dhra.store` imports, to actually
  demonstrate I12 ("reconstructable from the export alone").
- `src/dhra/repo.py` — `DHRARepo`, the ergonomic façade over the above
  (one method per event type) that tests and future phases call.

**Exit test** (`tests/acceptance/test_phase0.py`,
`test_phase0_exit_rebuild_from_events_and_export`): delete `derived.db`,
rebuild it by replaying `events.jsonl`; reconstruct an earlier corpus
version exactly (including an exclusion made at that point) despite later
events; export that version to a fresh directory and reconstruct it there
with a stdlib-only reconstructor. Plus the rest of the section 13.1/13.3
battery that is meaningfully testable before Phase 1 exists (exclusion
reversibility, version reconstruction, projection-rebuild determinism,
`DateClaim` rejecting a bare ISO date, mandatory `producer_version`,
walkable representation chains, `Locator` resolving-or-raising).

```bash
pip install -e ".[dev]"
pytest tests/acceptance/test_phase0.py
```

## What's left

All four spec phases (section 17's build order) are implemented. What
remains is the open-questions list in
[`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md) — every item a real, working
default that was either confirmed with the researcher or reasoned and
recorded rather than silently assumed. The ones most worth reading
before relying on this against real archival material:

- **#15** — redistribution restriction is recorded on every `Item` but
  nothing reads it yet, because nothing has needed to share/export to
  a third party for real yet.
- **#10** — the shared-error reference lexicon is a ~150-word
  placeholder; matters once this runs against a real corpus.
- **#19** — "shared corpora" has no account/permissions system, only
  "the event log is the shared medium."
- **#8** — status demotion doesn't yet flag dependent claims as
  `needs_review`.

## Shared model registry (optional)

Set `DHRA_MODELS_REGISTRY` to the lab's `models.yaml` (read-only; per-model
files in a sibling `trained/` directory are merged in) and the UI gains two
pickers: a transcription model on `/ingest` (image uploads) and a language
model on `/chat`. Unset (e.g. the Render demo), nothing changes.

Running a registry model needs the model gateway: set `DHRA_ATR_GATEWAY_URL`
and fill in `GatewayTranscriber` in `src/dhra/model_registry.py` from the
gateway's `/recognize` contract. Until then, choosing a registry model fails
with an explicit message (ingest: HTTP 503; chat: evidence-only plus the
reason) -- it never silently falls back to another engine, because the engine
is recorded as provenance.

## Internal deployment (university servers)

For a ready-made setup on one VM (Docker Compose, HTTPS, backups, restore) see
[deploy/vm/README.md](deploy/vm/README.md).

The defaults keep the public demo working. For an internal install turn on:

```
DHRA_ACCOUNTS_DIR=/srv/dhra/accounts
DHRA_SESSION_SECRET=<long random string>   # required with DHRA_REQUIRE_AUTH
DHRA_REQUIRE_AUTH=1        # every page (incl. /interpreter) needs a login
DHRA_SIGNUP=closed         # no self-service sign-up
DHRA_TRUST_PROXY=1         # only behind your own reverse proxy (TLS)
DHRA_PROXY_HOPS=1          # trusted proxies in front; X-Forwarded-For is read from the right
DHRA_ALLOWED_ORIGINS=https://dhra.example.org   # if the proxy changes the Host
dhra user-add alice        # administrators create accounts (password is prompted)
```

Always on: request-body limit (`DHRA_MAX_UPLOAD_MB`, default 25; interpreter 10),
same-origin check on every POST and WebSocket (CSRF), login/sign-up throttling,
audit `actor` taken from the session, `Secure` session cookie over https,
server-side logout, no `/docs`/`/openapi.json`, interpreter room/rate limits.
Limiters are per process (run a single worker, or add proxy-level limits).
Terminate TLS at the proxy and set a body-size limit there too.

## Interpreter on a university GPUStack

Set `GPUSTACK_BASE_URL` (e.g. `https://gpustack.unibe.ch/v1`) and
`GPUSTACK_API_KEY` to translate (`GPUSTACK_MODEL`, default `qwen3.8-27b`) and
transcribe (`GPUSTACK_STT_MODEL`, default `faster-whisper-large-v3`) there
first. If it cannot be reached (for example without VPN), it is skipped for a
minute and the other configured backends take over, **including external ones**
(Groq, GLM, Gemini). To keep audio and text inside the institution, leave those
keys empty. Reading translations aloud still uses Microsoft's online `edge-tts`
service.

## Signing in, and deleting data

With accounts enabled, people can sign up with a proven e-mail address (SMTP settings), or through SWITCH edu-ID,
Google or Apple (`dhra.web.oidc`); settings are listed in [deploy/vm/README.md](deploy/vm/README.md). The corpus is
otherwise append-only, with one exception (`dhra.erasure`): a signed-in person can delete their own sources, drafts or
whole account, which removes the content from the event log and from disk.

## Selectable language models

Besides GLM (`DHRA_GLM_BASE_URL` / `_API_KEY` / `_MODEL`, shown as the
`default` model), any OpenAI-compatible server can be offered in the sidebar
picker (shown when two or more models are configured) via `DHRA_LLM_MODELS`,
a JSON list:

```
DHRA_LLM_MODELS='[{"id":"qwen3.5-4b","label":"Qwen3.5 4B (local)",
  "base_url":"http://ollama:11434/v1","model":"qwen3.5-nothink",
  "api_key":"ollama","timeout":300}]'
```

`api_key_env` (the *name* of an environment variable) is preferred over a
literal `api_key`; local servers such as Ollama accept any placeholder key.
`extra` adds fields to the request body: Qwen3.5 on Ollama otherwise spends
its whole token budget on hidden reasoning and answers with nothing, and
`"extra": {"reasoning_effort": "none"}` turns that off (measured: 4 s instead
of 60 s and an empty reply). An empty reply of that kind is reported as an
error instead of being shown as an answer.
Z.AI's free tier works as such a profile, with the key taken from an existing
variable instead of being copied into the JSON:
`{"id":"glm","label":"GLM 4.7 Flash (Z.AI, free tier)","base_url":"https://api.z.ai/api/paas/v4","model":"glm-4.7-flash","api_key_env":"DHRA_GLM_API_KEY","timeout":90,"extra":{"thinking":{"type":"disabled"}}}`.
Without `thinking: disabled` the GLM-4.5+ "flash" models answer with hidden
reasoning only, and `glm-4.6` needs a paid resource package (error 1113). The
free tier is shared and often answers 429 (1302/1305, overloaded): the app
reports it and the other models stay available. Leave `DHRA_GLM_BASE_URL` empty
when using this profile, or GLM appears twice (the plain `default` entry has no
`extra`).
The choice is stored per browser as an id only, matched against this
allowlist; addresses and keys never reach the page. The model that actually
answered is recorded in the audit trail. A malformed value stops the app at
startup instead of silently dropping a model. Small local models (2-4B) are
noticeably weaker at research questions, rubrics and peer review than GLM;
the evidence search and status codes do not depend on any model.

## Licence

No open licence is granted at present: the source is visible, all rights are reserved. This may change later.
