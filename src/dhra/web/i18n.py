"""Web UI translations -- English, German, French.

Scope is deliberately the UI chrome only (nav, headings, labels, buttons,
static instructional/tutorial prose, and the E1-E8 status-code tooltip
meanings) -- never the corpus/evidence text itself (that's the
researcher's own primary sources; translating it would be a fidelity
violation, not a UI nicety), and never the dynamically-generated domain
text that comes back from `dhra.evidence`, `dhra.bias`, `dhra.chat`,
`dhra.research_assistant`, etc. (evidence rationale strings, absence
notes, bias-report warnings, claim-assessment notes, GLM answers).
Those are produced by core modules shared with the CLI and MCP server;
localizing them would mean threading a `lang` parameter through the
whole domain layer, a materially bigger project than a trilingual web
chrome. `dhra ingest`/`dhra search`/etc. command examples inside
`<pre><code>` blocks are also left untranslated on purpose -- they are
literal, copy-pasteable shell commands, identical in every language.

Every value may contain literal HTML (a `<code>`, `<a>`, `<em>`) --
these are static, developer-authored strings, never user input, so
templates render them with `| safe` uniformly rather than tracking
which keys need it.
"""

from __future__ import annotations

from markupsafe import Markup

from dhra.web.i18n_it import IT
from dhra.web.i18n_scholarship import SCHOLARSHIP

LANGUAGES = ("en", "de", "fr", "it")
DEFAULT_LANGUAGE = "en"

LANGUAGE_LABELS = {"en": "EN", "de": "DE", "fr": "FR", "it": "IT"}
# each language in its own words, shown when hovering over its button
LANGUAGE_NAMES = {"en": "English", "de": "Deutsch", "fr": "Français", "it": "Italiano"}

TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        'nav.events': 'Events & CFPs',
        'events.title': 'Conferences, workshops &amp; CFPs',
        'events.meta': 'Scan public feeds for conferences, workshops and calls for papers matching your keywords, with a regular report.',
        'events.lede': 'Public RSS/Atom feeds and calendars (WikiCFP, H-Soz-Kult, &hellip;) scanned for your keywords. No background process: click <strong>Check now</strong>, or schedule <code>dhra events report --check --out report.md</code> in your own cron for a regular report.',
        'events.error_prefix': 'Check failed:',
        'events.warn_prefix': 'Some feeds failed:',
        'events.keywords_heading': 'Keywords',
        'events.col_keyword': 'keyword',
        'events.no_keywords': 'No keywords &mdash; every feed item is listed. Add one to filter.',
        'events.keyword_placeholder': 'e.g. digital humanities',
        'events.add_keyword': 'Add keyword',
        'events.feeds_heading': 'Feeds',
        'events.feeds_note': 'Feeds are managed by the operator: <code>dhra events feed-add URL LABEL</code>.',
        'events.report_link': 'Report (Markdown)',
        'events.list_heading': 'Events ({n})',
        'events.deadline': 'deadline',
        'events.event_date': 'event',
        'events.no_date': 'date not stated',
        'events.none': 'Nothing yet &mdash; click Check now.',
        # --- app chrome / nav ---------------------------------------------------
        "app.tagline_eyebrow": "Digital Humanities Research Assistant",
        "app.tagline": "Evidence before narrative, always.",
        "app.tagline_subtitle": "Trace every insight back to its source.",
        "nav.search": "Search",
        "nav.chat": "Chat",
        "nav.add_item": "Add item",
        "nav.claims": "Claims",
        "nav.aggregate": "Aggregate",
        "nav.exclusions": "Exclusions",
        "nav.trace": "Trace",
        "nav.discovery": 'Literature',
        "discovery.title": 'Literature discovery',
        "discovery.lede": 'Search open bibliographic catalogues, keep a reading list and export it. Search words are sent to the providers you tick.',
        "discovery.disabled": 'No catalogue provider is switched on for this installation (the operator sets DHRA_DISCOVERY_PROVIDERS). The links below the form search elsewhere.',
        "discovery.query": 'Keywords, title, author or DOI',
        "discovery.year_from": 'From year',
        "discovery.year_to": 'To year',
        "discovery.type": 'Type',
        "discovery.any": 'any',
        "discovery.terms": 'terms',
        "discovery.search": 'Search',
        "discovery.elsewhere": 'Search directly on:',
        "discovery.results": 'Results',
        "discovery.problem_limit": 'too many requests just now; not answered',
        "discovery.problem_quota": 'daily allowance used up; not asked',
        "discovery.problem_failed": 'did not answer',
        "discovery.partial": 'These results are incomplete: not every provider answered.',
        "discovery.not_evidence": 'Catalogue records, not evidence: they enter no claim. Coverage is never complete.',
        "discovery.open_access": 'open access',
        "discovery.save": 'Save to list',
        "discovery.is_saved": 'On your list',
        "discovery.saved": 'Reading list',
        "discovery.export": 'Export:',
        "discovery.remove": 'Remove',
        "discovery.none_saved": 'Nothing saved yet.',
        "discovery.error_limit": 'Too many searches in the last hour. Try again later.',
        "discovery.error_input": 'Check the query and the years.',
        "nav.review": 'Literature review',
        "nav.citations": 'Citations',
        "review.title": 'Literature review',
        "review.lede": 'Screen your reading list, record why you exclude, and build an evidence matrix. All judgements here are yours.',
        "review.matrix": 'Evidence matrix (CSV)',
        "review.report": 'Review report (Markdown)',
        "review.criteria": 'Inclusion and exclusion criteria',
        "review.save": 'Save',
        "review.screen": 'Screen',
        "review.reason": 'Reason (required to exclude)',
        "review.topic": 'Topic',
        "review.field": 'Kind of note',
        "review.basis": 'What you read',
        "review.text": 'Note',
        "review.locator": 'Passage in your corpus (required for full text)',
        "review.add_note": 'Add note',
        "review.decision_undecided": 'Not yet screened',
        "review.decision_include": 'Included',
        "review.decision_exclude": 'Excluded',
        "review.field_finding": 'Finding',
        "review.field_method": 'Method',
        "review.field_limitation": 'Limitation',
        "review.field_disagreement": 'Disagreement',
        "review.field_question": 'Research question',
        "review.field_note": 'Note',
        "review.basis_metadata": 'catalogue entry only',
        "review.basis_abstract": 'abstract',
        "review.basis_full_text": 'full text',
        "citations.title": 'Citation explorer',
        "citations.lede": 'What a publication cites and what cites it, as recorded by OpenAlex. A citation does not mean agreement, and a count is not reliability.',
        "citations.disabled": 'The citation explorer needs the OpenAlex provider; the operator has not switched it on.',
        "citations.direction": 'Show',
        "citations.references": 'Cited by this work',
        "citations.citations": 'Works citing it',
        "citations.show": 'Show',
        "citations.year": 'Year',
        "citations.publication": 'Publication',
        "citations.truncated": 'only the newest are shown',
        "citations.error_input": 'Enter a DOI.',
        "citations.error_unknown": 'OpenAlex has no record of this DOI.',
        "citations.error_limit": 'Too many requests just now. Try again later.',
        "citations.error_quota": 'The daily allowance is used up.',
        "citations.error_failed": 'OpenAlex did not answer.',
        "discovery.plan": 'Suggest search queries (language model)',
        "discovery.plan_help": 'The model only proposes wording. You choose what to run; results always come from the catalogues.',
        "discovery.question": 'Research question',
        "discovery.propose": 'Propose',
        "discovery.error_plan": 'No usable proposals from the language model.',
        "review.new_citations": 'Look for new citations of included publications',
        "review.found": 'New citing publications:',
        "review.landscape": 'Coverage of this reading list',
        "review.landscape_help": 'About the records collected here only. A gap is a question to check, not a finding about the scholarship.',
        "review.dimension": 'Dimension',
        "review.counts": 'Count',
        "review.dim_languages": 'Languages (? = not stated)',
        "review.dim_decades": 'Decades',
        "review.dim_types": 'Types',
        "review.dim_decisions": 'Screening',
        "review.dim_searched": 'Catalogues: queries / unanswered',
        "fulltext.add": 'Full text',
        "fulltext.find": 'Look for an open-access copy',
        "fulltext.confirm": 'Download this copy into your corpus?',
        "fulltext.licence": 'Licence',
        "fulltext.no_licence": 'not stated; check before redistributing',
        "fulltext.download": 'Download',
        "fulltext.cancel": 'Cancel',
        "fulltext.file": 'Your copy (PDF, text, TEI)',
        "fulltext.basis": 'Why you may use it',
        "fulltext.upload": 'Add to corpus',
        "fulltext.in_corpus": 'In your corpus:',
        "fulltext.error_unknown": 'That publication is not on the reading list.',
        "fulltext.error_no_doi": 'Without a DOI no open copy can be looked up.',
        "fulltext.error_none": 'OpenAlex knows no open-access PDF of this publication.',
        "fulltext.error_quota": 'Too many requests just now. Try again later.',
        "fulltext.error_failed": 'The service did not answer.',
        "fulltext.error_refused": 'That address can not be fetched.',
        "fulltext.error_robots": 'The site does not allow automated retrieval. Download it in your browser and upload it here.',
        "fulltext.error_restricted": 'Access is restricted. If you may read it, upload your own copy.',
        "fulltext.error_not_pdf": 'The address did not deliver a PDF (often a landing or sign-in page).',
        "fulltext.error_too_large": 'The file is too large for this server.',
        "fulltext.error_input": 'Invalid request.',
        "nav.debates": 'Debates',
        "debates.title": 'Scholarly debates',
        "debates.lede": 'Record which publication holds which position. DHRA points out what your record lacks; it does not decide who is right.',
        "debates.question": 'Question under debate',
        "debates.open": 'Open debate',
        "debates.add": 'Add a publication to a position',
        "debates.position": 'Position',
        "debates.publication": 'Publication',
        "debates.observed": 'To check (about the publications collected here only):',
        "debates.search_other": 'Search for further positions',
        "debates.obs_one_side": 'Fewer than two positions recorded; the opposing view has not been collected',
        "debates.obs_same_author": 'Every publication for this position shares an author, so they are not separate voices',
        "debates.obs_unread": 'No full-text passage supports this attribution yet',
        "debates.obs_both_sides": 'Listed under more than one position',
        "debates.obs_languages": 'No publication recorded in these languages',
        "debates.obs_one_period": 'All publications fall within a short period',
        "nav.audio": 'Recordings',
        "audio.title": 'Recordings',
        "audio.lede": 'Add interviews and other recordings as sources. They are transcribed on this server and sent to no outside service.',
        "audio.file": 'Recording',
        "audio.language": 'Language',
        "audio.detect": 'detect',
        "audio.reference": 'Title or archive reference',
        "audio.consent": 'I declare that the people recorded consented to this use.',
        "audio.detail": 'Consent details (optional: who, when, which uses)',
        "audio.add": 'Add and transcribe',
        "audio.declared_by": 'consent declared by',
        "audio.transcript": 'Machine transcript (check against the recording)',
        "audio.open": 'Open as source',
        "audio.waiting": 'Being transcribed. Reload the page in a while.',
        "audio.failed": 'Transcription failed.',
        "audio.no_text": 'No transcript yet.',
        "audio.again": 'Transcribe',
        "audio.withdraw": 'Consent withdrawn: delete',
        "audio.withdraw_confirm": 'Delete the recording, its transcript and what rests on it, for good.',
        "tutorial.literature_title": 'Literature, debates and recordings',
        "tutorial.literature_body": '<a href="/discovery">Literature</a> searches open catalogues (if the operator switched them on) and keeps a reading list. In the <a href="/review">review</a> you include or exclude with reasons and add your own copy or an open-access PDF to the corpus. <a href="/citations">Citations</a> shows what a work cites and who cites it. In <a href="/debates">debates</a> you record positions; DHRA only says what the record lacks. <a href="/audio">Recordings</a> are accepted with a consent declaration, transcribed on this server and can be erased if consent is withdrawn.',
        "tutorial.access_title": 'Models and your own keys',
        "tutorial.access_body": 'The institution’s models are only for members of the University of Bern and admitted academic accounts. Under <a href="/connections">connections</a> you can add your own API key (if the operator set up key storage) and choose it as your model; it is never chosen for you. On your account page you can sign out everywhere.',
        "nav.updates": "Updates",
        "nav.assistant": "Research &amp; Teaching",
        "nav.tutorial": "Getting started",
        "footer.corpus": "corpus",
        # --- search.html ---------------------------------------------------------
        "search.title": "Evidence search",
        "search.lede": 'Literal, locator-bound. New here? <a href="/tutorial">Getting started &rarr;</a>',
        "search.placeholder": "literal query",
        "search.button": "Search",
        "search.variants_note": "Orthographic variants also searched: {variants}",
        "search.evidence_heading": "Evidence ({n})",
        "search.rationale_prefix": "rationale:",
        "search.use_as_evidence": "use as evidence for a claim &rarr;",
        "search.narrative_badge": "Generated -- not verified, not reproducible (see docs)",
        "search.decision_trace": "decision trace &rarr;",
        # --- chat.html -------------------------------------------------------------
        "chat.title": "Chat",
        "chat.lede": "Every answer is grounded in a real search of the corpus, shown above the "
        'answer, with its own locator. No evidence, no answer &mdash; the model '
        'never guesses. <a href="/tutorial">Getting started &rarr;</a>',
        "chat.not_configured": "No LLM backend configured &mdash; showing evidence only, no generated answer. "
        "Set <code>DHRA_GLM_BASE_URL</code> / <code>DHRA_GLM_API_KEY</code> to enable answers.",
        "chat.you": "You:",
        "chat.evidence_label": "Evidence:",
        "chat.source_link": "[source]",
        "chat.llm_error_prefix": "Couldn't reach the LLM backend just now, showing evidence only.",
        "chat.check_note": "Citation check by DHRA, not by the model: it shows whether each citation points to an excerpt above, not whether the excerpt supports the sentence.",
        "chat.check_unknown": "Cites that match no excerpt shown to the model:",
        "chat.check_uncited": "Sentences without a citation:",
        "chat.cites_nothing": "This answer cites no excerpt, so none of it can be traced to a source.",
        "chat.short_claims": "These very short statements are too short to check against a source, so treat them as unverified:",
        "chat.role_limited": "These sentences rest only on sources a researcher recorded as satire, a repeat of another report, a secondary summary or a transcription. Treat them as no first-hand support:",
        "chat.search_error": "The search failed, so nothing was looked up. This is not the same as finding nothing.",
        "chat.problem_banner": "Warning: this answer cites a place that was not shown to the model, or puts in quotation marks words that are in no excerpt. Do not rely on it without checking the excerpts above.",
        "chat.show_anyway": "Show the answer anyway",
        "chat.unsourced_badge": "no source",
        "chat.unsourced_title": "This sentence cites no excerpt",
        "chat.check_quotes": "Quoted words that appear in no excerpt shown to the model, word for word:",
        "chat.generated_badge": "Generated -- grounded only in the evidence above",
        "chat.placeholder": "Ask about your corpus...",
        "chat.send": "Send",
        "chat.action_find_supporting": "Find supporting evidence",
        "chat.action_find_contradicting": "Find contradicting evidence",
        "chat.action_compare_sources": "Compare sources",
        "chat.action_identify_gaps": "Identify gaps",
        # --- ingest.html -----------------------------------------------------------
        "ingest.title": "Add an item",
        "ingest.description": "Manual upload only (section 9.2's licence/rate-limit gating applies to "
        "real archive acquisition, not to material you already have). Paste text, "
        "or upload a file &mdash; <code>.pdf</code> uses <code>pdftotext</code>, "
        "<code>.png/.jpg/.tif</code> uses Tesseract OCR, <code>.xml/.tei</code> is "
        "parsed as TEI, anything else is stored as plain text.",
        "ingest.source_id_label": "Source id",
        "ingest.access_basis_label": "Access basis",
        "ingest.licence_label": "Licence id (optional)",
        "ingest.reference_label": "Original reference / URL (optional)",
        "ingest.paste_label": "Paste text",
        "ingest.paste_placeholder": "leave empty if uploading a file",
        "ingest.file_label": "...or upload a file",
        "ingest.submit": "Add item",
        "models.htr_label": "Transcription model (images)",
        "models.default_engine": "Default engine (Tesseract)",
        "models.llm_label": "Language model",
        "models.llm_gone": "The model you chose is not available to you. Choose another one; nothing was sent.",
        "models.default_llm": "Default model",
        "models.gateway_note": "Models come from the shared lab registry. Registry models run through the model gateway, which is not configured yet.",
        # --- locator.html ------------------------------------------------------------
        "locator.title": "Resolved passage",
        "locator.provenance": "Provenance",
        "locator.source": "source",
        "locator.method": "method",
        "locator.retrieved": "retrieved",
        "locator.access_basis": "access basis",
        "locator.licence": "licence",
        "locator.unknown": "(unknown)",
        "locator.redistributable": "redistributable",
        "locator.redistributable_unknown": "(unknown -- unknown is not permission)",
        "locator.original_reference": "original reference",
        "locator.representation": "Representation",
        "locator.kind": "kind",
        "locator.producer": "producer",
        "locator.ocr_quality": "OCR quality signal",
        "locator.ocr_quality_note": "(transcription quality, not an epistemic judgement)",
        "locator.annotations": "Annotations",
        "locator.resolved": "resolved",
        "locator.no_annotations": "No annotations yet.",
        "locator.your_name": "Your name",
        "locator.note": "Note",
        "locator.add_annotation": "Add annotation",
        # --- exclusions.html --------------------------------------------------------
        "exclusions.title": "Exclusions",
        "exclusions.description": "Reversible annotations, never deletion (I4). Restore is one click.",
        "exclusions.col_item": "item",
        "exclusions.col_reason": "reason",
        "exclusions.col_actor": "actor",
        "exclusions.col_ts": "ts",
        "exclusions.restore": "Restore",
        "exclusions.none": "No active exclusions.",
        # --- updates.html -------------------------------------------------------------
        "updates.title": "Literature updates",
        "updates.lede": "Saved queries re-run against OpenAlex's open works index on demand &mdash; "
        "no background process, so nothing is \"watching\" between checks. Click "
        "<strong>Check now</strong> whenever you want, or run <code>dhra watch check</code> "
        'from your own cron for real periodicity. <a href="/tutorial">Getting started &rarr;</a>',
        "updates.error_prefix": "Couldn't reach OpenAlex just now:",
        "updates.queries_heading": "Watch queries",
        "updates.col_query": "query",
        "updates.col_added_by": "added by",
        "updates.remove": "Remove",
        "updates.none_yet": "No watch queries yet &mdash; add one below.",
        "updates.query_placeholder": "e.g. Ottoman manuscripts",
        "updates.add_query": "Add query",
        "updates.check_now": "Check now",
        "updates.new_heading": "New ({n})",
        "updates.no_authors": "(no listed authors)",
        "updates.open_link": "open &rarr;",
        "updates.found_prefix": "found",
        "updates.dismiss": "Dismiss",
        "updates.no_new": "No new matches since the last check.",
        "updates.dismissed_heading": "Dismissed ({n})",
        "updates.restore": "Restore",
        # --- aggregate.html ------------------------------------------------------------
        "aggregate.bias_title": "Bias report",
        "aggregate.bias_description": "Shown before any aggregate result, unprompted (section 12) &mdash; "
        "{n} items in the active corpus.",
        "aggregate.no_warnings": "No warnings raised by this report.",
        "aggregate.title": "Aggregate: items by source",
        "aggregate.col_source": "source",
        "aggregate.col_items": "items",
        "aggregate.col_drilldown": "drill down",
        # --- claims.html -----------------------------------------------------------------
        "claims.title": "Claims",
        "claims.new_link": "+ assess a new claim",
        "claims.col_status": "status",
        "claims.col_claim": "claim",
        "claims.none": "No claims assessed yet.",
        # --- claim_new.html --------------------------------------------------------------
        "claim_new.title": "Assess a claim",
        "claim_new.description": "Status is assigned by deterministic code from the evidence you list here &mdash; "
        "never by the model, never as a number (section 10). One locator per line: "
        "<code>item_id,rep_id,start,end</code>.",
        "claim_new.claim_id_label": "Claim id",
        "claim_new.claim_text_label": "Claim text",
        "claim_new.actor_label": "Actor",
        "claim_new.supporting_label": "Supporting locators",
        "claim_new.contradicting_label": "Contradicting locators",
        "claim_new.negating_label": "Negating locators (source positively asserts non-occurrence)",
        "claim_new.independence_label": "Run the independence engine over the supporting locators first (contradicting passages are kept; E2 also needs your recorded grounds for independence)",
        "claim_new.removal_label": "Reason, if you leave out contradicting or negating passages recorded for this claim before",
        "claim_new.submit": "Assess",
        # --- claim_detail.html -----------------------------------------------------------
        "claim_detail.hover_note": "(hover for meaning &mdash; never shown as a number)",
        "claim_detail.supporting": "Supporting",
        "claim_detail.contradicting": "Contradicting",
        "claim_detail.negating": "Negating",
        "claim_detail.strip_status": "Status",
        "claim_detail.strip_independence": "Independence",
        "claim_detail.independence_recorded": "Grounds recorded",
        "claim_detail.independence_none": "Not shown",
        "claim_detail.supports": "Supports",
        "claim_detail.contradicts": "Contradicts",
        "claim_detail.negates": "Negates",
        "claim_detail.about_status": "About this status",
        "claim_detail.history": "History",
        "claim_detail.clusters": "Sources sharing a descent",
        "claim_detail.clusters_help": "Each group counts as one witness. Choose which source stands for it; the others are then excluded and can be restored.",
        "claim_detail.cluster_choose": "Use the selected source as representative",
        "claim_detail.cluster_confirmed": "Other members of this group have been excluded.",
        "claim_detail.independence": "Grounds for independence",
        "claim_detail.independence_help": "Little shared wording does not prove independence: a translation or paraphrase looks the same. Sources count as separate witnesses (E2) only with your recorded grounds. A detected shared descent is not overridden.",
        "claim_detail.grounds": "Why these sources do not depend on one another",
        "claim_detail.judgements": "Independence judgements behind this status",
        "claim_detail.withdraw": "Withdraw judgement",
        "claim_detail.withdraw_reason": "Why is it withdrawn?",
        "claim_detail.old_rule": "This corroboration (E2) has no recorded independence judgement behind it, for example because it was assessed under an earlier rule. Treat it as unconfirmed and reassess; check too that no contradicting passage was left out.",
        "claims.reassess_flag": "reassess",
        "candidates.title": "Candidates by meaning",
        "candidates.lede": "Pairs that may be translations or paraphrases of one another. A candidate is a question, never a verdict.",
        "candidates.none": "No pair is close enough to be proposed. This does not show independence.",
        "candidates.button": "Look for translations and paraphrases",
        "candidates.unavailable": "No embedding model is available to you.",
        "nav.integrity": "Review &amp; labels",
        "integrity.title": "Review, labels and teaching",
        "integrity.lede": "What needs another look, how sensitive each source is, and teaching material that keeps the status of every claim.",
        "integrity.review": "Needs review",
        "integrity.none": "Nothing is flagged.",
        "integrity.checked": "What did you check?",
        "integrity.resolve": "Mark as reviewed",
        "integrity.labels": "Classification of sources",
        "integrity.labels_help": "A labelled source is only sent to models allowed for its label. Restricted and community-protocol sources stay out of exports and overviews unless unlocked with a reason. Unlabelled sources are not restricted.",
        "integrity.source": "Source or transcription id",
        "integrity.label": "Label",
        "integrity.justification": "Justification",
        "integrity.save": "Record",
        "integrity.unlock": "Unlock",
        "integrity.lock": "Lock again",
        "integrity.infer": "Inference from stated premises (E3)",
        "integrity.infer_help": "It is never stronger than its weakest premise; a chain longer than three steps is refused.",
        "integrity.claim_id": "Id of the new claim",
        "integrity.claim_text": "Wording",
        "integrity.premises": "Premise claim ids, one per line",
        "integrity.premises_head": "Premises",
        "integrity.teach": "Teaching material from assessed claims",
        "integrity.teach_help": "One statement per line: claim id | your wording (optional) | what a simplification leaves out (optional). Wording that sounds certain is refused for contested, single-witness, unsupported and out-of-scope claims.",
        "integrity.deck_title": "Title",
        "integrity.statements": "Statements",
        "integrity.format": "Format",
        "integrity.build": "Build",
        "integrity.metrics": "Measures recorded but not optimised",
        "integrity.metrics_help": "Faster or longer is not better here.",
        "integrity.metrics_warning": "Answers are arriving faster while fewer complications surface. Treat this as a regression to look into.",
        "integrity.m_began": "Session",
        "integrity.m_length": "Length (s)",
        "integrity.m_first": "First answer (s)",
        "integrity.m_docs": "Documents",
        "integrity.m_complications": "Complications",
        "claim_new.about_literature": "This claim is about the scholarly literature, not about the past (allows catalogue records and abstracts as passages).",
        "student.place": "Student text is processed by",
        "student.retention": "The feedback is deleted after this many days:",
        "student.not_here": "Rubric feedback is available only in your own workspace with a model of the institution or on this machine. Nothing is sent elsewhere.",
        "student.notice": "Template for informing students",
        "tutorial.integrity_body": "flags claims and decks that a corpus change affects, classifies sensitive sources, records inferences with their premises and builds slides that show each claim’s status. Terminal: dhra review, dhra label, dhra claims infer, dhra teach.",
        "claim_detail.independence_submit": "Record and reassess",
        "claim_detail.col_status": "status",
        "claim_detail.col_note": "note",
        "claim_detail.reassess": "+ reassess with new evidence",
        # --- trace.html ------------------------------------------------------------------
        "trace.title": "Decision trace",
        "trace.filter_placeholder": "task id (blank = everything)",
        "trace.filter_button": "Filter",
        "trace.level1": "Level 1 &mdash; summary",
        "trace.event_count": "{n} event(s)",
        "trace.for_task": "for task",
        "trace.col_type": "type",
        "trace.col_count": "count",
        "trace.level2": "Level 2 &mdash; decisions",
        "trace.level2_desc": "Every discretionary judgement: exclusions, restorations, claim assessments, approvals.",
        "trace.col_seq": "seq",
        "trace.col_ts": "ts",
        "trace.none_pick_task": "None &mdash; pick a task to see level 2/3.",
        "trace.none": "None.",
        "trace.level3": "Level 3 &mdash; raw",
        # --- assistant.html ----------------------------------------------------------------
        "assistant.title": "Research &amp; Teaching assistant",
        "assistant.lede": "The model only ever proposes &mdash; every result below is a reviewable draft, "
        'never applied automatically. <a href="/tutorial">What\'s grounded vs. not &rarr;</a>',
        "assistant.not_configured": "No LLM backend configured. Set <code>DHRA_GLM_BASE_URL</code> and "
        '<code>DHRA_GLM_API_KEY</code> (see <a href="/tutorial">Getting started</a>) '
        "before using anything on this page.",
        "assistant.research_heading": "Research",
        "assistant.suggest_title": "Suggest research questions",
        "assistant.suggest_desc": "Searches your corpus for the topic, shows the model only real matching excerpts.",
        "assistant.topic_label": "Topic / query",
        "assistant.your_name_label": "Your name",
        "assistant.suggest_button": "Suggest",
        "assistant.disconfirm_title": "Disconfirmation search",
        "assistant.disconfirm_desc": "The model proposes refutation-oriented search phrases for a claim; real corpus search runs each one for real.",
        "assistant.claim_text_label": "Claim to try to disprove",
        "assistant.disconfirm_button": "Search for refutation",
        "assistant.review_title": "Review a paper against your corpus",
        "assistant.review_desc": "Extracts candidate claims (proposal), finds real corpus evidence for each. Never assigns a status.",
        "assistant.paper_text_label": "Paper text",
        "assistant.review_button": "Review",
        "assistant.teaching_heading": "Teaching",
        "assistant.exam_title": "Draft exam questions",
        "assistant.course_material_label": "Course material",
        "assistant.n_questions_label": "How many questions",
        "assistant.draft_button": "Draft",
        "assistant.rubric_title": "First-pass rubric reading",
        "assistant.rubric_desc": "Never a grade &mdash; flags points against your rubric for you to review.",
        "assistant.rubric_label": "Rubric",
        "assistant.student_submission_label": "Student submission",
        "assistant.read_button": "Read",
        "assistant.reading_list_title": "Reading list / syllabus",
        "assistant.reading_list_desc": "Two parts: real excerpts from your own corpus, and separately-labelled "
        "<strong>unverified</strong> suggestions (book chapters, articles) from the "
        "model's own knowledge &mdash; check every one before adding it to a syllabus.",
        "assistant.reading_list_websearch_on": "Web search is configured: secondary readings are grounded in real, retrieved results instead of the model's own recall.",
        "assistant.reading_list_websearch_off": "No web search backend configured (<code>DHRA_SEARXNG_URL</code>) &mdash; secondary readings still come from the model's own recall, unverified.",
        "assistant.course_topic_label": "Course topic",
        "assistant.reading_list_button": "Draft reading list",
        # --- tutorial.html ------------------------------------------------------------------
        "tutorial.title": "Getting started",
        "tutorial.lede": "DHRA keeps every claim traceable to a source, and shows you when it can't. "
        "Everything below works the same whether you click through this page or "
        "type <code>dhra</code> commands in a terminal &mdash; use whichever fits "
        "the moment.",
        "tutorial.step1_heading": "1. Add something to the corpus",
        "tutorial.step1_body": '<a href="/ingest">Add item &rarr;</a> &mdash; paste text, or upload a '
        "<code>.pdf</code>/<code>.png</code>/<code>.jpg</code>/<code>.tif</code>/<code>.xml</code> "
        "file. PDFs are read with <code>pdftotext</code>, images with real Tesseract "
        "OCR &mdash; not simulated. You'll land on the new item's page once it's in.",
        "tutorial.terminal_equivalent": "Terminal equivalent:",
        "tutorial.step2_heading": "2. Search it",
        "tutorial.step2_body": '<a href="/evidence">Search &rarr;</a> is literal, case-insensitive full-text '
        "search. A hit shows you exactly where it came from (a locator you can "
        "click to see the full source and its provenance) and why it matched. A "
        "miss tells you how much of the corpus was actually searched and how "
        'legible it was &mdash; never just "not found".',
        "tutorial.step3_heading": "3. Assess a claim",
        "tutorial.step3_body": "Found evidence for something? Click <em>use as evidence for a claim</em> "
        'next to any search result, or go to <a href="/claims">Claims &rarr;</a> '
        "directly. Several sources count as independent witnesses only once you "
        "record why on the claim&rsquo;s page: a translation is not a second witness. "
        "You can withdraw such a judgement there at any time. "
        "You write the claim in your own words and list the locators "
        "that support (or contradict, or negate) it &mdash; DHRA's own code "
        "decides the status from that list, never a model, never a number:",
        "tutorial.status_attested": "attested",
        "tutorial.status_single_witness": "single witness",
        "tutorial.status_contested": "contested",
        "tutorial.status_unsupported": "unsupported",
        "tutorial.step3_hover_note": "Hover any status code anywhere in the app to see what it means &mdash; that tooltip is the only place a status's meaning lives.",
        "tutorial.step4_heading": "4. Check the corpus for bias",
        "tutorial.step4_body": '<a href="/aggregate">Aggregate &rarr;</a> always shows a bias report '
        "first &mdash; source concentration, uneven date coverage, languages you "
        "expected but never see, failed acquisitions &mdash; before any breakdown "
        "of the corpus itself. It's not something you have to remember to check.",
        "tutorial.step5_heading": "5. Exclude, don't delete",
        "tutorial.step5_body": "Bad OCR, wrong date range, off-topic &mdash; excluding an item takes it "
        "out of search and aggregates, but the item itself is never deleted. "
        '<a href="/exclusions">Exclusions &rarr;</a> lists every one, grouped by '
        "reason, restorable in one click.",
        "tutorial.step6_heading": "6. Track new publications",
        "tutorial.step6_body": 'Save a keyword query and <a href="/updates">Updates &rarr;</a> checks '
        "it against OpenAlex's open works index whenever you ask &mdash; no "
        "background process, so nothing is watching between checks. New matches "
        "show title, authors, date and a link; dismiss the ones you don't need, "
        "restore them if you change your mind.",
        "tutorial.step7_heading": "7. See exactly what happened",
        "tutorial.step7_body": '<a href="/trace">Trace &rarr;</a> is the audit trail: every search, '
        "every exclusion, every claim assessment, as an event with a timestamp. "
        "Nothing in this app changes corpus state outside that log.",
        "tutorial.terminal_heading": "Working from a terminal or a script",
        "tutorial.terminal_body": "Every command above is real, scriptable, and talks to the same store "
        "directory as this page &mdash; point <code>--store</code> (or the "
        "<code>DHRA_STORE_DIR</code> environment variable) at it:",
        "tutorial.terminal_mcp_note": "An MCP-connected agent (e.g. Claude Code/Desktop) can also "
        "drive DHRA directly &mdash; see <code>dhra.mcp_server</code> in the repo.",
        "tutorial.download_heading": "Get your own copy",
        "tutorial.download_body": "This site is a shared demo &mdash; its data resets on restart and isn't "
        "private. For a persistent, private corpus, run DHRA on your own machine: "
        '<a href="https://github.com/Kutlu24/dhra/releases">download a ready-to-run copy</a> '
        "(no terminal needed), or "
        '<a href="https://github.com/Kutlu24/dhra">clone the source</a> and follow the '
        "install instructions in the README.",
        # --- status meanings (E1-E8 tooltips) ------------------------------------------------
        "status.attested": "E1 -- explicitly stated in a source in the corpus.",
        "status.corroborated": "E2 -- attested in &gt;=2 sources that passed an independence check.",
        "status.inferred": "E3 -- follows from E1/E2 by a stated chain.",
        "status.contested": "E4 -- sources in the corpus disagree.",
        "status.single_witness": "E5 -- one source, reliability unestablished.",
        "status.unsupported": "E6 -- not found; scope of search stated. Not evidence of non-occurrence.",
        "status.negative": "E7 -- a source positively asserts non-occurrence.",
        "status.out_of_scope": "E8 -- this corpus cannot in principle address this claim.",
        # --- status short labels (status_badge macro) -----------------------------------
        "status_label.attested": "Attested",
        "status_label.corroborated": "Corroborated",
        "status_label.inferred": "Inferred",
        "status_label.contested": "Contested",
        "status_label.single_witness": "Single witness",
        "status_label.unsupported": "Unsupported",
        "status_label.negative": "Negative",
        "status_label.out_of_scope": "Out of scope",
        # --- v2 nav (base.html) -----------------------------------------------------------
        "nav.section_research": "Research",
        "nav.section_sources": "Sources",
        "nav.section_audit": "Audit",
        "nav.section_teaching": "Teaching",
        "nav.overview": "Overview",
        "nav.evidence": "Evidence",
        "nav.research_assistant": "Research Assistant",
        "nav.analysis": "Analysis",
        "nav.corpus": "Corpus",
        "nav.add_sources": "Add Sources",
        "nav.help": "Help",
        "nav.section_ecosystem": "Ecosystem",
        "nav.interpreter": "Simultaneous Interpreter",
        "nav.compliance_assistant": "DSG & DSA Compliance Assistant",
        # --- footer (base.html) and legal pages (privacy.html / terms.html) ---------------
        "footer.about": "About",
        "footer.privacy": "Privacy",
        "footer.terms": "Terms",
        "footer.contact": "Contact",
        "footer.copyright": "&copy; 2026 DHRA &mdash; Digital Humanities Research Assistant. All rights reserved.",
        "footer.operator": "Maintained by the DHRA project. A non-profit, research-oriented tool for evidence-grounded research in the digital humanities.",
        "legal.title": "Privacy Policy",
        "legal.updated": "Last updated",
        "legal.overview_h": "Overview",
        "legal.overview_p": "DHRA (Digital Humanities Research Assistant \u2014 the web application at this site) is an evidence-grounded research tool for the digital humanities. This policy explains what data this site processes and why.",
        "legal.sources_h": "What we process",
        "legal.sources_p": "In the public demo deployment no account is required and no personal data is collected to use the site: uploaded source material, searches, claims and audit trails are processed in memory/server-side storage for the duration of the session and are reset on restart. The session cookie (dhra_lang) only records your chosen language.",
        "legal.accounts_h": "Accounts",
        "legal.accounts_p": 'Deployments with accounts enabled may store a user name or e-mail address, a password hash, the identifier of a connected Google, Apple or SWITCH edu-ID sign-in, and per-account research data. When you sign in through one of these providers, it learns that you use this service. Account data is never sold or used for marketing. On the account page you can delete single sources or the whole account with all its data; backup copies kept by the operator expire later.',
        'auth.with_email': 'Sign up with any e-mail address',
        'auth.email_label': 'E-mail address',
        'auth.send_link': 'Send me a link',
        'auth.email_or_username': 'E-mail address or user name',
        'auth.continue_with': 'Continue with {provider}',
        'auth.choose_password': 'Choose a password',
        'auth.save_password': 'Save password and sign in',
        'auth.forgot_title': 'Forgot your password?',
        'auth.forgot_lede': 'Enter your address and we will send you a link to choose a new one.',
        'auth.link_sent': 'If this address can receive our mail, a link is on its way. Check your inbox and spam folder.',
        'auth.bad_email': 'That is not a valid e-mail address.',
        'auth.too_many': 'Too many attempts. Please try again later.',
        'auth.link_invalid': 'This link is invalid, has expired or was already used. Please ask for a new one.',
        'auth.provider_failed': 'Signing in with {provider} did not work. Please try again.',
        'auth.signup_closed': 'Sign-up is closed on this deployment.',
        'auth.email_taken': 'There is already an account for this e-mail address. Sign in the way you did before, then connect {provider} on the account page.',
        'mail.signup_subject': 'DHRA: confirm your e-mail address',
        'mail.signup_body': 'Someone, probably you, asked to create a DHRA account for this address. Open this link within 24 hours to choose a password. If it was not you, ignore this mail: nothing has been created.',
        'mail.reset_subject': 'DHRA: choose a new password',
        'mail.reset_body': 'Someone, probably you, asked for a link to your DHRA account. Open it within one hour to choose a new password. If it was not you, ignore this mail: nothing has changed.',
        'account.title': 'My account',
        "account.sign_out_everywhere": "Sign out everywhere",
        "account.sign_out_everywhere_help": "Ends every session of this account, on all devices. Use it if you lost a device or used a shared computer.",
        'account.sign_in_methods': 'Sign-in methods',
        'account.connected': 'connected',
        'account.connect': 'connect',
        'account.sources_title': 'My sources',
        'account.sources_lede': 'Deleting a source removes its file, its text, the notes on it and every claim that cites it. This cannot be undone.',
        'account.col_added': 'Added',
        'account.col_size': 'Size',
        'account.col_claims': 'Claims citing it',
        'account.confirm_delete': 'delete permanently',
        'account.delete': 'Delete',
        'account.confirm_missing': 'Please tick the box to confirm.',
        'account.source_deleted': 'The source was deleted.',
        'account.drafts_title': 'AI-written drafts ({n})',
        'account.drafts_lede': 'Drafts can quote your sources without naming them, so deleting a source may leave such quotations behind. You can delete all drafts here.',
        'account.delete_drafts': 'Delete all drafts',
        'account.drafts_deleted': 'All drafts were deleted.',
        'account.delete_title': 'Delete my account',
        'account.delete_lede': 'Deletes your account and personal workspace. Contributions in shared projects may remain with the project and need a separate owner review. Backup copies kept by the operator expire later.',
        'account.type_name': 'To confirm, type {name}',
        'account.delete_button': 'Delete my account and all data',
        'account.name_mismatch': 'The name you typed does not match.',
        'account.wrong_password': 'Wrong password.',
        'account.sign_in_again': 'For your safety, log out, sign in again and then delete the account within 15 minutes.',
        'account.deleted': 'Your account and personal workspace were deleted. Shared-project contributions require a separate review.',
        'limit.llm_hour': 'You have reached the limit of {n} model requests per hour. Please try again later.',
        'limit.llm_day': "You have reached today's limit of {n} model requests. It resets at midnight UTC.",
        'limit.total': "This installation has reached today's limit for everyone ({n}). Please try again tomorrow.",
        'limit.input_too_long': 'This text is too long for one model request (limit {n} characters).',
        'limit.model_tokens': "Today's estimated model-token budget ({n}) is full. Try again tomorrow.",
        'limit.project_tokens': "This project's estimated model-token budget ({n}) is full for today.",
        'limit.speech': "You have reached today's limit of {n} interpreter requests.",
        'limit.checks': "You have reached today's limit of {n} checks.",
        'limit.storage': 'Your file storage ({n} MB) is full. Delete sources on the account page.',
        'limit.text': 'Your text and history storage ({n} MB) is full. Delete sources or drafts on the account page.',
        'limit.sources': 'You have reached the limit of {n} sources. Delete some on the account page.',
        'limit.disk': 'The server is running out of disk space (less than {n} MB free), so nothing can be added. Please tell the operator.',
        'auth.signup_limit': 'No more new accounts can be created today. Please try again tomorrow.',
        'auth.not_member': 'Access is limited to current members of: {allowed}. Your edu-ID did not show such an affiliation. Link your university account in your edu-ID profile, or contact the operator of this site.',
        'account.usage_title': 'My usage',
        'account.usage_models': 'Model requests today',
        'account.usage_speech': 'Interpreter requests today',
        'account.usage_files': 'Files (MB)',
        'account.usage_text': 'Text and history (MB)',
        'account.usage_sources': 'Sources',
        'account.continue_to': 'Continue to {provider}',
        'account.connected_now': 'The sign-in method was connected.',
        'mail.linked_subject': 'DHRA: a sign-in method was added to your account',
        'mail.linked_body': 'Signing in with {provider} was just connected to your DHRA account. If this was not you, disconnect it on the account page, choose a new password and contact the operator of this site.',
        'account.disconnect': 'disconnect',
        'account.disconnected_now': 'The sign-in method was removed. Other devices were signed out.',
        "legal.llm_h": "AI features",
        "legal.llm_p": "Chat, research assistant and teaching features are optional: if an LLM backend is configured, queries and source excerpts may be sent to it solely to produce the generated answer. Nothing is used to train third-party models unless that provider's own terms say so.",
        "legal.rights_h": "Your rights",
        "legal.rights_p": "Under the GDPR / Swiss FADP (DSG) and the DSA you may request access, correction or deletion of your data, and withdraw consent at any time, by writing to the maintainers at the contact address on this page.",
        "legal.contact_h": "Contact",
        "legal.contact_p": "Questions about this policy: write to the DHRA project via the contact page of this site, or open an issue in the public repository (github.com/Kutlu24/dhra).",
        "legal.terms_title": "Terms of Use",
        "legal.terms_updated": "Last updated",
        "legal.terms_overview_h": "Purpose",
        "legal.terms_overview_p": "DHRA is provided as a research tool for the digital humanities. It is offered as-is, free of charge, for lawful educational and research purposes.",
        "legal.terms_use_h": "Acceptable use",
        "legal.terms_use_p": "You agree to use the tool lawfully: respect copyright when uploading sources, do not attempt to disrupt the service, and do not use it to generate or spread disinformation.",
        "legal.terms_data_h": "Your data",
        "legal.terms_data_p": "You retain ownership of the material you upload existing on your own machine in self-hosted installations, and of the claims and analyses you create. We claim no ownership over your research output.",
        "legal.terms_liability_h": "Limitation of liability",
        "legal.terms_liability_p": "The tool is provided without warranty. Automated output (AI-generated answers, ratings, reading lists) is suggestive only and never a substitute for your own verification against the primary sources.",
        "legal.terms_contact_h": "Contact",
        "legal.terms_contact_p": "Questions about these terms: write to the DHRA project via the contact page of this site.",
        # --- macros/cards.html (evidence_card) ---------------------------------------------
        "evidence.open_source": "Open source &rarr;",
        # --- dashboard.html (new homepage, was search.html's empty state) -----------------
        "dashboard.h1": "Evidence-Grounded Research for the Digital Humanities",
        "dashboard.lede": "Search your sources, trace every claim to its source, and challenge your own conclusions.",
        "dashboard.hero_note": "Evidence before narrative: add a source, find the exact passage, build a traceable claim, audit before you trust it.",
        "dashboard.hero_step1": "Add a source",
        "dashboard.hero_step2": "Find the passage",
        "dashboard.hero_step3": "Build a claim",
        "dashboard.hero_step4": "Audit it",
        "dashboard.search_placeholder": "What are you researching?",
        "dashboard.search_button": "Start research",
        "dashboard.stat_sources": "Sources",
        "dashboard.stat_claims": "Claims",
        "dashboard.stat_contested": "Contested",
        "dashboard.how_it_works_heading": "How it works",
        "dashboard.step1_heading": "Add sources",
        "dashboard.step1_body": "Upload a PDF, scanned image, TEI/XML file, or paste text directly.",
        "dashboard.step2_heading": "Find evidence",
        "dashboard.step2_body": "Literal, locator-bound search finds the exact passage, never a summary.",
        "dashboard.step3_heading": "Build claims",
        "dashboard.step3_body": "Write your claim, link the evidence that supports or contradicts it.",
        "dashboard.step4_heading": "Audit your research",
        "dashboard.step4_body": "Check source concentration, date coverage, and gaps before you trust a conclusion.",
        "dashboard.recent_heading": "Recent",
        "dashboard.recent_none": "Nothing yet &mdash; try a search or add your first source.",
        "dashboard.first_visit_cta": '<a href="/start">New here? Take the 60-second tour &rarr;</a>',
        # --- start.html (onboarding wizard) -------------------------------------------------
        "start.title": "Start a research project",
        "start.step1_heading": "What are you researching?",
        "start.step1_placeholder": "e.g. Ottoman urban history",
        "start.continue": "Continue &rarr;",
        "start.step2_heading": "Add your sources",
        "start.step2_body": "Upload what you have, or explore with whatever is already in this corpus.",
        "start.step2_add": "Add sources &rarr;",
        "start.step2_skip": "Skip for now &rarr;",
        "start.step3_heading": "What would you like to do?",
        "start.step3_evidence": "Find evidence",
        "start.step3_claim": "Test a claim",
        "start.step3_paper": "Review a paper",
        "start.step4_heading": "Ready",
        "start.step4_body": "Your research workspace is ready.",
        "start.step4_cta_evidence": "Start exploring &rarr;",
        "start.step4_cta_claims": "Assess a claim &rarr;",
        # --- sources.html (corpus browse, new) ----------------------------------------------
        "sources.title": "Corpus",
        "sources.lede": "Every active source in this corpus, grouped by where it came from.",
        "sources.col_source": "source",
        "sources.col_items": "items",
        "sources.col_items_list": "items",
        "sources.none": "No sources yet.",
        # --- claim_detail.html additions ---------------------------------------------------
        "claim_detail.view_provenance": "View evidence graph &rarr;",
        # --- macros/graph.html ---------------------------------------------------------------
        "graph.none": "None.",
        # --- trace.html / audit trail --------------------------------------------------------
        "trace.audit_heading": "Research Audit Trail",
        "trace.audit_none": "No activity recorded yet.",
        "trace.export": "Export audit trail",
        "trace.decisions_toggle": "Decision log",
        "trace.raw_toggle": "Raw event log",
        # --- aggregate.html (Corpus Analysis redesign) ---------------------------------------
        "aggregate.no_warnings_heading": "&#10003; No corpus-level warnings detected",
        "aggregate.no_warnings_body": "We checked source concentration, date coverage, language coverage and failed acquisitions.",
        "aggregate.limitations_detected": "{n} limitation(s) detected",
        "aggregate.source_concentration_heading": "Source concentration",
        "aggregate.date_coverage_heading": "Date coverage",
        "aggregate.language_heading": "Language",
        "aggregate.gap_detected": "Gap detected",
        # --- exclusions.html (5-bucket regroup) ----------------------------------------------
        "exclusions.group_duplicate": "Duplicate",
        "exclusions.group_low_quality": "Low quality",
        "exclusions.group_outside_scope": "Outside research scope",
        "exclusions.group_acquisition_problem": "Acquisition problem",
        "exclusions.group_other": "Other",
        "exclusions.remain_auditable": "Excluded sources remain auditable.",
        "exclusions.view_history": "View exclusion history &rarr;",
        # --- assistant.html / teaching.html (Research/Teaching split) -----------------------
        "assistant.title_v2": "Research Assistant",
        "presentation.title": "Presentation",
        "presentation.lede": "Build a slide deck (.pptx) from your corpus in another language. Slides come only from retrieved excerpts; the last slides list them verbatim with locators.",
        "presentation.topic": "Topic",
        "presentation.lang": "Presentation language",
        "presentation.n": "Content slides",
        "presentation.button": "Create .pptx",
        "teaching.title": "Teaching",
        "teaching.lede": "The model only ever proposes &mdash; every result below is a reviewable draft, never applied automatically.",
        # --- demo banner (visual redesign, copy stays operator-controlled) ------------------
        "demo_banner.label": "Demo environment",
        # --- content pages (how-it-works / about / evidence-based-research) -----------------
        "how_it_works.title": "How DHRA works",
        "how_it_works.lede": "Four steps from a source on your desk to an auditable, evidence-bound conclusion.",
        "about.title": "About DHRA",
        "about.body": "<p>DHRA is an evidence-grounded research workspace for the humanities. Its central "
        "rule is simple: <strong>evidence before narrative, always</strong>. Every claim you assess is "
        "given a status &mdash; attested, contested, single witness, unsupported &mdash; by deterministic "
        "code reading the evidence you linked to it, never by a model's judgement.</p>"
        '<p>DHRA is not an authority and does not resolve disagreements between sources for you: when '
        'sources disagree, that disagreement is the finding (status E4, contested), preserved and shown, '
        'never silently picked for you.</p>'
        '<p>People use DHRA through the web interface or the scriptable CLI. An MCP server also supports agent workflows. '
        'These interfaces share a corpus only when they point to the same store &mdash; see <a href="/tutorial">Getting started</a>.</p>',
        "evidence_based_research.title": "Evidence-Based Research, Grounded in Your Own Sources",
        "evidence_based_research.body": "<p>Evidence-based research starts with a simple discipline: never assert "
        "more than your sources actually support, and always keep the path from a conclusion back to its "
        "source intact. DHRA builds that discipline into the tool itself rather than leaving it to "
        "memory or footnote hygiene.</p>"
        "<p>Every search result is locator-bound &mdash; it names the exact source, page, and passage it "
        "came from. Every claim you assess carries an epistemic status (attested, contested, single "
        "witness, unsupported) computed by code from the evidence you linked, not asserted by an AI "
        "model. When two sources disagree, DHRA shows the disagreement rather than picking a side.</p>"
        '<p>This is what separates an evidence-based research assistant from a general-purpose chatbot: '
        'DHRA never answers without evidence, and never hides what it could not find. See '
        '<a href="/how-it-works">how it works</a> or <a href="/tutorial">get started</a>.</p>',
        # --- signup.html / login.html (accounts) ---------------------------------------------
        "signup.title": "Sign up",
        "signup.lede": "Create your own private workspace -- a corpus, claims, and audit trail only you can see.",
        "signup.ephemeral_note": "This deployment's storage resets on restart, your account included. For a real, persistent private copy, self-host DHRA or use a deployment with persistent storage.",
        "signup.username_label": "Username",
        "signup.password_label": "Password",
        "signup.password_confirm_label": "Confirm password",
        "signup.submit": "Create account",
        "signup.have_account": 'Already have an account? <a href="/login">Log in</a>.',
        "login.title": "Log in",
        "login.submit": "Log in",
        "login.no_account": 'No account yet? <a href="/signup">Sign up</a>.',
        # --- base.html sidebar auth status --------------------------------------------------
        "auth.signed_in_as": "Signed in as {username}",
        "auth.log_out": "Log out",
        "auth.sign_up": "Sign up",
        "auth.log_in": "Log in",
        # --- content pages, batch 2 (remaining SEO pages + documentation/blog/welcome) --------
        "dh_research.title": "Digital Humanities Research Software Built Around Evidence",
        "dh_research.body": "<p>Digital humanities researchers already work across TEI editions, IIIF image servers, "
        "archival finding aids and OCR pipelines -- but most tools in that stack optimize for cataloguing or "
        "publishing a source, not for the connective tissue between a source and a conclusion you draw from it. "
        "DHRA is not a digital-edition tool or a repository; it's the research workspace that sits after "
        "acquisition and before publication.</p>"
        "<p>Ingest what you already have -- scans, transcriptions, plain text, TEI/XML -- and DHRA keeps the full "
        "chain from blob to transcription to translation intact, never collapsing it into one clean-looking final "
        "text. Search is literal and locator-bound, not a semantic guess. Claims you build carry a status computed "
        "by deterministic code from the evidence you actually linked, never asserted by a model.</p>"
        '<p>See <a href="/how-it-works">how it works</a> or read the case for '
        '<a href="/evidence-based-research">evidence-based research</a>.</p>',
        "research_assistant_page.title": "An AI Research Assistant That Only Proposes, Never Decides",
        "research_assistant_page.body": "<p>DHRA's research assistant -- chat, research-question suggestions, "
        "disconfirmation search, and paper review -- is grounded the same way as every other surface in the tool: "
        "it drafts, you review, nothing is applied automatically.</p>"
        "<p>Chat never answers without first running a real search of your corpus -- no evidence, no answer, not "
        "even a hedge. Disconfirmation search asks the model to propose refutation-oriented search phrasings for a "
        "claim, then runs each one as a real search against your sources -- the model never gets to decide whether "
        "the claim actually held up. Paper review extracts candidate claims from a paper and finds real corpus "
        "evidence for each one; it never assigns a verdict.</p>"
        "<p>Every output lands as a reviewable draft, timestamped and attributed, sitting next to the real search "
        "results that produced it -- not folded into prose you'd have to take on faith.</p>",
        "claims_evidence_page.title": "How DHRA Decides a Claim's Status",
        "claims_evidence_page.body": "<p>Every claim you assess in DHRA gets one of eight status codes -- E1 "
        "attested, E2 corroborated, E3 inferred, E4 contested, E5 single witness, E6 unsupported, E7 negative, E8 "
        "out of scope -- and every one of them is computed by a small, deterministic function reading the evidence "
        "locators you linked. There is no code path anywhere in DHRA where a language model assigns a status.</p>"
        "<p>The rules are simple and fixed: any contradicting locator makes a claim E4 (contested) regardless of "
        "how much supporting evidence exists -- disagreement between sources is itself the finding, not something "
        "to average away. A claim's status can fall freely as evidence changes, but it can only rise when the "
        "evidence set backing it strictly grows -- re-asking the same question, or rephrasing it, can never "
        "upgrade a claim's status on its own.</p>"
        '<p>See the full status table in <a href="/tutorial">Getting started</a>, or read the broader case for '
        '<a href="/evidence-based-research">evidence-based research</a>.</p>',
        "dh_ai_page.title": "AI for Digital Humanities: Grounded, Not Guessing",
        "dh_ai_page.body": "<p>Most \"AI for research\" tools are optimized for producing a fluent, confident-"
        "sounding answer quickly. DHRA is optimized for producing a defensible one -- even when that means "
        "answering more slowly, or not answering at all. The difference shows up everywhere: a chat that refuses "
        "to answer without evidence, a claim status a model is structurally barred from assigning, a bias report "
        "that runs before any aggregate view rather than after you've already drawn a conclusion.</p>"
        "<p>DHRA has two main user access channels: the hosted web interface and an installable command-line tool. "
        "An MCP server additionally supports agent workflows under the same evidence rules. A local CLI and this "
        'hosted demo do not automatically share data; see <a href="/tutorial">Getting started</a>.</p>',
        "historical_docs_page.title": "Working With Historical Documents and Primary Sources",
        "historical_docs_page.body": "<p>A historical source rarely arrives as clean text. It's a scan, then an "
        "OCR or manual transcription, sometimes a translation or normalisation on top of that -- each step a real "
        "transformation with its own producer, version, and error rate. DHRA models this explicitly as a chain of "
        "representations (transcription &rarr; translation &rarr; normalisation, each with a parent pointing back "
        "toward the original blob) instead of quietly discarding it once a clean-looking final text exists.</p>"
        "<p>Upload a PDF, a scanned image, or a TEI/XML file directly. OCR confidence and other quality signals "
        "stay attached to the passage they describe -- shown as a transcription-quality note, never smoothed over "
        "or hidden. When a scan is genuinely too poor to search reliably, it's excluded (never deleted) with a "
        "stated, reversible reason, and stays out of aggregates and search until restored.</p>"
        '<p>See <a href="/how-it-works">how it works</a> for the full add-source-to-claim path.</p>',
        "documentation_page.title": "Documentation",
        "documentation_page.body": "<p>DHRA is reachable three ways over the same corpus: this web interface, a "
        "scriptable command-line tool, and an MCP server for AI-agent workflows. The in-app "
        '<a href="/tutorial">Getting started</a> walkthrough covers the web UI step by step, including the '
        "terminal-equivalent command for each step. Below is a short reference for working from a terminal or "
        "script directly.</p>",
        "documentation_page.cli_note": "Every command above talks to the same store directory as the web UI -- point --store (or DHRA_STORE_DIR) at it.",
        "documentation_page.source_link": "Source code and full README on GitHub",
        "blog_page.title": "Blog",
        "blog_page.lede": "Notes on building an evidence-grounded research tool -- design decisions and why DHRA works the way it does.",
        "blog_page.post1_title": "Why DHRA Never Lets the Model Decide",
        "blog_page.post1_body": "<p>The single design decision that shapes everything else in DHRA is this: a "
        "claim's epistemic status -- attested, contested, single witness, unsupported -- is never something a "
        "language model gets to assign. It's computed by a small, deterministic function reading the evidence "
        "locators a researcher (or a verified independence check) has already linked to that claim.</p>"
        "<p>This sounds like a small technical detail, but it changes what the tool can honestly claim about "
        "itself. A model that assigns confidence scores is making a judgement call dressed up as a number -- "
        "impossible for anyone else to audit, and trivially wrong in ways that sound authoritative. Deterministic "
        "code reading an explicit evidence set is boring by comparison, and that's the point: you can read the "
        "function, you can see exactly why a claim is E1 instead of E4, and the answer doesn't change depending on "
        "which model happened to answer, or how the question was phrased.</p>"
        "<p>Everywhere else DHRA uses a language model -- chat, research-question suggestions, disconfirmation "
        "search, paper review -- the same discipline applies: the model proposes, and something checkable (a real "
        "search, a real locator, a researcher's own review) decides. It's a narrower job for AI than most research "
        "tools ask of it, and that narrowness is the whole value proposition.</p>",
        "welcome_page.hero_title": "Research From Evidence, Not Assumptions.",
        "welcome_page.hero_lede": "DHRA helps humanities researchers find, test and trace claims across their own source corpus.",
        "welcome_page.cta_try": "Try the demo",
        "welcome_page.cta_signup": "Sign up for your own workspace",
        "welcome_page.flow_heading": "From source to claim",
        "welcome_page.flow_source": "SOURCE",
        "welcome_page.flow_evidence": "EVIDENCE",
        "welcome_page.flow_claim": "CLAIM",
        "welcome_page.flow_contradiction": "CONTRADICTION",
        "welcome_page.flow_audit": "AUDIT",
        "welcome_page.why_heading": "Why DHRA is different",
        "welcome_page.why1_title": "Every result has a locator",
        "welcome_page.why1_body": "Not a paraphrase -- the exact source, page, and passage a result came from.",
        "welcome_page.why2_title": "Claims are traceable to evidence",
        "welcome_page.why2_body": "Every status is computed from linked locators, never asserted by a model.",
        "welcome_page.why3_title": "Contradicting evidence is preserved",
        "welcome_page.why3_body": "When sources disagree, that disagreement is the finding -- shown, not resolved for you.",
        "welcome_page.why4_title": "Sources are excluded, never silently deleted",
        "welcome_page.why4_body": "A reversible, reasoned annotation -- the original item is never gone.",
        "welcome_page.why5_title": "Every research action is auditable",
        "welcome_page.why5_body": "Searches, exclusions, and claim assessments are all in one readable trail.",
        "welcome_page.why6_title": "AI proposes, humans decide",
        "welcome_page.why6_body": "The model drafts; deterministic code and your own review decide what stands.",
    },
    "de": {
        'nav.events': 'Tagungen & CFPs',
        'events.title': 'Konferenzen, Workshops &amp; CFPs',
        'events.meta': 'Öffentliche Feeds nach Konferenzen, Workshops und Calls for Papers zu Ihren Stichwörtern durchsuchen, mit regelmäßigem Bericht.',
        'events.lede': 'Öffentliche RSS/Atom-Feeds und Kalender (WikiCFP, H-Soz-Kult, &hellip;) werden nach Ihren Stichwörtern durchsucht. Kein Hintergrundprozess: <strong>Jetzt prüfen</strong> klicken oder <code>dhra events report --check --out report.md</code> im eigenen Cron planen.',
        'events.error_prefix': 'Prüfung fehlgeschlagen:',
        'events.warn_prefix': 'Einige Feeds sind fehlgeschlagen:',
        'events.keywords_heading': 'Stichwörter',
        'events.col_keyword': 'Stichwort',
        'events.no_keywords': 'Keine Stichwörter &mdash; alle Feed-Einträge werden gelistet. Fügen Sie eines zum Filtern hinzu.',
        'events.keyword_placeholder': 'z. B. Digital Humanities',
        'events.add_keyword': 'Stichwort hinzufügen',
        'events.feeds_heading': 'Feeds',
        'events.feeds_note': 'Feeds verwaltet der Betreiber: <code>dhra events feed-add URL LABEL</code>.',
        'events.report_link': 'Bericht (Markdown)',
        'events.list_heading': 'Veranstaltungen ({n})',
        'events.deadline': 'Frist',
        'events.event_date': 'Termin',
        'events.no_date': 'Datum nicht angegeben',
        'events.none': 'Noch nichts &mdash; „Jetzt prüfen“ klicken.',
        # --- app chrome / nav ---------------------------------------------------
        "app.tagline_eyebrow": "Digital Humanities Research Assistant",
        "app.tagline": "Erst der Beleg, dann die Erzählung. Immer.",
        "app.tagline_subtitle": "Jede Erkenntnis führt zurück zu ihrer Quelle.",
        "nav.search": "Suche",
        "nav.chat": "Chat",
        "nav.add_item": "Objekt hinzufügen",
        "nav.claims": "Behauptungen",
        "nav.aggregate": "Aggregation",
        "nav.exclusions": "Ausschlüsse",
        "nav.trace": "Protokoll",
        "nav.discovery": 'Literatur',
        "discovery.title": 'Literatursuche',
        "discovery.lede": 'Offene bibliografische Kataloge durchsuchen, eine Leseliste führen und exportieren. Die Suchwörter gehen an die angekreuzten Anbieter.',
        "discovery.disabled": 'Für diese Installation ist kein Kataloganbieter eingeschaltet (die Betreiberin oder der Betreiber setzt DHRA_DISCOVERY_PROVIDERS). Die Links unter dem Formular suchen anderswo.',
        "discovery.query": 'Stichwörter, Titel, Autor oder DOI',
        "discovery.year_from": 'Ab Jahr',
        "discovery.year_to": 'Bis Jahr',
        "discovery.type": 'Typ',
        "discovery.any": 'alle',
        "discovery.terms": 'Bedingungen',
        "discovery.search": 'Suchen',
        "discovery.elsewhere": 'Direkt suchen bei:',
        "discovery.results": 'Treffer',
        "discovery.problem_limit": 'gerade zu viele Anfragen; keine Antwort',
        "discovery.problem_quota": 'Tageskontingent aufgebraucht; nicht angefragt',
        "discovery.problem_failed": 'keine Antwort',
        "discovery.partial": 'Die Treffer sind unvollständig: Nicht jeder Anbieter hat geantwortet.',
        "discovery.not_evidence": 'Katalogeinträge, keine Belege: Sie gehen in keine Behauptung ein. Die Abdeckung ist nie vollständig.',
        "discovery.open_access": 'Open Access',
        "discovery.save": 'Auf die Liste',
        "discovery.is_saved": 'Auf Ihrer Liste',
        "discovery.saved": 'Leseliste',
        "discovery.export": 'Export:',
        "discovery.remove": 'Entfernen',
        "discovery.none_saved": 'Noch nichts gespeichert.',
        "discovery.error_limit": 'Zu viele Suchen in der letzten Stunde. Bitte später erneut versuchen.',
        "discovery.error_input": 'Bitte Suchanfrage und Jahre prüfen.',
        "nav.review": 'Literaturreview',
        "nav.citations": 'Zitationen',
        "review.title": 'Literaturreview',
        "review.lede": 'Die Leseliste sichten, Ausschlüsse begründen und eine Evidenzmatrix aufbauen. Alle Urteile hier sind Ihre.',
        "review.matrix": 'Evidenzmatrix (CSV)',
        "review.report": 'Reviewbericht (Markdown)',
        "review.criteria": 'Ein- und Ausschlusskriterien',
        "review.save": 'Speichern',
        "review.screen": 'Sichten',
        "review.reason": 'Grund (für Ausschluss nötig)',
        "review.topic": 'Thema',
        "review.field": 'Art der Notiz',
        "review.basis": 'Gelesen wurde',
        "review.text": 'Notiz',
        "review.locator": 'Stelle im Korpus (für Volltext nötig)',
        "review.add_note": 'Notiz hinzufügen',
        "review.decision_undecided": 'Noch nicht gesichtet',
        "review.decision_include": 'Eingeschlossen',
        "review.decision_exclude": 'Ausgeschlossen',
        "review.field_finding": 'Befund',
        "review.field_method": 'Methode',
        "review.field_limitation": 'Einschränkung',
        "review.field_disagreement": 'Widerspruch',
        "review.field_question": 'Forschungsfrage',
        "review.field_note": 'Anmerkung',
        "review.basis_metadata": 'nur Katalogeintrag',
        "review.basis_abstract": 'Abstract',
        "review.basis_full_text": 'Volltext',
        "citations.title": 'Zitationsexplorer',
        "citations.lede": 'Was eine Publikation zitiert und was sie zitiert, laut OpenAlex. Ein Zitat bedeutet keine Zustimmung, eine Anzahl keine Verlässlichkeit.',
        "citations.disabled": 'Der Zitationsexplorer braucht den Anbieter OpenAlex; er ist nicht eingeschaltet.',
        "citations.direction": 'Anzeigen',
        "citations.references": 'Von diesem Werk zitiert',
        "citations.citations": 'Werke, die es zitieren',
        "citations.show": 'Anzeigen',
        "citations.year": 'Jahr',
        "citations.publication": 'Publikation',
        "citations.truncated": 'nur die neuesten werden gezeigt',
        "citations.error_input": 'Bitte eine DOI eingeben.',
        "citations.error_unknown": 'OpenAlex kennt diese DOI nicht.',
        "citations.error_limit": 'Gerade zu viele Anfragen. Später erneut versuchen.',
        "citations.error_quota": 'Das Tageskontingent ist aufgebraucht.',
        "citations.error_failed": 'OpenAlex hat nicht geantwortet.',
        "discovery.plan": 'Suchanfragen vorschlagen (Sprachmodell)',
        "discovery.plan_help": 'Das Modell schlägt nur Formulierungen vor. Sie wählen, was ausgeführt wird; Treffer kommen immer aus den Katalogen.',
        "discovery.question": 'Forschungsfrage',
        "discovery.propose": 'Vorschlagen',
        "discovery.error_plan": 'Keine brauchbaren Vorschläge vom Sprachmodell.',
        "review.new_citations": 'Neue Zitationen eingeschlossener Publikationen suchen',
        "review.found": 'Neue zitierende Publikationen:',
        "review.landscape": 'Abdeckung dieser Leseliste',
        "review.landscape_help": 'Nur über die hier gesammelten Einträge. Eine Lücke ist eine zu prüfende Frage, kein Befund über die Forschung.',
        "review.dimension": 'Dimension',
        "review.counts": 'Anzahl',
        "review.dim_languages": 'Sprachen (? = ohne Angabe)',
        "review.dim_decades": 'Jahrzehnte',
        "review.dim_types": 'Typen',
        "review.dim_decisions": 'Sichtung',
        "review.dim_searched": 'Kataloge: Anfragen / unbeantwortet',
        "fulltext.add": 'Volltext',
        "fulltext.find": 'Open-Access-Kopie suchen',
        "fulltext.confirm": 'Diese Kopie in das Korpus laden?',
        "fulltext.licence": 'Lizenz',
        "fulltext.no_licence": 'nicht angegeben; vor Weitergabe prüfen',
        "fulltext.download": 'Herunterladen',
        "fulltext.cancel": 'Abbrechen',
        "fulltext.file": 'Eigene Kopie (PDF, Text, TEI)',
        "fulltext.basis": 'Nutzungsgrundlage',
        "fulltext.upload": 'Ins Korpus aufnehmen',
        "fulltext.in_corpus": 'Im Korpus:',
        "fulltext.error_unknown": 'Diese Publikation steht nicht auf der Leseliste.',
        "fulltext.error_no_doi": 'Ohne DOI lässt sich keine offene Kopie suchen.',
        "fulltext.error_none": 'OpenAlex kennt kein Open-Access-PDF.',
        "fulltext.error_quota": 'Gerade zu viele Anfragen. Später erneut versuchen.',
        "fulltext.error_failed": 'Der Dienst hat nicht geantwortet.',
        "fulltext.error_refused": 'Diese Adresse kann nicht abgerufen werden.',
        "fulltext.error_robots": 'Die Website erlaubt keinen automatischen Abruf. Bitte im Browser laden und hier hochladen.',
        "fulltext.error_restricted": 'Zugang beschränkt. Mit Berechtigung bitte die eigene Kopie hochladen.',
        "fulltext.error_not_pdf": 'Die Adresse lieferte kein PDF (oft eine Zwischen- oder Anmeldeseite).',
        "fulltext.error_too_large": 'Die Datei ist für diesen Server zu groß.',
        "fulltext.error_input": 'Ungültige Anfrage.',
        "nav.debates": 'Debatten',
        "debates.title": 'Forschungsdebatten',
        "debates.lede": 'Festhalten, welche Publikation welche Position vertritt. DHRA zeigt Lücken der Sammlung; es entscheidet nicht, wer recht hat.',
        "debates.question": 'Strittige Frage',
        "debates.open": 'Debatte anlegen',
        "debates.add": 'Publikation einer Position zuordnen',
        "debates.position": 'Position',
        "debates.publication": 'Publikation',
        "debates.observed": 'Zu prüfen (nur über die hier gesammelten Publikationen):',
        "debates.search_other": 'Weitere Positionen suchen',
        "debates.obs_one_side": 'Weniger als zwei Positionen; die Gegenposition fehlt noch',
        "debates.obs_same_author": 'Alle Publikationen dieser Position teilen sich eine Autorschaft, also keine getrennten Stimmen',
        "debates.obs_unread": 'Noch keine Volltextstelle belegt diese Zuordnung',
        "debates.obs_both_sides": 'Unter mehreren Positionen geführt',
        "debates.obs_languages": 'Keine Publikation in diesen Sprachen erfasst',
        "debates.obs_one_period": 'Alle Publikationen stammen aus kurzer Zeit',
        "nav.audio": 'Tonaufnahmen',
        "audio.title": 'Tonaufnahmen',
        "audio.lede": 'Interviews und andere Aufnahmen als Quellen hinzufügen. Sie werden auf diesem Server verschriftet und an keinen externen Dienst geschickt.',
        "audio.file": 'Aufnahme',
        "audio.language": 'Sprache',
        "audio.detect": 'erkennen',
        "audio.reference": 'Titel oder Signatur',
        "audio.consent": 'Ich erkläre, dass die aufgenommenen Personen dieser Nutzung zugestimmt haben.',
        "audio.detail": 'Angaben zur Einwilligung (freiwillig: wer, wann, wofür)',
        "audio.add": 'Hinzufügen und verschriften',
        "audio.declared_by": 'Einwilligung erklärt von',
        "audio.transcript": 'Maschinelle Verschriftung (mit der Aufnahme prüfen)',
        "audio.open": 'Als Quelle öffnen',
        "audio.waiting": 'Wird verschriftet. Seite später neu laden.',
        "audio.failed": 'Verschriftung fehlgeschlagen.',
        "audio.no_text": 'Noch keine Verschriftung.',
        "audio.again": 'Verschriften',
        "audio.withdraw": 'Einwilligung widerrufen: löschen',
        "audio.withdraw_confirm": 'Aufnahme, Verschriftung und darauf Gestütztes endgültig löschen.',
        "tutorial.literature_title": 'Literatur, Debatten und Tonaufnahmen',
        "tutorial.literature_body": '<a href="/discovery">Literatur</a> durchsucht offene Kataloge (sofern eingeschaltet) und führt eine Leseliste. Im <a href="/review">Review</a> schließen Sie mit Begründung ein oder aus und nehmen Ihre Kopie oder ein Open-Access-PDF ins Korpus. <a href="/citations">Zitationen</a> zeigt, was ein Werk zitiert und wer es zitiert. Unter <a href="/debates">Debatten</a> halten Sie Positionen fest; DHRA nennt nur Lücken der Sammlung. <a href="/audio">Tonaufnahmen</a> werden mit Einwilligungserklärung angenommen, auf diesem Server verschriftet und lassen sich bei Widerruf löschen.',
        "tutorial.access_title": 'Modelle und eigene Schlüssel',
        "tutorial.access_body": 'Die Modelle der Institution stehen nur Angehörigen der Universität Bern und zugelassenen akademischen Konten offen. Unter <a href="/connections">Verbindungen</a> können Sie einen eigenen API-Schlüssel hinterlegen (sofern eingerichtet) und als Modell wählen; er wird nie von selbst gewählt. Auf der Kontoseite können Sie sich überall abmelden.',
        "nav.updates": "Neuigkeiten",
        "nav.assistant": "Forschung &amp; Lehre",
        "nav.tutorial": "Erste Schritte",
        "footer.corpus": "Korpus",
        # --- search.html ---------------------------------------------------------
        "search.title": "Belegsuche",
        "search.lede": 'Wörtlich, an Fundstellen gebunden. Neu hier? <a href="/tutorial">Erste Schritte &rarr;</a>',
        "search.placeholder": "wörtliche Suchanfrage",
        "search.button": "Suchen",
        "search.variants_note": "Auch orthographische Varianten durchsucht: {variants}",
        "search.evidence_heading": "Belege ({n})",
        "search.rationale_prefix": "Begründung:",
        "search.use_as_evidence": "als Beleg für eine Behauptung verwenden &rarr;",
        "search.narrative_badge": "Generiert -- nicht verifiziert, nicht reproduzierbar (siehe Dokumentation)",
        "search.decision_trace": "Entscheidungsprotokoll &rarr;",
        # --- chat.html -------------------------------------------------------------
        "chat.title": "Chat",
        "chat.lede": "Jede Antwort stützt sich auf eine echte Suche im Korpus, oben mit eigener "
        "Fundstelle angezeigt. Kein Beleg, keine Antwort &mdash; das Modell rät nie. "
        '<a href="/tutorial">Erste Schritte &rarr;</a>',
        "chat.not_configured": "Kein LLM-Backend konfiguriert &mdash; es werden nur Belege gezeigt, keine "
        "generierte Antwort. Setzen Sie <code>DHRA_GLM_BASE_URL</code> / "
        "<code>DHRA_GLM_API_KEY</code>, um Antworten zu aktivieren.",
        "chat.you": "Sie:",
        "chat.evidence_label": "Belege:",
        "chat.source_link": "[Quelle]",
        "chat.llm_error_prefix": "Das LLM-Backend war gerade nicht erreichbar, es werden nur Belege gezeigt.",
        "chat.check_note": "Zitatprüfung durch DHRA, nicht durch das Modell: Sie zeigt, ob ein Zitat auf einen der obigen Auszüge verweist, nicht ob der Auszug den Satz stützt.",
        "chat.check_unknown": "Zitate, die zu keinem dem Modell gezeigten Auszug passen:",
        "chat.check_uncited": "Sätze ohne Zitat:",
        "chat.cites_nothing": "Diese Antwort nennt keinen Auszug; nichts davon lässt sich auf eine Quelle zurückführen.",
        "chat.short_claims": "Diese sehr kurzen Aussagen sind zu kurz, um sie gegen eine Quelle zu prüfen; betrachten Sie sie als ungeprüft:",
        "chat.role_limited": "Diese Sätze stützen sich nur auf Quellen, die eine Forscherin oder ein Forscher als Satire, Wiederholung eines anderen Berichts, sekundäre Zusammenfassung oder Abschrift erfasst hat. Betrachten Sie sie nicht als Beleg aus erster Hand:",
        "chat.search_error": "Die Suche ist fehlgeschlagen, es wurde also nichts nachgeschlagen. Das ist nicht dasselbe wie nichts zu finden.",
        "chat.problem_banner": "Warnung: Diese Antwort nennt eine Stelle, die dem Modell nicht gezeigt wurde, oder setzt Wörter in Anführungszeichen, die in keinem Auszug stehen. Nicht ohne Prüfung der Auszüge oben verwenden.",
        "chat.show_anyway": "Antwort trotzdem anzeigen",
        "chat.unsourced_badge": "ohne Quelle",
        "chat.unsourced_title": "Dieser Satz nennt keinen Auszug",
        "chat.check_quotes": "Wörtlich Zitiertes, das in keinem dem Modell gezeigten Auszug so vorkommt:",
        "chat.generated_badge": "Generiert -- ausschließlich auf Basis der obigen Belege",
        "chat.placeholder": "Fragen Sie etwas zu Ihrem Korpus...",
        "chat.send": "Senden",
        # --- ingest.html -----------------------------------------------------------
        "ingest.title": "Objekt hinzufügen",
        "ingest.description": "Nur manueller Upload (die Lizenz-/Ratenbegrenzung aus Abschnitt 9.2 gilt für "
        "den Bezug aus echten Archiven, nicht für bereits vorhandenes Material). Text "
        "einfügen oder Datei hochladen &mdash; <code>.pdf</code> nutzt "
        "<code>pdftotext</code>, <code>.png/.jpg/.tif</code> nutzt Tesseract-OCR, "
        "<code>.xml/.tei</code> wird als TEI geparst, alles andere als reiner Text gespeichert.",
        "ingest.source_id_label": "Quellen-ID",
        "ingest.access_basis_label": "Zugangsgrundlage",
        "ingest.licence_label": "Lizenz-ID (optional)",
        "ingest.reference_label": "Originalverweis / URL (optional)",
        "ingest.paste_label": "Text einfügen",
        "ingest.paste_placeholder": "leer lassen, wenn eine Datei hochgeladen wird",
        "ingest.file_label": "...oder eine Datei hochladen",
        "ingest.submit": "Objekt hinzufügen",
        "models.htr_label": "Transkriptionsmodell (Bilder)",
        "models.default_engine": "Standard-Engine (Tesseract)",
        "models.llm_label": "Sprachmodell",
        "models.llm_gone": "Das gewählte Modell steht Ihnen nicht zur Verfügung. Wählen Sie ein anderes; nichts wurde gesendet.",
        "models.default_llm": "Standardmodell",
        "models.gateway_note": "Die Modelle stammen aus dem gemeinsamen Labor-Register. Registermodelle laufen über das Modell-Gateway, das noch nicht eingerichtet ist.",
        # --- locator.html ------------------------------------------------------------
        "locator.title": "Aufgelöste Textstelle",
        "locator.provenance": "Provenienz",
        "locator.source": "Quelle",
        "locator.method": "Methode",
        "locator.retrieved": "abgerufen",
        "locator.access_basis": "Zugangsgrundlage",
        "locator.licence": "Lizenz",
        "locator.unknown": "(unbekannt)",
        "locator.redistributable": "weiterverbreitbar",
        "locator.redistributable_unknown": "(unbekannt -- unbekannt ist keine Erlaubnis)",
        "locator.original_reference": "Originalverweis",
        "locator.representation": "Repräsentation",
        "locator.kind": "Art",
        "locator.producer": "Erzeugt von",
        "locator.ocr_quality": "OCR-Qualitätssignal",
        "locator.ocr_quality_note": "(Transkriptionsqualität, kein Beweiswerturteil)",
        "locator.annotations": "Anmerkungen",
        "locator.resolved": "gelöst",
        "locator.no_annotations": "Noch keine Anmerkungen.",
        "locator.your_name": "Ihr Name",
        "locator.note": "Notiz",
        "locator.add_annotation": "Anmerkung hinzufügen",
        # --- exclusions.html --------------------------------------------------------
        "exclusions.title": "Ausschlüsse",
        "exclusions.description": "Umkehrbare Markierungen, niemals Löschung (I4). Wiederherstellen mit einem Klick.",
        "exclusions.col_item": "Objekt",
        "exclusions.col_actor": "Person",
        "exclusions.col_ts": "Zeitpunkt",
        "exclusions.restore": "Wiederherstellen",
        "exclusions.none": "Keine aktiven Ausschlüsse.",
        # --- updates.html -------------------------------------------------------------
        "updates.title": "Literaturneuigkeiten",
        "updates.lede": "Gespeicherte Suchanfragen werden auf Wunsch gegen den offenen Werke-Index von "
        'OpenAlex erneut ausgeführt &mdash; kein Hintergrundprozess, es "beobachtet" also '
        "nichts zwischen den Prüfungen. Klicken Sie jederzeit auf "
        "<strong>Jetzt prüfen</strong>, oder lassen Sie <code>dhra watch check</code> "
        'aus Ihrem eigenen Cron laufen, für echte Periodizität. <a href="/tutorial">Erste Schritte &rarr;</a>',
        "updates.error_prefix": "OpenAlex war gerade nicht erreichbar:",
        "updates.queries_heading": "Beobachtungsabfragen",
        "updates.col_query": "Suchanfrage",
        "updates.col_added_by": "hinzugefügt von",
        "updates.remove": "Entfernen",
        "updates.none_yet": "Noch keine Beobachtungsabfragen &mdash; unten eine hinzufügen.",
        "updates.query_placeholder": "z. B. Osmanische Handschriften",
        "updates.add_query": "Abfrage hinzufügen",
        "updates.check_now": "Jetzt prüfen",
        "updates.new_heading": "Neu ({n})",
        "updates.no_authors": "(keine angegebenen Autoren)",
        "updates.open_link": "öffnen &rarr;",
        "updates.found_prefix": "gefunden am",
        "updates.dismiss": "Verwerfen",
        "updates.no_new": "Keine neuen Treffer seit der letzten Prüfung.",
        "updates.dismissed_heading": "Verworfen ({n})",
        "updates.restore": "Wiederherstellen",
        # --- aggregate.html ------------------------------------------------------------
        "aggregate.bias_title": "Verzerrungsbericht",
        "aggregate.bias_description": "Wird unaufgefordert vor jedem Aggregationsergebnis gezeigt (Abschnitt 12) &mdash; "
        "{n} Objekte im aktiven Korpus.",
        "aggregate.no_warnings": "Dieser Bericht enthält keine Warnungen.",
        "aggregate.title": "Aggregation: Objekte nach Quelle",
        "aggregate.col_source": "Quelle",
        "aggregate.col_items": "Objekte",
        "aggregate.col_drilldown": "im Detail",
        # --- claims.html -----------------------------------------------------------------
        "claims.title": "Behauptungen",
        "claims.new_link": "+ neue Behauptung bewerten",
        "claims.col_status": "Status",
        "claims.col_claim": "Behauptung",
        "claims.none": "Noch keine Behauptungen bewertet.",
        # --- claim_new.html --------------------------------------------------------------
        "claim_new.title": "Behauptung bewerten",
        "claim_new.description": "Der Status wird von deterministischem Code aus den hier aufgelisteten Belegen "
        "vergeben &mdash; niemals vom Modell, niemals als Zahl (Abschnitt 10). Eine "
        "Fundstelle pro Zeile: <code>item_id,rep_id,start,end</code>.",
        "claim_new.claim_id_label": "Behauptungs-ID",
        "claim_new.claim_text_label": "Text der Behauptung",
        "claim_new.actor_label": "Person",
        "claim_new.supporting_label": "Stützende Fundstellen",
        "claim_new.contradicting_label": "Widersprechende Fundstellen",
        "claim_new.negating_label": "Verneinende Fundstellen (Quelle bejaht ausdrücklich das Nicht-Eintreten)",
        "claim_new.independence_label": "Zuerst die Unabhängigkeitsprüfung über die stützenden Fundstellen laufen lassen (widersprechende Fundstellen bleiben erhalten; E2 braucht zusätzlich Ihre festgehaltene Begründung der Unabhängigkeit)",
        "claim_new.removal_label": "Begründung, falls Sie früher zu dieser Behauptung erfasste widersprechende oder verneinende Fundstellen weglassen",
        "claim_new.submit": "Bewerten",
        # --- claim_detail.html -----------------------------------------------------------
        "claim_detail.hover_note": "(zum Ansehen der Bedeutung darüberfahren &mdash; nie als Zahl angezeigt)",
        "claim_detail.supporting": "Stützend",
        "claim_detail.contradicting": "Widersprechend",
        "claim_detail.negating": "Verneinend",
        "claim_detail.strip_status": "Status",
        "claim_detail.strip_independence": "Unabhängigkeit",
        "claim_detail.independence_recorded": "Begründung erfasst",
        "claim_detail.independence_none": "Nicht gezeigt",
        "claim_detail.supports": "Stützt",
        "claim_detail.contradicts": "Widerspricht",
        "claim_detail.negates": "Verneint",
        "claim_detail.about_status": "Zu diesem Status",
        "claim_detail.history": "Verlauf",
        "claim_detail.clusters": "Quellen gemeinsamer Abstammung",
        "claim_detail.clusters_help": "Jede Gruppe zählt als ein Zeuge. Wählen Sie die Quelle, die sie vertritt; die übrigen werden ausgeschlossen und können wiederhergestellt werden.",
        "claim_detail.cluster_choose": "Ausgewählte Quelle als Vertreterin verwenden",
        "claim_detail.cluster_confirmed": "Die übrigen Mitglieder dieser Gruppe wurden ausgeschlossen.",
        "claim_detail.independence": "Begründung der Unabhängigkeit",
        "claim_detail.independence_help": "Wenig gemeinsamer Wortlaut beweist keine Unabhängigkeit: Eine Übersetzung oder Paraphrase sieht genauso aus. Quellen zählen nur mit Ihrer festgehaltenen Begründung als getrennte Zeugen (E2). Eine erkannte gemeinsame Abstammung wird nicht überstimmt.",
        "claim_detail.grounds": "Warum diese Quellen nicht voneinander abhängen",
        "claim_detail.judgements": "Unabhängigkeitsurteile hinter diesem Status",
        "claim_detail.withdraw": "Urteil zurückziehen",
        "claim_detail.withdraw_reason": "Warum wird es zurückgezogen?",
        "claim_detail.old_rule": "Hinter dieser Bestätigung (E2) steht kein festgehaltenes Unabhängigkeitsurteil, etwa weil sie nach einer früheren Regel bewertet wurde. Als unbestätigt behandeln und neu bewerten; auch prüfen, ob keine widersprechende Stelle fehlt.",
        "claims.reassess_flag": "neu bewerten",
        "candidates.title": "Kandidaten nach Bedeutung",
        "candidates.lede": "Paare, die Übersetzungen oder Paraphrasen voneinander sein könnten. Ein Kandidat ist eine Frage, nie ein Urteil.",
        "candidates.none": "Kein Paar ist nah genug, um vorgeschlagen zu werden. Das zeigt keine Unabhängigkeit.",
        "candidates.button": "Übersetzungen und Paraphrasen suchen",
        "candidates.unavailable": "Ihnen steht kein Einbettungsmodell zur Verfügung.",
        "nav.integrity": "Prüfen &amp; Einstufen",
        "integrity.title": "Prüfung, Einstufung und Lehre",
        "integrity.lede": "Was erneut geprüft werden muss, wie sensibel jede Quelle ist, und Lehrmaterial, das den Status jeder Aussage bewahrt.",
        "integrity.review": "Neu zu prüfen",
        "integrity.none": "Nichts ist markiert.",
        "integrity.checked": "Was haben Sie geprüft?",
        "integrity.resolve": "Als geprüft vermerken",
        "integrity.labels": "Einstufung der Quellen",
        "integrity.labels_help": "Eine eingestufte Quelle geht nur an Modelle, die für diese Stufe zugelassen sind. Eingeschränkte und gemeinschaftlich geschützte Quellen bleiben ohne begründete Freigabe ausserhalb von Exporten und Übersichten. Nicht eingestufte Quellen sind nicht eingeschränkt.",
        "integrity.source": "Kennung der Quelle oder Transkription",
        "integrity.label": "Stufe",
        "integrity.justification": "Begründung",
        "integrity.save": "Festhalten",
        "integrity.unlock": "Freigeben",
        "integrity.lock": "Wieder sperren",
        "integrity.infer": "Schluss aus genannten Prämissen (E3)",
        "integrity.infer_help": "Er ist nie stärker als seine schwächste Prämisse; Ketten mit mehr als drei Schritten werden abgelehnt.",
        "integrity.claim_id": "Kennung der neuen Aussage",
        "integrity.claim_text": "Wortlaut",
        "integrity.premises": "Kennungen der Prämissen, eine pro Zeile",
        "integrity.premises_head": "Prämissen",
        "integrity.teach": "Lehrmaterial aus bewerteten Aussagen",
        "integrity.teach_help": "Eine Aussage pro Zeile: Kennung | eigener Wortlaut (optional) | was eine Vereinfachung weglässt (optional). Formulierungen, die Gewissheit behaupten, werden bei umstrittenen, einzeln bezeugten, unbelegten und ausserhalb des Korpus liegenden Aussagen abgelehnt.",
        "integrity.deck_title": "Titel",
        "integrity.statements": "Aussagen",
        "integrity.format": "Format",
        "integrity.build": "Erstellen",
        "integrity.metrics": "Erfasste, aber nicht optimierte Masse",
        "integrity.metrics_help": "Schneller oder länger ist hier nicht besser.",
        "integrity.metrics_warning": "Antworten kommen schneller, während weniger Komplikationen sichtbar werden. Das ist als Rückschritt zu prüfen.",
        "integrity.m_began": "Sitzung",
        "integrity.m_length": "Dauer (s)",
        "integrity.m_first": "Erste Antwort (s)",
        "integrity.m_docs": "Dokumente",
        "integrity.m_complications": "Komplikationen",
        "claim_new.about_literature": "Diese Aussage betrifft die Forschungsliteratur, nicht die Vergangenheit (erlaubt Katalogeinträge und Abstracts als Stellen).",
        "student.place": "Studierendentexte werden verarbeitet von",
        "student.retention": "Die Rückmeldung wird nach so vielen Tagen gelöscht:",
        "student.not_here": "Rückmeldungen zum Raster gibt es nur im eigenen Arbeitsbereich mit einem Modell der Institution oder auf diesem Rechner. Nichts wird anderswohin gesendet.",
        "student.notice": "Vorlage zur Information der Studierenden",
        "tutorial.integrity_body": "markiert Aussagen und Folien, die eine Korpusänderung betrifft, stuft sensible Quellen ein, hält Schlüsse mit Prämissen fest und erstellt Folien mit dem Status jeder Aussage. Terminal: dhra review, dhra label, dhra claims infer, dhra teach.",
        "claim_detail.independence_submit": "Festhalten und neu bewerten",
        "claim_detail.col_status": "Status",
        "claim_detail.col_note": "Notiz",
        "claim_detail.reassess": "+ mit neuen Belegen neu bewerten",
        # --- trace.html ------------------------------------------------------------------
        "trace.title": "Entscheidungsprotokoll",
        "trace.filter_placeholder": "Aufgaben-ID (leer = alles)",
        "trace.filter_button": "Filtern",
        "trace.level1": "Ebene 1 &mdash; Zusammenfassung",
        "trace.event_count": "{n} Ereignis(se)",
        "trace.for_task": "für Aufgabe",
        "trace.col_type": "Typ",
        "trace.col_count": "Anzahl",
        "trace.level2": "Ebene 2 &mdash; Entscheidungen",
        "trace.level2_desc": "Jede diskretionäre Entscheidung: Ausschlüsse, Wiederherstellungen, Behauptungsbewertungen, Genehmigungen.",
        "trace.col_seq": "Nr.",
        "trace.col_ts": "Zeitpunkt",
        "trace.none_pick_task": "Keine &mdash; eine Aufgabe wählen, um Ebene 2/3 zu sehen.",
        "trace.none": "Keine.",
        "trace.level3": "Ebene 3 &mdash; Rohdaten",
        # --- assistant.html ----------------------------------------------------------------
        "assistant.title": "Forschungs- &amp; Lehrassistent",
        "assistant.lede": "Das Modell schlägt immer nur vor &mdash; jedes Ergebnis unten ist ein "
        "überprüfbarer Entwurf, nie automatisch übernommen. "
        '<a href="/tutorial">Was ist belegt, was nicht &rarr;</a>',
        "assistant.not_configured": "Kein LLM-Backend konfiguriert. Setzen Sie <code>DHRA_GLM_BASE_URL</code> und "
        '<code>DHRA_GLM_API_KEY</code> (siehe <a href="/tutorial">Erste Schritte</a>), '
        "bevor Sie diese Seite nutzen.",
        "assistant.research_heading": "Forschung",
        "assistant.suggest_title": "Forschungsfragen vorschlagen",
        "assistant.suggest_desc": "Durchsucht Ihr Korpus nach dem Thema, zeigt dem Modell nur echte passende Ausschnitte.",
        "assistant.topic_label": "Thema / Suchanfrage",
        "assistant.your_name_label": "Ihr Name",
        "assistant.suggest_button": "Vorschlagen",
        "assistant.disconfirm_title": "Widerlegungssuche",
        "assistant.disconfirm_desc": "Das Modell schlägt widerlegungsorientierte Suchphrasen für eine Behauptung vor; die echte Korpussuche führt jede davon wirklich aus.",
        "assistant.claim_text_label": "Zu widerlegende Behauptung",
        "assistant.disconfirm_button": "Nach Widerlegung suchen",
        "assistant.review_title": "Einen Aufsatz gegen Ihr Korpus prüfen",
        "assistant.review_desc": "Extrahiert mögliche Behauptungen (Vorschlag), findet für jede echte Korpusbelege. Vergibt nie einen Status.",
        "assistant.paper_text_label": "Text des Aufsatzes",
        "assistant.review_button": "Prüfen",
        "assistant.teaching_heading": "Lehre",
        "assistant.exam_title": "Klausurfragen entwerfen",
        "assistant.course_material_label": "Kursmaterial",
        "assistant.n_questions_label": "Wie viele Fragen",
        "assistant.draft_button": "Entwerfen",
        "assistant.rubric_title": "Erste Durchsicht nach Bewertungsraster",
        "assistant.rubric_desc": "Nie eine Note &mdash; markiert Punkte gegen Ihr Raster zur eigenen Überprüfung.",
        "assistant.rubric_label": "Bewertungsraster",
        "assistant.student_submission_label": "Einreichung der Studierenden",
        "assistant.read_button": "Durchsehen",
        "assistant.reading_list_title": "Leseliste / Syllabus",
        "assistant.reading_list_desc": "Zwei Teile: echte Ausschnitte aus Ihrem eigenen Korpus und getrennt "
        "gekennzeichnete, <strong>unverifizierte</strong> Vorschläge (Buchkapitel, "
        "Artikel) aus dem Wissen des Modells &mdash; jeden einzeln prüfen, bevor er in einen Syllabus kommt.",
        "assistant.reading_list_websearch_on": "Websuche ist konfiguriert: Sekundärliteratur basiert auf echten, abgerufenen Ergebnissen statt auf dem Wissen des Modells.",
        "assistant.reading_list_websearch_off": "Kein Websuche-Backend konfiguriert (<code>DHRA_SEARXNG_URL</code>) &mdash; Sekundärliteratur stammt weiterhin aus dem Wissen des Modells, unverifiziert.",
        "assistant.course_topic_label": "Kursthema",
        "assistant.reading_list_button": "Leseliste entwerfen",
        # --- tutorial.html ------------------------------------------------------------------
        "tutorial.title": "Erste Schritte",
        "tutorial.lede": "DHRA hält jede Behauptung bis zu einer Quelle nachverfolgbar und zeigt, wenn "
        "das nicht möglich ist. Alles Folgende funktioniert gleich, ob Sie sich durch "
        "diese Seite klicken oder <code>dhra</code>-Befehle im Terminal eingeben &mdash; "
        "je nachdem, was gerade passt.",
        "tutorial.step1_heading": "1. Etwas zum Korpus hinzufügen",
        "tutorial.step1_body": '<a href="/ingest">Objekt hinzufügen &rarr;</a> &mdash; Text einfügen oder eine '
        "<code>.pdf</code>/<code>.png</code>/<code>.jpg</code>/<code>.tif</code>/<code>.xml</code>-"
        "Datei hochladen. PDFs werden mit <code>pdftotext</code> gelesen, Bilder mit echter "
        "Tesseract-OCR &mdash; nicht simuliert. Sie landen auf der Seite des neuen Objekts, sobald es da ist.",
        "tutorial.terminal_equivalent": "Entsprechung im Terminal:",
        "tutorial.step2_heading": "2. Durchsuchen",
        "tutorial.step2_body": '<a href="/evidence">Suche &rarr;</a> ist eine wörtliche, Groß-/Kleinschreibung ignorierende '
        "Volltextsuche. Ein Treffer zeigt genau, woher er stammt (eine Fundstelle, die Sie "
        "anklicken können, um die vollständige Quelle und ihre Provenienz zu sehen) und "
        "warum er passte. Ein Fehlschlag sagt Ihnen, wie viel vom Korpus tatsächlich durchsucht "
        "wurde und wie lesbar es war &mdash; nie einfach nur „nicht gefunden“.",
        "tutorial.step3_heading": "3. Eine Behauptung bewerten",
        "tutorial.step3_body": "Beleg für etwas gefunden? Klicken Sie neben einem Suchergebnis auf "
        "<em>als Beleg für eine Behauptung verwenden</em>, oder gehen Sie direkt zu "
        '<a href="/claims">Behauptungen &rarr;</a>. Mehrere Quellen zählen erst als unabhängige Zeugen, '
        "wenn Sie auf der Seite der Behauptung festhalten, warum: Eine Übersetzung ist kein zweiter Zeuge. "
        "Ein solches Urteil können Sie dort jederzeit zurückziehen. "
        'Sie formulieren die Behauptung in '
        "eigenen Worten und listen die Fundstellen auf, die sie stützen (oder ihr "
        "widersprechen, oder sie verneinen) &mdash; DHRAs eigener Code entscheidet aus "
        "dieser Liste über den Status, nie ein Modell, nie eine Zahl:",
        "tutorial.status_attested": "belegt",
        "tutorial.status_single_witness": "einzelne Quelle",
        "tutorial.status_contested": "umstritten",
        "tutorial.status_unsupported": "unbelegt",
        "tutorial.step3_hover_note": "Überfahren Sie einen Status-Code an beliebiger Stelle in der App mit der Maus, um seine "
        "Bedeutung zu sehen &mdash; dieser Tooltipp ist der einzige Ort, an dem die Bedeutung eines Status steht.",
        "tutorial.step4_heading": "4. Das Korpus auf Verzerrung prüfen",
        "tutorial.step4_body": '<a href="/aggregate">Aggregation &rarr;</a> zeigt immer zuerst einen '
        "Verzerrungsbericht &mdash; Quellenkonzentration, ungleiche Datumsabdeckung, "
        "erwartete, aber nie vorkommende Sprachen, fehlgeschlagene Erwerbungen &mdash; "
        "vor jeder Aufschlüsselung des Korpus selbst. Das ist nichts, an das Sie sich erinnern müssen.",
        "tutorial.step5_heading": "5. Ausschließen, nicht löschen",
        "tutorial.step5_body": "Schlechte OCR, falscher Zeitraum, themenfremd &mdash; ein Ausschluss nimmt ein "
        "Objekt aus Suche und Aggregation heraus, aber das Objekt selbst wird nie "
        'gelöscht. <a href="/exclusions">Ausschlüsse &rarr;</a> listet jeden einzelnen, '
        "gruppiert nach Grund, mit einem Klick wiederherstellbar.",
        "tutorial.step6_heading": "6. Neue Publikationen verfolgen",
        "tutorial.step6_body": 'Eine Stichwort-Suchanfrage speichern, und <a href="/updates">Neuigkeiten &rarr;</a> '
        "prüft sie auf Wunsch gegen den offenen Werke-Index von OpenAlex &mdash; kein "
        "Hintergrundprozess, es beobachtet also nichts zwischen den Prüfungen. Neue Treffer "
        "zeigen Titel, Autoren, Datum und einen Link; nicht benötigte verwerfen, bei "
        "Bedarf wiederherstellen.",
        "tutorial.step7_heading": "7. Genau sehen, was passiert ist",
        "tutorial.step7_body": '<a href="/trace">Protokoll &rarr;</a> ist die Audit-Spur: jede Suche, jeder '
        "Ausschluss, jede Behauptungsbewertung, als Ereignis mit Zeitstempel. Nichts in "
        "dieser App ändert den Korpuszustand außerhalb dieses Protokolls.",
        "tutorial.terminal_heading": "Arbeiten vom Terminal oder aus einem Skript",
        "tutorial.terminal_body": "Jeder obige Befehl ist echt, skriptfähig und spricht mit demselben "
        "Store-Verzeichnis wie diese Seite &mdash; richten Sie <code>--store</code> "
        "(oder die Umgebungsvariable <code>DHRA_STORE_DIR</code>) darauf aus:",
        "tutorial.terminal_mcp_note": "Ein MCP-verbundener Agent (z. B. Claude Code/Desktop) kann DHRA auch "
        "direkt steuern &mdash; siehe <code>dhra.mcp_server</code> im Repository.",
        "tutorial.download_heading": "Eigene Kopie holen",
        "tutorial.download_body": "Diese Seite ist eine gemeinsam genutzte Demo &mdash; ihre Daten werden bei "
        "jedem Neustart zurückgesetzt und sind nicht privat. Für ein dauerhaftes, privates "
        "Korpus DHRA auf dem eigenen Rechner ausführen: "
        '<a href="https://github.com/Kutlu24/dhra/releases">eine startfertige Kopie herunterladen</a> '
        "(kein Terminal nötig), oder "
        '<a href="https://github.com/Kutlu24/dhra">den Quellcode klonen</a> und der '
        "Installationsanleitung in der README folgen.",
        # --- status meanings (E1-E8 tooltips) ------------------------------------------------
        "status.attested": "E1 -- ausdrücklich in einer Quelle des Korpus festgehalten.",
        "status.corroborated": "E2 -- in &gt;=2 Quellen belegt, die eine Unabhängigkeitsprüfung bestanden haben.",
        "status.inferred": "E3 -- folgt aus E1/E2 durch eine angegebene Ableitungskette.",
        "status.contested": "E4 -- Quellen im Korpus widersprechen sich.",
        "status.single_witness": "E5 -- eine einzelne Quelle, Zuverlässigkeit nicht geklärt.",
        "status.unsupported": "E6 -- nicht gefunden; Suchumfang angegeben. Kein Beleg für Nicht-Eintreten.",
        "status.negative": "E7 -- eine Quelle bejaht ausdrücklich das Nicht-Eintreten.",
        "status.out_of_scope": "E8 -- dieses Korpus kann diese Behauptung prinzipiell nicht adressieren.",
        # --- status short labels (status_badge macro) -----------------------------------
        "status_label.attested": "Belegt",
        "status_label.corroborated": "Bestätigt",
        "status_label.inferred": "Gefolgert",
        "status_label.contested": "Umstritten",
        "status_label.single_witness": "Einzelquelle",
        "status_label.unsupported": "Unbelegt",
        "status_label.negative": "Verneint",
        "status_label.out_of_scope": "Außerhalb des Umfangs",
        # --- v2 nav (base.html) -----------------------------------------------------------
        "nav.section_research": "Forschung",
        "nav.section_sources": "Quellen",
        "nav.section_audit": "Prüfpfad",
        "nav.section_teaching": "Lehre",
        "nav.overview": "Übersicht",
        "nav.evidence": "Belege",
        "nav.research_assistant": "Forschungsassistent",
        "nav.analysis": "Analyse",
        "nav.corpus": "Korpus",
        "nav.add_sources": "Quellen hinzufügen",
        "nav.help": "Hilfe",
        "nav.section_ecosystem": "Weitere Tools",
        "nav.interpreter": "Simultandolmetscher",
        "nav.compliance_assistant": "DSG- & DSA-Compliance-Assistent",
        # --- footer (base.html) and legal pages (privacy.html / terms.html) ---------------
        "footer.about": "Über DHRA",
        "footer.privacy": "Datenschutz",
        "footer.terms": "Nutzungsbedingungen",
        "footer.contact": "Kontakt",
        "footer.copyright": "&copy; 2026 DHRA &mdash; Digital Humanities Research Assistant. Alle Rechte vorbehalten.",
        "footer.operator": "Betrieben vom DHRA-Projekt. Ein gemeinnütziges, forschungsorientiertes Werkzeug für beleggestützte Forschung in den Digital Humanities.",
        "legal.title": "Datenschutzerklärung",
        "legal.updated": "Zuletzt aktualisiert",
        "legal.overview_h": "Überblick",
        "legal.overview_p": "DHRA (Digital Humanities Research Assistant \u2014 die Webanwendung auf dieser Website) ist ein beleggestütztes Forschungswerkzeug für die Digital Humanities. Diese Erklärung beschreibt, welche Daten diese Website verarbeitet und warum.",
        "legal.sources_h": "Was wir verarbeiten",
        "legal.sources_p": "In der öffentlichen Demo-Bereitstellung ist kein Konto erforderlich und für die Nutzung der Website werden keine personenbezogenen Daten erhoben: hochgeladene Quellen, Suchanfragen, Behauptungen und Prüfprotokolle werden nur für die Dauer der Sitzung im Speicher verarbeitet und nach einem Neustart zurückgesetzt. Das Sitzungs-Cookie (dhra_lang) speichert lediglich Ihre gewählte Sprache.",
        "legal.accounts_h": "Konten",
        "legal.accounts_p": 'Bereitstellungen mit aktivierten Konten können einen Benutzernamen oder eine E-Mail-Adresse, einen Passwort-Hash, die Kennung einer verbundenen Anmeldung über Google, Apple oder SWITCH edu-ID sowie forschungsbezogene Daten pro Konto speichern. Wenn Sie sich über einen dieser Anbieter anmelden, erfährt er, dass Sie diesen Dienst nutzen. Kontodaten werden niemals verkauft oder zu Marketingzwecken verwendet. Auf der Kontoseite können Sie einzelne Quellen oder das ganze Konto mit allen Daten löschen; Sicherungskopien des Betreibers laufen später ab.',
        'auth.with_email': 'Mit einer beliebigen E-Mail-Adresse registrieren',
        'auth.email_label': 'E-Mail-Adresse',
        'auth.send_link': 'Link zusenden',
        'auth.email_or_username': 'E-Mail-Adresse oder Benutzername',
        'auth.continue_with': 'Weiter mit {provider}',
        'auth.choose_password': 'Passwort wählen',
        'auth.save_password': 'Passwort speichern und anmelden',
        'auth.forgot_title': 'Passwort vergessen?',
        'auth.forgot_lede': 'Geben Sie Ihre Adresse ein, wir senden Ihnen einen Link für ein neues Passwort.',
        'auth.link_sent': 'Wenn diese Adresse unsere Mail empfangen kann, ist ein Link unterwegs. Prüfen Sie Posteingang und Spam-Ordner.',
        'auth.bad_email': 'Das ist keine gültige E-Mail-Adresse.',
        'auth.too_many': 'Zu viele Versuche. Bitte versuchen Sie es später erneut.',
        'auth.link_invalid': 'Dieser Link ist ungültig, abgelaufen oder wurde bereits benutzt. Bitte fordern Sie einen neuen an.',
        'auth.provider_failed': 'Die Anmeldung mit {provider} hat nicht funktioniert. Bitte versuchen Sie es erneut.',
        'auth.signup_closed': 'Die Registrierung ist auf dieser Installation geschlossen.',
        'auth.email_taken': 'Für diese E-Mail-Adresse gibt es bereits ein Konto. Melden Sie sich wie bisher an und verbinden Sie {provider} dann auf der Kontoseite.',
        'mail.signup_subject': 'DHRA: E-Mail-Adresse bestätigen',
        'mail.signup_body': 'Jemand, vermutlich Sie, möchte für diese Adresse ein DHRA-Konto erstellen. Öffnen Sie diesen Link innerhalb von 24 Stunden, um ein Passwort zu wählen. Falls Sie das nicht waren, ignorieren Sie diese Mail: Es wurde nichts angelegt.',
        'mail.reset_subject': 'DHRA: neues Passwort wählen',
        'mail.reset_body': 'Jemand, vermutlich Sie, hat einen Link zu Ihrem DHRA-Konto angefordert. Öffnen Sie ihn innerhalb einer Stunde, um ein neues Passwort zu wählen. Falls Sie das nicht waren, ignorieren Sie diese Mail: Es wurde nichts geändert.',
        'account.title': 'Mein Konto',
        "account.sign_out_everywhere": "Überall abmelden",
        "account.sign_out_everywhere_help": "Beendet alle Sitzungen dieses Kontos auf allen Geräten. Bei verlorenem Gerät oder gemeinsam genutztem Computer verwenden.",
        'account.sign_in_methods': 'Anmeldearten',
        'account.connected': 'verbunden',
        'account.connect': 'verbinden',
        'account.sources_title': 'Meine Quellen',
        'account.sources_lede': 'Beim Löschen einer Quelle werden die Datei, ihr Text, die Notizen dazu und jede Aussage, die sie zitiert, entfernt. Das lässt sich nicht rückgängig machen.',
        'account.col_added': 'Hinzugefügt',
        'account.col_size': 'Grösse',
        'account.col_claims': 'Zitierende Aussagen',
        'account.confirm_delete': 'endgültig löschen',
        'account.delete': 'Löschen',
        'account.confirm_missing': 'Bitte bestätigen Sie durch Ankreuzen.',
        'account.source_deleted': 'Die Quelle wurde gelöscht.',
        'account.drafts_title': 'KI-Entwürfe ({n})',
        'account.drafts_lede': 'Entwürfe können aus Ihren Quellen zitieren, ohne sie zu nennen; nach dem Löschen einer Quelle können solche Zitate zurückbleiben. Hier können Sie alle Entwürfe löschen.',
        'account.delete_drafts': 'Alle Entwürfe löschen',
        'account.drafts_deleted': 'Alle Entwürfe wurden gelöscht.',
        'account.delete_title': 'Mein Konto löschen',
        'account.delete_lede': 'Löscht Ihr Konto und Ihren persönlichen Arbeitsbereich. Beiträge in gemeinsamen Projekten können dort verbleiben und müssen gesondert geprüft werden. Sicherungskopien des Betreibers laufen später ab.',
        'account.type_name': 'Zur Bestätigung {name} eingeben',
        'account.delete_button': 'Konto und alle Daten löschen',
        'account.name_mismatch': 'Der eingegebene Name stimmt nicht überein.',
        'account.wrong_password': 'Falsches Passwort.',
        'account.sign_in_again': 'Zur Sicherheit: abmelden, erneut anmelden und das Konto innerhalb von 15 Minuten löschen.',
        'account.deleted': 'Ihr Konto und Ihr persönlicher Arbeitsbereich wurden gelöscht. Beiträge in gemeinsamen Projekten müssen gesondert geprüft werden.',
        'limit.llm_hour': 'Sie haben das Limit von {n} Modellanfragen pro Stunde erreicht. Bitte versuchen Sie es später erneut.',
        'limit.llm_day': 'Sie haben das heutige Limit von {n} Modellanfragen erreicht. Es wird um Mitternacht UTC zurückgesetzt.',
        'limit.total': 'Diese Installation hat das heutige Gesamtlimit ({n}) erreicht. Bitte versuchen Sie es morgen erneut.',
        'limit.input_too_long': 'Dieser Text ist für eine einzelne Modellanfrage zu lang (Limit {n} Zeichen).',
        'limit.model_tokens': 'Das heutige geschätzte Modell-Token-Budget ({n}) ist ausgeschöpft. Versuchen Sie es morgen erneut.',
        'limit.project_tokens': 'Das geschätzte Modell-Token-Budget dieses Projekts ({n}) ist für heute ausgeschöpft.',
        'limit.speech': 'Sie haben das heutige Limit von {n} Dolmetscher-Anfragen erreicht.',
        'limit.checks': 'Sie haben das heutige Limit von {n} Prüfungen erreicht.',
        'limit.storage': 'Ihr Dateispeicher ({n} MB) ist voll. Löschen Sie Quellen auf der Kontoseite.',
        'limit.text': 'Ihr Speicher für Text und Verlauf ({n} MB) ist voll. Löschen Sie Quellen oder Entwürfe auf der Kontoseite.',
        'limit.sources': 'Sie haben das Limit von {n} Quellen erreicht. Löschen Sie einige auf der Kontoseite.',
        'limit.disk': 'Der Speicherplatz des Servers wird knapp (weniger als {n} MB frei), daher kann nichts hinzugefügt werden. Bitte informieren Sie den Betreiber.',
        'auth.signup_limit': 'Heute können keine weiteren Konten erstellt werden. Bitte versuchen Sie es morgen erneut.',
        'auth.not_member': 'Der Zugang ist auf aktuelle Angehörige beschränkt von: {allowed}. Ihre edu-ID weist keine solche Zugehörigkeit aus. Verknüpfen Sie Ihr Hochschulkonto in Ihrem edu-ID-Profil oder wenden Sie sich an den Betreiber dieser Website.',
        'account.usage_title': 'Meine Nutzung',
        'account.usage_models': 'Modellanfragen heute',
        'account.usage_speech': 'Dolmetscher-Anfragen heute',
        'account.usage_files': 'Dateien (MB)',
        'account.usage_text': 'Text und Verlauf (MB)',
        'account.usage_sources': 'Quellen',
        'account.continue_to': 'Weiter zu {provider}',
        'account.connected_now': 'Die Anmeldeart wurde verbunden.',
        'mail.linked_subject': 'DHRA: Ihrem Konto wurde eine Anmeldeart hinzugefügt',
        'mail.linked_body': 'Die Anmeldung mit {provider} wurde soeben mit Ihrem DHRA-Konto verbunden. Falls Sie das nicht waren, trennen Sie sie auf der Kontoseite, wählen Sie ein neues Passwort und wenden Sie sich an den Betreiber dieser Website.',
        'account.disconnect': 'trennen',
        'account.disconnected_now': 'Die Anmeldeart wurde entfernt. Andere Geräte wurden abgemeldet.',
        "legal.llm_h": "KI-Funktionen",
        "legal.llm_p": "Chat-, Forschungsassistent- und Lehrfunktionen sind optional: Wenn ein LLM-Backend konfiguriert ist, können Abfragen und Quellenauszüge ausschließlich zur Erzeugung der generierten Antwort an dieses gesendet werden. Nichts wird zum Trainieren von Modellen Dritter verwendet, sofern die Bedingungen des Anbieters nichts anderes besagen.",
        "legal.rights_h": "Ihre Rechte",
        "legal.rights_p": "Gemäß DSGVO / Schweizer DSG und DSA können Sie jederzeit Zugriff, Berichtigung oder Löschung Ihrer Daten verlangen und Ihre Einwilligung widerrufen \u2014 schreiben Sie dafür an die auf dieser Seite genannte Kontaktadresse.",
        "legal.contact_h": "Kontakt",
        "legal.contact_p": "Fragen zu dieser Erklärung: wenden Sie sich über die Kontaktseite dieser Website an das DHRA-Projekt oder öffnen Sie ein Issue im öffentlichen Repository (github.com/Kutlu24/dhra).",
        "legal.terms_title": "Nutzungsbedingungen",
        "legal.terms_updated": "Zuletzt aktualisiert",
        "legal.terms_overview_h": "Zweck",
        "legal.terms_overview_p": "DHRA wird als Forschungswerkzeug für die Digital Humanities bereitgestellt. Es wird kostenlos und wie besehen für rechtmäßige Bildungs- und Forschungszwecke angeboten.",
        "legal.terms_use_h": "Zulässige Nutzung",
        "legal.terms_use_p": "Sie verpflichten sich, das Werkzeug rechtmäßig zu nutzen: Urheberrechte beim Hochladen von Quellen respektieren, den Dienst nicht stören und das Werkzeug nicht zur Erzeugung oder Verbreitung von Desinformation verwenden.",
        "legal.terms_data_h": "Ihre Daten",
        "legal.terms_data_p": "Sie behalten das Eigentum an den von Ihnen hochgeladenen Materialien (bei eigener Installation auf Ihrem eigenen Gerät) sowie an den von Ihnen erstellten Behauptungen und Analysen. Wir erheben keinen Anspruch auf Ihre Forschungsergebnisse.",
        "legal.terms_liability_h": "Haftungsbeschränkung",
        "legal.terms_liability_p": "Das Werkzeug wird ohne Gewähr bereitgestellt. Automatisierte Ausgaben (KI-generierte Antworten, Bewertungen, Leselisten) sind nur Vorschläge und ersetzen niemals die eigene Überprüfung anhand der Primärquellen.",
        "legal.terms_contact_h": "Kontakt",
        "legal.terms_contact_p": "Fragen zu diesen Bedingungen: wenden Sie sich über die Kontaktseite dieser Website an das DHRA-Projekt.",
        # --- macros/cards.html (evidence_card) ---------------------------------------------
        "evidence.open_source": "Quelle öffnen &rarr;",
        # --- dashboard.html (new homepage, was search.html's empty state) -----------------
        "dashboard.h1": "Beleggestützte Forschung für die Digital Humanities",
        "dashboard.lede": "Durchsuchen Sie Ihre Quellen, verfolgen Sie jede Behauptung bis zur Quelle zurück und stellen Sie Ihre eigenen Schlussfolgerungen infrage.",
        "dashboard.hero_note": "Belege vor Erzählung: Quelle hinzufügen, die genaue Textstelle finden, eine nachvollziehbare Behauptung aufbauen, vor dem Vertrauen prüfen.",
        "dashboard.hero_step1": "Quelle hinzufügen",
        "dashboard.hero_step2": "Textstelle finden",
        "dashboard.hero_step3": "Behauptung aufbauen",
        "dashboard.hero_step4": "Prüfen",
        "dashboard.search_placeholder": "Was erforschen Sie?",
        "dashboard.search_button": "Forschung starten",
        "dashboard.stat_sources": "Quellen",
        "dashboard.stat_claims": "Behauptungen",
        "dashboard.stat_contested": "Umstritten",
        "dashboard.how_it_works_heading": "So funktioniert es",
        "dashboard.step1_heading": "Quellen hinzufügen",
        "dashboard.step1_body": "Laden Sie ein PDF, ein gescanntes Bild, eine TEI/XML-Datei hoch oder fügen Sie Text direkt ein.",
        "dashboard.step2_heading": "Belege finden",
        "dashboard.step2_body": "Die wörtliche, an Fundstellen gebundene Suche findet die genaue Textstelle, nie nur eine Zusammenfassung.",
        "dashboard.step3_heading": "Behauptungen aufbauen",
        "dashboard.step3_body": "Formulieren Sie Ihre Behauptung, verknüpfen Sie Belege, die sie stützen oder ihr widersprechen.",
        "dashboard.step4_heading": "Ihre Forschung prüfen",
        "dashboard.step4_body": "Prüfen Sie Quellenkonzentration, zeitliche Abdeckung und Lücken, bevor Sie einer Schlussfolgerung vertrauen.",
        "dashboard.recent_heading": "Zuletzt",
        "dashboard.recent_none": "Noch nichts &mdash; probieren Sie eine Suche oder fügen Sie Ihre erste Quelle hinzu.",
        "dashboard.first_visit_cta": '<a href="/start">Neu hier? Die 60-Sekunden-Tour &rarr;</a>',
        # --- start.html (onboarding wizard) -------------------------------------------------
        "start.title": "Ein Forschungsprojekt starten",
        "start.step1_heading": "Was erforschen Sie?",
        "start.step1_placeholder": "z.B. osmanische Stadtgeschichte",
        "start.continue": "Weiter &rarr;",
        "start.step2_heading": "Fügen Sie Ihre Quellen hinzu",
        "start.step2_body": "Laden Sie hoch, was Sie haben, oder erkunden Sie mit dem, was bereits in diesem Korpus vorhanden ist.",
        "start.step2_add": "Quellen hinzufügen &rarr;",
        "start.step2_skip": "Vorerst überspringen &rarr;",
        "start.step3_heading": "Was möchten Sie tun?",
        "start.step3_evidence": "Belege finden",
        "start.step3_claim": "Eine Behauptung prüfen",
        "start.step3_paper": "Ein Papier begutachten",
        "start.step4_heading": "Bereit",
        "start.step4_body": "Ihr Forschungsarbeitsbereich ist bereit.",
        "start.step4_cta_evidence": "Erkundung starten &rarr;",
        "start.step4_cta_claims": "Eine Behauptung prüfen &rarr;",
        # --- sources.html (corpus browse, new) ----------------------------------------------
        "sources.title": "Korpus",
        "sources.lede": "Jede aktive Quelle in diesem Korpus, gruppiert nach Herkunft.",
        "sources.col_source": "Quelle",
        "sources.col_items": "Objekte",
        "sources.col_items_list": "Objekte",
        "sources.none": "Noch keine Quellen.",
        # --- claim_detail.html additions ---------------------------------------------------
        "claim_detail.view_provenance": "Belegdiagramm ansehen &rarr;",
        # --- macros/graph.html ---------------------------------------------------------------
        "graph.none": "Keine.",
        # --- trace.html / audit trail --------------------------------------------------------
        "trace.audit_heading": "Forschungsprüfpfad",
        "trace.audit_none": "Noch keine Aktivität erfasst.",
        "trace.export": "Prüfpfad exportieren",
        "trace.decisions_toggle": "Entscheidungsprotokoll",
        "trace.raw_toggle": "Rohes Ereignisprotokoll",
        # --- aggregate.html (Corpus Analysis redesign) ---------------------------------------
        "aggregate.no_warnings_heading": "&#10003; Keine Warnungen auf Korpusebene festgestellt",
        "aggregate.no_warnings_body": "Wir haben Quellenkonzentration, zeitliche Abdeckung, Sprachabdeckung und fehlgeschlagene Erwerbungen geprüft.",
        "aggregate.limitations_detected": "{n} Einschränkung(en) festgestellt",
        "aggregate.source_concentration_heading": "Quellenkonzentration",
        "aggregate.date_coverage_heading": "Zeitliche Abdeckung",
        "aggregate.language_heading": "Sprache",
        "aggregate.gap_detected": "Lücke festgestellt",
        # --- exclusions.html (5-bucket regroup) ----------------------------------------------
        "exclusions.group_duplicate": "Duplikat",
        "exclusions.group_low_quality": "Geringe Qualität",
        "exclusions.group_outside_scope": "Außerhalb des Forschungsumfangs",
        "exclusions.group_acquisition_problem": "Erwerbungsproblem",
        "exclusions.group_other": "Sonstiges",
        "exclusions.remain_auditable": "Ausgeschlossene Quellen bleiben prüfbar.",
        "exclusions.view_history": "Ausschlussverlauf ansehen &rarr;",
        "exclusions.col_reason": "Grund",
        # --- assistant.html / teaching.html (Research/Teaching split) -----------------------
        "assistant.title_v2": "Forschungsassistent",
        "presentation.title": "Präsentation",
        "presentation.lede": "Erstellt aus Ihrem Korpus eine Präsentation (.pptx) in einer anderen Sprache. Die Folien stützen sich nur auf gefundene Auszüge; die letzten Folien listen diese wörtlich mit Fundstellen auf.",
        "presentation.topic": "Thema",
        "presentation.lang": "Sprache der Präsentation",
        "presentation.n": "Inhaltsfolien",
        "presentation.button": ".pptx erstellen",
        "teaching.title": "Lehre",
        "teaching.lede": "Das Modell schlägt nur vor &mdash; jedes Ergebnis unten ist ein zu prüfender Entwurf, nie automatisch übernommen.",
        # --- demo banner (visual redesign, copy stays operator-controlled) ------------------
        "demo_banner.label": "Demo-Umgebung",
        # --- chat.html action buttons ----------------------------------------------------------
        "chat.action_find_supporting": "Stützende Belege finden",
        "chat.action_find_contradicting": "Widersprechende Belege finden",
        "chat.action_compare_sources": "Quellen vergleichen",
        "chat.action_identify_gaps": "Lücken identifizieren",
        # --- content pages (how-it-works / about / evidence-based-research) -----------------
        "how_it_works.title": "So funktioniert DHRA",
        "how_it_works.lede": "Vier Schritte von einer Quelle auf Ihrem Schreibtisch zu einer prüfbaren, beleggestützten Schlussfolgerung.",
        "about.title": "Über DHRA",
        "about.body": "<p>DHRA ist ein beleggestützter Forschungsarbeitsbereich für die Geisteswissenschaften. Seine zentrale "
        "Regel ist einfach: <strong>immer erst der Beleg, dann die Erzählung</strong>. Jeder Behauptung, die Sie prüfen, wird "
        "ein Status zugewiesen &mdash; belegt, umstritten, Einzelquelle, unbelegt &mdash; durch deterministischen Code, der die "
        "verknüpften Belege liest, nie durch das Urteil eines Modells.</p>"
        '<p>DHRA ist keine Autorität und löst Widersprüche zwischen Quellen nicht für Sie auf: Wenn Quellen widersprechen, ist '
        'dieser Widerspruch selbst der Befund (Status E4, umstritten), erhalten und angezeigt, nie stillschweigend für Sie entschieden.</p>'
        '<p>DHRA wird über die Weboberfläche oder die skriptfähige CLI genutzt. Ein MCP-Server unterstützt zusätzlich Agenten. '
        'Diese Schnittstellen teilen ein Korpus nur bei Zugriff auf dasselbe Store-Verzeichnis &mdash; siehe <a href="/tutorial">Erste Schritte</a>.</p>',
        "evidence_based_research.title": "Beleggestützte Forschung, verankert in Ihren eigenen Quellen",
        "evidence_based_research.body": "<p>Beleggestützte Forschung beginnt mit einer einfachen Disziplin: nie mehr behaupten, "
        "als Ihre Quellen tatsächlich stützen, und den Weg von einer Schlussfolgerung zurück zu ihrer Quelle immer intakt "
        "halten. DHRA verankert diese Disziplin im Werkzeug selbst, statt sie dem Gedächtnis oder der Fußnotenpflege zu überlassen.</p>"
        "<p>Jedes Suchergebnis ist an eine Fundstelle gebunden &mdash; es nennt die genaue Quelle, Seite und Textstelle, aus der "
        "es stammt. Jede geprüfte Behauptung trägt einen epistemischen Status (belegt, umstritten, Einzelquelle, unbelegt), der "
        "von Code aus den verknüpften Belegen berechnet wird, nicht von einem KI-Modell behauptet. Wenn sich zwei Quellen "
        "widersprechen, zeigt DHRA den Widerspruch, statt eine Seite zu wählen.</p>"
        '<p>Das unterscheidet einen beleggestützten Forschungsassistenten von einem allgemeinen Chatbot: DHRA antwortet nie ohne '
        'Belege und verbirgt nie, was es nicht finden konnte. Siehe <a href="/how-it-works">So funktioniert es</a> oder '
        '<a href="/tutorial">Erste Schritte</a>.</p>',
        # --- signup.html / login.html (accounts) ---------------------------------------------
        "signup.title": "Registrieren",
        "signup.lede": "Erstellen Sie Ihren eigenen privaten Arbeitsbereich -- ein Korpus, Behauptungen und einen Prüfpfad, die nur Sie sehen.",
        "signup.ephemeral_note": "Der Speicher dieses Deployments wird bei jedem Neustart zurückgesetzt, Ihr Konto eingeschlossen. Für eine echte, dauerhafte private Kopie hosten Sie DHRA selbst oder nutzen Sie ein Deployment mit dauerhaftem Speicher.",
        "signup.username_label": "Benutzername",
        "signup.password_label": "Passwort",
        "signup.password_confirm_label": "Passwort bestätigen",
        "signup.submit": "Konto erstellen",
        "signup.have_account": 'Bereits ein Konto? <a href="/login">Anmelden</a>.',
        "login.title": "Anmelden",
        "login.submit": "Anmelden",
        "login.no_account": 'Noch kein Konto? <a href="/signup">Registrieren</a>.',
        # --- base.html sidebar auth status --------------------------------------------------
        "auth.signed_in_as": "Angemeldet als {username}",
        "auth.log_out": "Abmelden",
        "auth.sign_up": "Registrieren",
        "auth.log_in": "Anmelden",
        # --- content pages, batch 2 (remaining SEO pages + documentation/blog/welcome) --------
        "dh_research.title": "Software für Digital-Humanities-Forschung, aufgebaut um Belege",
        "dh_research.body": "<p>Digital-Humanities-Forscher arbeiten bereits mit TEI-Editionen, IIIF-Bildservern, "
        "Archivfindmitteln und OCR-Pipelines -- aber die meisten Werkzeuge in dieser Kette sind auf die "
        "Katalogisierung oder Veröffentlichung einer Quelle ausgelegt, nicht auf das Bindeglied zwischen einer "
        "Quelle und der Schlussfolgerung, die man aus ihr zieht. DHRA ist kein Digital-Edition-Werkzeug und kein "
        "Repositorium; es ist der Forschungsarbeitsbereich, der nach dem Erwerb und vor der Veröffentlichung steht.</p>"
        "<p>Laden Sie hoch, was Sie bereits haben -- Scans, Transkriptionen, Klartext, TEI/XML -- und DHRA hält die "
        "gesamte Kette vom Rohdatum über die Transkription bis zur Übersetzung intakt, statt sie zu einem sauber "
        "aussehenden Endtext zusammenzufalten. Die Suche ist wörtlich und an Fundstellen gebunden, keine "
        "semantische Vermutung. Behauptungen, die Sie aufbauen, tragen einen Status, der von deterministischem "
        "Code aus den tatsächlich verknüpften Belegen berechnet wird, nie von einem Modell behauptet.</p>"
        '<p>Siehe <a href="/how-it-works">So funktioniert es</a> oder lesen Sie das Argument für '
        '<a href="/evidence-based-research">beleggestützte Forschung</a>.</p>',
        "research_assistant_page.title": "Ein KI-Forschungsassistent, der nur vorschlägt, nie entscheidet",
        "research_assistant_page.body": "<p>DHRAs Forschungsassistent -- Chat, Vorschläge für Forschungsfragen, "
        "Widerlegungssuche und Papierprüfung -- ist auf dieselbe Weise verankert wie jede andere Oberfläche des "
        "Werkzeugs: er entwirft, Sie prüfen, nichts wird automatisch übernommen.</p>"
        "<p>Der Chat antwortet nie, ohne zuvor eine echte Suche in Ihrem Korpus durchzuführen -- kein Beleg, keine "
        "Antwort, nicht einmal eine Einschränkung. Die Widerlegungssuche bittet das Modell, widerlegungsorientierte "
        "Suchformulierungen für eine Behauptung vorzuschlagen, und führt dann jede als echte Suche gegen Ihre "
        "Quellen aus -- das Modell darf nie selbst entscheiden, ob die Behauptung standhielt. Die Papierprüfung "
        "extrahiert Kandidatenbehauptungen aus einem Papier und findet für jede echte Korpusbelege; sie vergibt nie "
        "ein Urteil.</p>"
        "<p>Jedes Ergebnis landet als prüfbarer Entwurf, mit Zeitstempel und Zuordnung, direkt neben den echten "
        "Suchergebnissen, die es hervorgebracht haben -- nicht in Prosa verpackt, der man einfach vertrauen müsste.</p>",
        "claims_evidence_page.title": "Wie DHRA den Status einer Behauptung bestimmt",
        "claims_evidence_page.body": "<p>Jede Behauptung, die Sie in DHRA prüfen, erhält einen von acht "
        "Statuscodes -- E1 belegt, E2 bestätigt, E3 gefolgert, E4 umstritten, E5 Einzelquelle, E6 unbelegt, E7 "
        "verneint, E8 außerhalb des Umfangs -- und jeder davon wird von einer kleinen, deterministischen Funktion "
        "berechnet, die die verknüpften Belegfundstellen liest. Es gibt in DHRA keinen Codepfad, in dem ein "
        "Sprachmodell einen Status vergibt.</p>"
        "<p>Die Regeln sind einfach und fest: Jede widersprechende Fundstelle macht eine Behauptung E4 (umstritten), "
        "unabhängig davon, wie viel stützender Beleg existiert -- Uneinigkeit zwischen Quellen ist selbst der "
        "Befund, nichts, das man wegmitteln sollte. Der Status einer Behauptung kann mit sich ändernden Belegen "
        "frei fallen, aber nur steigen, wenn die zugrundeliegende Belegmenge tatsächlich strikt wächst -- dieselbe "
        "Frage erneut zu stellen oder umzuformulieren kann den Status einer Behauptung nie von selbst anheben.</p>"
        '<p>Die vollständige Statustabelle finden Sie unter <a href="/tutorial">Erste Schritte</a>, oder lesen Sie '
        'das breitere Argument für <a href="/evidence-based-research">beleggestützte Forschung</a>.</p>',
        "dh_ai_page.title": "KI für Digital Humanities: verankert, nicht ratend",
        "dh_ai_page.body": "<p>Die meisten \"KI für Forschung\"-Werkzeuge sind darauf ausgelegt, schnell eine "
        "flüssig und selbstsicher klingende Antwort zu liefern. DHRA ist darauf ausgelegt, eine vertretbare zu "
        "liefern -- selbst wenn das langsamer bedeutet, oder gar keine Antwort. Der Unterschied zeigt sich überall: "
        "ein Chat, der ohne Beleg nicht antwortet, ein Behauptungsstatus, den ein Modell strukturell nicht vergeben "
        "darf, ein Bias-Bericht, der vor jeder Aggregatansicht läuft statt nachdem Sie bereits eine Schlussfolgerung "
        "gezogen haben.</p>"
        "<p>DHRA hat zwei Hauptzugänge für Menschen: die gehostete Weboberfläche und ein installierbares "
        "Kommandozeilenwerkzeug. Ein MCP-Server unterstützt zusätzlich Agenten unter denselben Belegregeln. "
        'Eine lokale CLI und diese Demo teilen Daten nicht automatisch; siehe <a href="/tutorial">Erste Schritte</a>.</p>',
        "historical_docs_page.title": "Arbeiten mit historischen Dokumenten und Primärquellen",
        "historical_docs_page.body": "<p>Eine historische Quelle kommt selten als sauberer Text an. Es ist ein "
        "Scan, dann eine OCR- oder manuelle Transkription, manchmal darauf eine Übersetzung oder Normalisierung -- "
        "jeder Schritt eine echte Transformation mit eigenem Ersteller, eigener Version und Fehlerrate. DHRA "
        "modelliert dies explizit als Kette von Repräsentationen (Transkription &rarr; Übersetzung &rarr; "
        "Normalisierung, jede mit einem Elternverweis zurück zum ursprünglichen Rohdatum), statt sie stillschweigend "
        "zu verwerfen, sobald ein sauber aussehender Endtext existiert.</p>"
        "<p>Laden Sie ein PDF, ein gescanntes Bild oder eine TEI/XML-Datei direkt hoch. OCR-Konfidenz und andere "
        "Qualitätssignale bleiben an die Textstelle geheftet, die sie beschreiben -- als "
        "Transkriptionsqualitätshinweis angezeigt, nie geglättet oder verborgen. Wenn ein Scan tatsächlich zu "
        "schlecht ist, um zuverlässig durchsucht zu werden, wird er ausgeschlossen (nie gelöscht), mit einem "
        "angegebenen, umkehrbaren Grund, und bleibt bis zur Wiederherstellung aus Suche und Aggregaten heraus.</p>"
        '<p>Siehe <a href="/how-it-works">So funktioniert es</a> für den vollständigen Weg von der Quelle zur '
        'Behauptung.</p>',
        "documentation_page.title": "Dokumentation",
        "documentation_page.body": "<p>DHRA ist auf drei Wegen über dasselbe Korpus erreichbar: diese "
        "Weboberfläche, ein skriptfähiges Kommandozeilenwerkzeug und ein MCP-Server für KI-Agenten-Workflows. Die "
        'App-interne <a href="/tutorial">Erste-Schritte</a>-Anleitung führt Schritt für Schritt durch die '
        "Weboberfläche, inklusive des Terminal-Äquivalents für jeden Schritt. Unten folgt eine kurze Referenz für "
        "die Arbeit direkt vom Terminal oder Skript aus.</p>",
        "documentation_page.cli_note": "Jeder obige Befehl spricht mit demselben Store-Verzeichnis wie die Weboberfläche -- richten Sie --store (oder DHRA_STORE_DIR) darauf.",
        "documentation_page.source_link": "Quellcode und vollständiges README auf GitHub",
        "blog_page.title": "Blog",
        "blog_page.lede": "Notizen zum Aufbau eines beleggestützten Forschungswerkzeugs -- Designentscheidungen und warum DHRA so funktioniert, wie es funktioniert.",
        "blog_page.post1_title": "Warum DHRA das Modell nie entscheiden lässt",
        "blog_page.post1_body": "<p>Die eine Designentscheidung, die alles andere in DHRA prägt, ist diese: Der "
        "epistemische Status einer Behauptung -- belegt, umstritten, Einzelquelle, unbelegt -- ist niemals etwas, "
        "das ein Sprachmodell vergeben darf. Er wird von einer kleinen, deterministischen Funktion berechnet, die "
        "die Belegfundstellen liest, die ein Forscher (oder eine verifizierte Unabhängigkeitsprüfung) bereits mit "
        "dieser Behauptung verknüpft hat.</p>"
        "<p>Das klingt nach einem kleinen technischen Detail, ändert aber, was das Werkzeug ehrlich über sich "
        "selbst behaupten kann. Ein Modell, das Konfidenzwerte vergibt, trifft eine Ermessensentscheidung, "
        "verkleidet als Zahl -- für niemand anderen prüfbar, und auf eine Weise trivial falsch sein kann, die "
        "dennoch autoritativ klingt. Deterministischer Code, der eine explizite Belegmenge liest, ist im Vergleich "
        "langweilig, und das ist der Punkt: Sie können die Funktion lesen, Sie sehen genau, warum eine Behauptung "
        "E1 statt E4 ist, und die Antwort ändert sich nicht danach, welches Modell gerade geantwortet hat oder wie "
        "die Frage formuliert war.</p>"
        "<p>Überall sonst, wo DHRA ein Sprachmodell nutzt -- Chat, Vorschläge für Forschungsfragen, "
        "Widerlegungssuche, Papierprüfung -- gilt dieselbe Disziplin: Das Modell schlägt vor, und etwas Prüfbares "
        "(eine echte Suche, eine echte Fundstelle, die eigene Prüfung des Forschers) entscheidet. Das ist eine "
        "engere Aufgabe für KI, als die meisten Forschungswerkzeuge ihr geben, und genau diese Enge ist das ganze "
        "Wertversprechen.</p>",
        "welcome_page.hero_title": "Forschung aus Belegen, nicht aus Annahmen.",
        "welcome_page.hero_lede": "DHRA hilft Geisteswissenschaftlern, Behauptungen im eigenen Quellenkorpus zu finden, zu prüfen und zurückzuverfolgen.",
        "welcome_page.cta_try": "Demo ausprobieren",
        "welcome_page.cta_signup": "Eigenen Arbeitsbereich registrieren",
        "welcome_page.flow_heading": "Von der Quelle zur Behauptung",
        "welcome_page.flow_source": "QUELLE",
        "welcome_page.flow_evidence": "BELEG",
        "welcome_page.flow_claim": "BEHAUPTUNG",
        "welcome_page.flow_contradiction": "WIDERSPRUCH",
        "welcome_page.flow_audit": "PRÜFUNG",
        "welcome_page.why_heading": "Warum DHRA anders ist",
        "welcome_page.why1_title": "Jedes Ergebnis hat eine Fundstelle",
        "welcome_page.why1_body": "Keine Paraphrase -- die genaue Quelle, Seite und Textstelle, aus der ein Ergebnis stammt.",
        "welcome_page.why2_title": "Behauptungen sind bis zum Beleg zurückverfolgbar",
        "welcome_page.why2_body": "Jeder Status wird aus verknüpften Fundstellen berechnet, nie von einem Modell behauptet.",
        "welcome_page.why3_title": "Widersprechende Belege bleiben erhalten",
        "welcome_page.why3_body": "Wenn Quellen widersprechen, ist dieser Widerspruch selbst der Befund -- gezeigt, nicht für Sie aufgelöst.",
        "welcome_page.why4_title": "Quellen werden ausgeschlossen, nie stillschweigend gelöscht",
        "welcome_page.why4_body": "Eine umkehrbare, begründete Annotation -- das ursprüngliche Objekt ist nie weg.",
        "welcome_page.why5_title": "Jede Forschungsaktion ist prüfbar",
        "welcome_page.why5_body": "Suchen, Ausschlüsse und Behauptungsprüfungen stehen alle in einem lesbaren Protokoll.",
        "welcome_page.why6_title": "KI schlägt vor, Menschen entscheiden",
        "welcome_page.why6_body": "Das Modell entwirft; deterministischer Code und Ihre eigene Prüfung entscheiden, was Bestand hat.",
    },
    "fr": {
        'nav.events': 'Colloques & appels',
        'events.title': 'Colloques, ateliers &amp; appels à communications',
        'events.meta': 'Surveille des flux publics pour trouver colloques, ateliers et appels à communications correspondant à vos mots-clés, avec un rapport régulier.',
        'events.lede': 'Flux RSS/Atom et calendriers publics (WikiCFP, H-Soz-Kult, &hellip;) analysés selon vos mots-clés. Aucun processus en arrière-plan : cliquez sur <strong>Vérifier maintenant</strong> ou planifiez <code>dhra events report --check --out report.md</code> dans votre propre cron.',
        'events.error_prefix': 'Échec de la vérification :',
        'events.warn_prefix': 'Certains flux ont échoué :',
        'events.keywords_heading': 'Mots-clés',
        'events.col_keyword': 'mot-clé',
        'events.no_keywords': 'Aucun mot-clé &mdash; tous les éléments des flux sont listés. Ajoutez-en un pour filtrer.',
        'events.keyword_placeholder': 'p. ex. humanités numériques',
        'events.add_keyword': 'Ajouter un mot-clé',
        'events.feeds_heading': 'Flux',
        'events.feeds_note': "Les flux sont gérés par l'opérateur : <code>dhra events feed-add URL LABEL</code>.",
        'events.report_link': 'Rapport (Markdown)',
        'events.list_heading': 'Événements ({n})',
        'events.deadline': 'échéance',
        'events.event_date': 'date',
        'events.no_date': 'date non indiquée',
        'events.none': "Rien pour l'instant &mdash; cliquez sur Vérifier maintenant.",
        # --- app chrome / nav ---------------------------------------------------
        "app.tagline_eyebrow": "Digital Humanities Research Assistant",
        "app.tagline": "Les preuves avant le récit, toujours.",
        "app.tagline_subtitle": "Chaque découverte reste reliée à sa source.",
        "nav.search": "Recherche",
        "nav.chat": "Discussion",
        "nav.add_item": "Ajouter un élément",
        "nav.claims": "Affirmations",
        "nav.aggregate": "Agrégation",
        "nav.exclusions": "Exclusions",
        "nav.trace": "Journal",
        "nav.discovery": 'Bibliographie',
        "discovery.title": 'Recherche bibliographique',
        "discovery.lede": 'Interroger des catalogues bibliographiques ouverts, tenir une liste de lecture et l’exporter. Les mots recherchés sont envoyés aux fournisseurs cochés.',
        "discovery.disabled": 'Aucun fournisseur de catalogue n’est activé sur cette installation (l’exploitant définit DHRA_DISCOVERY_PROVIDERS). Les liens sous le formulaire cherchent ailleurs.',
        "discovery.query": 'Mots-clés, titre, auteur ou DOI',
        "discovery.year_from": 'De l’année',
        "discovery.year_to": 'À l’année',
        "discovery.type": 'Type',
        "discovery.any": 'tous',
        "discovery.terms": 'conditions',
        "discovery.search": 'Rechercher',
        "discovery.elsewhere": 'Chercher directement sur :',
        "discovery.results": 'Résultats',
        "discovery.problem_limit": 'trop de requêtes à l’instant ; pas de réponse',
        "discovery.problem_quota": 'quota journalier épuisé ; non interrogé',
        "discovery.problem_failed": 'n’a pas répondu',
        "discovery.partial": 'Résultats incomplets : tous les fournisseurs n’ont pas répondu.',
        "discovery.not_evidence": 'Notices de catalogue, pas des preuves : elles n’entrent dans aucune affirmation. La couverture n’est jamais complète.',
        "discovery.open_access": 'accès libre',
        "discovery.save": 'Ajouter à la liste',
        "discovery.is_saved": 'Dans votre liste',
        "discovery.saved": 'Liste de lecture',
        "discovery.export": 'Exporter :',
        "discovery.remove": 'Retirer',
        "discovery.none_saved": 'Rien d’enregistré.',
        "discovery.error_limit": 'Trop de recherches durant la dernière heure. Réessayez plus tard.',
        "discovery.error_input": 'Vérifiez la requête et les années.',
        "nav.review": 'Revue de littérature',
        "nav.citations": 'Citations',
        "review.title": 'Revue de littérature',
        "review.lede": 'Trier la liste de lecture, motiver les exclusions et construire une matrice des éléments. Tous les jugements sont les vôtres.',
        "review.matrix": 'Matrice (CSV)',
        "review.report": 'Rapport de revue (Markdown)',
        "review.criteria": 'Critères d’inclusion et d’exclusion',
        "review.save": 'Enregistrer',
        "review.screen": 'Trier',
        "review.reason": 'Motif (obligatoire pour exclure)',
        "review.topic": 'Thème',
        "review.field": 'Type de note',
        "review.basis": 'Ce que vous avez lu',
        "review.text": 'Note',
        "review.locator": 'Passage du corpus (obligatoire pour le texte intégral)',
        "review.add_note": 'Ajouter la note',
        "review.decision_undecided": 'Pas encore trié',
        "review.decision_include": 'Inclus',
        "review.decision_exclude": 'Exclu',
        "review.field_finding": 'Résultat',
        "review.field_method": 'Méthode',
        "review.field_limitation": 'Limite',
        "review.field_disagreement": 'Désaccord',
        "review.field_question": 'Question de recherche',
        "review.field_note": 'Remarque',
        "review.basis_metadata": 'notice seule',
        "review.basis_abstract": 'résumé',
        "review.basis_full_text": 'texte intégral',
        "citations.title": 'Explorateur de citations',
        "citations.lede": 'Ce qu’une publication cite et ce qui la cite, d’après OpenAlex. Citer n’est pas approuver, et un nombre n’est pas une mesure de fiabilité.',
        "citations.disabled": 'L’explorateur exige le fournisseur OpenAlex, qui n’est pas activé.',
        "citations.direction": 'Afficher',
        "citations.references": 'Cités par ce travail',
        "citations.citations": 'Travaux qui le citent',
        "citations.show": 'Afficher',
        "citations.year": 'Année',
        "citations.publication": 'Publication',
        "citations.truncated": 'seuls les plus récents sont affichés',
        "citations.error_input": 'Saisissez un DOI.',
        "citations.error_unknown": 'OpenAlex ne connaît pas ce DOI.',
        "citations.error_limit": 'Trop de requêtes. Réessayez plus tard.',
        "citations.error_quota": 'Le quota journalier est épuisé.',
        "citations.error_failed": 'OpenAlex n’a pas répondu.',
        "discovery.plan": 'Proposer des requêtes (modèle de langue)',
        "discovery.plan_help": 'Le modèle ne propose que des formulations. Vous choisissez ; les résultats viennent toujours des catalogues.',
        "discovery.question": 'Question de recherche',
        "discovery.propose": 'Proposer',
        "discovery.error_plan": 'Aucune proposition exploitable du modèle.',
        "review.new_citations": 'Chercher de nouvelles citations des publications incluses',
        "review.found": 'Nouvelles publications citantes :',
        "review.landscape": 'Couverture de cette liste',
        "review.landscape_help": 'Uniquement sur les notices réunies ici. Une lacune est une question à vérifier, pas un constat sur la recherche.',
        "review.dimension": 'Dimension',
        "review.counts": 'Nombre',
        "review.dim_languages": 'Langues (? = non indiquée)',
        "review.dim_decades": 'Décennies',
        "review.dim_types": 'Types',
        "review.dim_decisions": 'Tri',
        "review.dim_searched": 'Catalogues : requêtes / sans réponse',
        "fulltext.add": 'Texte intégral',
        "fulltext.find": 'Chercher une version en libre accès',
        "fulltext.confirm": 'Télécharger cette version dans le corpus ?',
        "fulltext.licence": 'Licence',
        "fulltext.no_licence": 'non indiquée ; à vérifier avant diffusion',
        "fulltext.download": 'Télécharger',
        "fulltext.cancel": 'Annuler',
        "fulltext.file": 'Votre exemplaire (PDF, texte, TEI)',
        "fulltext.basis": 'Base d’utilisation',
        "fulltext.upload": 'Ajouter au corpus',
        "fulltext.in_corpus": 'Dans le corpus :',
        "fulltext.error_unknown": 'Cette publication n’est pas dans la liste.',
        "fulltext.error_no_doi": 'Sans DOI, impossible de chercher une version ouverte.',
        "fulltext.error_none": 'OpenAlex ne connaît pas de PDF en libre accès.',
        "fulltext.error_quota": 'Trop de requêtes. Réessayez plus tard.',
        "fulltext.error_failed": 'Le service n’a pas répondu.',
        "fulltext.error_refused": 'Cette adresse ne peut pas être consultée.',
        "fulltext.error_robots": 'Le site n’autorise pas la récupération automatique. Téléchargez-le puis déposez-le ici.',
        "fulltext.error_restricted": 'Accès restreint. Si vous y avez droit, déposez votre exemplaire.',
        "fulltext.error_not_pdf": 'L’adresse n’a pas fourni de PDF (souvent une page d’accueil ou de connexion).',
        "fulltext.error_too_large": 'Le fichier est trop volumineux.',
        "fulltext.error_input": 'Requête invalide.',
        "nav.debates": 'Débats',
        "debates.title": 'Débats scientifiques',
        "debates.lede": 'Notez quelle publication défend quelle position. DHRA signale ce qui manque ; il ne tranche pas.',
        "debates.question": 'Question débattue',
        "debates.open": 'Ouvrir le débat',
        "debates.add": 'Rattacher une publication à une position',
        "debates.position": 'Position',
        "debates.publication": 'Publication',
        "debates.observed": 'À vérifier (sur les seules publications réunies ici) :',
        "debates.search_other": 'Chercher d’autres positions',
        "debates.obs_one_side": 'Moins de deux positions ; l’avis opposé n’est pas encore réuni',
        "debates.obs_same_author": 'Toutes les publications de cette position partagent un auteur : ce ne sont pas des voix distinctes',
        "debates.obs_unread": 'Aucun passage du texte intégral n’étaye encore cette attribution',
        "debates.obs_both_sides": 'Classée sous plusieurs positions',
        "debates.obs_languages": 'Aucune publication enregistrée dans ces langues',
        "debates.obs_one_period": 'Toutes les publications datent d’une courte période',
        "nav.audio": 'Enregistrements',
        "audio.title": 'Enregistrements',
        "audio.lede": 'Ajoutez entretiens et autres enregistrements comme sources. Ils sont transcrits sur ce serveur et envoyés à aucun service externe.',
        "audio.file": 'Enregistrement',
        "audio.language": 'Langue',
        "audio.detect": 'détecter',
        "audio.reference": 'Titre ou cote',
        "audio.consent": 'Je déclare que les personnes enregistrées ont consenti à cet usage.',
        "audio.detail": 'Détails du consentement (facultatif : qui, quand, quels usages)',
        "audio.add": 'Ajouter et transcrire',
        "audio.declared_by": 'consentement déclaré par',
        "audio.transcript": 'Transcription automatique (à vérifier)',
        "audio.open": 'Ouvrir comme source',
        "audio.waiting": 'Transcription en cours. Rechargez plus tard.',
        "audio.failed": 'La transcription a échoué.',
        "audio.no_text": 'Pas encore de transcription.',
        "audio.again": 'Transcrire',
        "audio.withdraw": 'Consentement retiré : supprimer',
        "audio.withdraw_confirm": 'Supprimer définitivement l’enregistrement, sa transcription et ce qui s’y appuie.',
        "tutorial.literature_title": 'Littérature, débats et enregistrements',
        "tutorial.literature_body": '<a href="/discovery">Littérature</a> interroge des catalogues ouverts (s’ils sont activés) et tient une liste de lecture. Dans la <a href="/review">revue</a>, vous incluez ou excluez avec un motif et ajoutez votre exemplaire ou un PDF en libre accès au corpus. <a href="/citations">Citations</a> montre ce qu’un travail cite et qui le cite. Dans les <a href="/debates">débats</a>, vous notez les positions ; DHRA signale seulement ce qui manque. Les <a href="/audio">enregistrements</a> sont acceptés avec une déclaration de consentement, transcrits sur ce serveur et effaçables en cas de retrait.',
        "tutorial.access_title": 'Modèles et clés personnelles',
        "tutorial.access_body": 'Les modèles de l’institution sont réservés aux membres de l’Université de Berne et aux comptes académiques admis. Sous <a href="/connections">connexions</a>, vous pouvez ajouter votre clé API (si le stockage est configuré) et la choisir comme modèle ; elle n’est jamais choisie d’office. La page du compte permet de se déconnecter partout.',
        "nav.updates": "Actualités",
        "nav.assistant": "Recherche &amp; Enseignement",
        "nav.tutorial": "Prise en main",
        "footer.corpus": "corpus",
        # --- search.html ---------------------------------------------------------
        "search.title": "Recherche de preuves",
        "search.lede": 'Littérale, liée à un repère. Nouveau ici ? <a href="/tutorial">Prise en main &rarr;</a>',
        "search.placeholder": "requête littérale",
        "search.button": "Rechercher",
        "search.variants_note": "Variantes orthographiques également recherchées : {variants}",
        "search.evidence_heading": "Preuves ({n})",
        "search.rationale_prefix": "justification :",
        "search.use_as_evidence": "utiliser comme preuve pour une affirmation &rarr;",
        "search.narrative_badge": "Généré -- non vérifié, non reproductible (voir la documentation)",
        "search.decision_trace": "journal des décisions &rarr;",
        # --- chat.html -------------------------------------------------------------
        "chat.title": "Discussion",
        "chat.lede": "Chaque réponse s'appuie sur une recherche réelle dans le corpus, affichée "
        "au-dessus de la réponse avec son propre repère. Pas de preuve, pas de réponse "
        '&mdash; le modèle ne devine jamais. <a href="/tutorial">Prise en main &rarr;</a>',
        "chat.not_configured": "Aucun backend LLM configuré &mdash; seules les preuves sont affichées, "
        "pas de réponse générée. Définissez <code>DHRA_GLM_BASE_URL</code> / "
        "<code>DHRA_GLM_API_KEY</code> pour activer les réponses.",
        "chat.you": "Vous :",
        "chat.evidence_label": "Preuves :",
        "chat.source_link": "[source]",
        "chat.llm_error_prefix": "Impossible de joindre le backend LLM à l'instant, affichage des preuves uniquement.",
        "chat.check_note": "Contrôle des références par DHRA, pas par le modèle : il montre si chaque référence renvoie à un extrait ci-dessus, non si l’extrait étaye la phrase.",
        "chat.check_unknown": "Références ne correspondant à aucun extrait montré au modèle :",
        "chat.check_uncited": "Phrases sans référence :",
        "chat.cites_nothing": "Cette réponse ne cite aucun extrait ; rien ne peut y être rattaché à une source.",
        "chat.short_claims": "Ces affirmations très courtes sont trop brèves pour être vérifiées par rapport à une source ; considérez-les comme non vérifiées :",
        "chat.role_limited": "Ces phrases reposent uniquement sur des sources qu'un chercheur a enregistrées comme satire, répétition d'un autre rapport, résumé secondaire ou transcription. Ne les considérez pas comme un appui de première main :",
        "chat.search_error": "La recherche a échoué ; rien n'a donc été consulté. Ce n'est pas la même chose que ne rien trouver.",
        "chat.problem_banner": "Attention : cette réponse cite un passage qui n'a pas été montré au modèle, ou met entre guillemets des mots qui ne figurent dans aucun extrait. Ne pas s'y fier sans vérifier les extraits ci-dessus.",
        "chat.show_anyway": "Afficher quand même la réponse",
        "chat.unsourced_badge": "sans source",
        "chat.unsourced_title": "Cette phrase ne cite aucun extrait",
        "chat.check_quotes": "Passages entre guillemets qui ne figurent mot pour mot dans aucun extrait montré au modèle :",
        "chat.generated_badge": "Généré -- fondé uniquement sur les preuves ci-dessus",
        "chat.placeholder": "Posez une question sur votre corpus...",
        "chat.send": "Envoyer",
        # --- ingest.html -----------------------------------------------------------
        "ingest.title": "Ajouter un élément",
        "ingest.description": "Import manuel uniquement (le contrôle de licence/limite de débit de la "
        "section 9.2 s'applique à l'acquisition réelle depuis une archive, pas à un "
        "matériel que vous possédez déjà). Collez du texte ou importez un fichier "
        "&mdash; <code>.pdf</code> utilise <code>pdftotext</code>, "
        "<code>.png/.jpg/.tif</code> utilise l'OCR Tesseract, <code>.xml/.tei</code> "
        "est analysé comme TEI, tout le reste est stocké en texte brut.",
        "ingest.source_id_label": "Identifiant de la source",
        "ingest.access_basis_label": "Base d'accès",
        "ingest.licence_label": "Identifiant de licence (optionnel)",
        "ingest.reference_label": "Référence originale / URL (optionnel)",
        "ingest.paste_label": "Coller le texte",
        "ingest.paste_placeholder": "laisser vide si vous importez un fichier",
        "ingest.file_label": "...ou importer un fichier",
        "ingest.submit": "Ajouter l'élément",
        "models.htr_label": "Modèle de transcription (images)",
        "models.default_engine": "Moteur par défaut (Tesseract)",
        "models.llm_label": "Modèle de langage",
        "models.llm_gone": "Le modèle choisi n'est pas disponible pour vous. Choisissez-en un autre ; rien n'a été envoyé.",
        "models.default_llm": "Modèle par défaut",
        "models.gateway_note": "Les modèles proviennent du registre partagé du laboratoire. Ils s'exécutent via la passerelle de modèles, pas encore configurée.",
        # --- locator.html ------------------------------------------------------------
        "locator.title": "Passage résolu",
        "locator.provenance": "Provenance",
        "locator.source": "source",
        "locator.method": "méthode",
        "locator.retrieved": "récupéré le",
        "locator.access_basis": "base d'accès",
        "locator.licence": "licence",
        "locator.unknown": "(inconnu)",
        "locator.redistributable": "redistribuable",
        "locator.redistributable_unknown": "(inconnu -- inconnu n'est pas une autorisation)",
        "locator.original_reference": "référence originale",
        "locator.representation": "Représentation",
        "locator.kind": "type",
        "locator.producer": "produit par",
        "locator.ocr_quality": "signal de qualité OCR",
        "locator.ocr_quality_note": "(qualité de transcription, pas un jugement épistémique)",
        "locator.annotations": "Annotations",
        "locator.resolved": "résolu",
        "locator.no_annotations": "Aucune annotation pour l'instant.",
        "locator.your_name": "Votre nom",
        "locator.note": "Note",
        "locator.add_annotation": "Ajouter une annotation",
        # --- exclusions.html --------------------------------------------------------
        "exclusions.title": "Exclusions",
        "exclusions.description": "Annotations réversibles, jamais de suppression (I4). Restauration en un clic.",
        "exclusions.col_item": "élément",
        "exclusions.col_actor": "personne",
        "exclusions.col_ts": "horodatage",
        "exclusions.restore": "Restaurer",
        "exclusions.none": "Aucune exclusion active.",
        # --- updates.html -------------------------------------------------------------
        "updates.title": "Veille documentaire",
        "updates.lede": "Les requêtes enregistrées sont relancées à la demande contre l'index "
        "ouvert des travaux d'OpenAlex &mdash; aucun processus en arrière-plan, rien ne "
        '"surveille" entre deux vérifications. Cliquez sur <strong>Vérifier '
        "maintenant</strong> quand vous voulez, ou lancez <code>dhra watch check</code> "
        'depuis votre propre cron pour une véritable périodicité. <a href="/tutorial">Prise en main &rarr;</a>',
        "updates.error_prefix": "Impossible de joindre OpenAlex à l'instant :",
        "updates.queries_heading": "Requêtes de veille",
        "updates.col_query": "requête",
        "updates.col_added_by": "ajoutée par",
        "updates.remove": "Retirer",
        "updates.none_yet": "Aucune requête de veille pour l'instant &mdash; ajoutez-en une ci-dessous.",
        "updates.query_placeholder": "p. ex. manuscrits ottomans",
        "updates.add_query": "Ajouter la requête",
        "updates.check_now": "Vérifier maintenant",
        "updates.new_heading": "Nouveautés ({n})",
        "updates.no_authors": "(aucun auteur indiqué)",
        "updates.open_link": "ouvrir &rarr;",
        "updates.found_prefix": "trouvé le",
        "updates.dismiss": "Ignorer",
        "updates.no_new": "Aucun nouveau résultat depuis la dernière vérification.",
        "updates.dismissed_heading": "Ignorés ({n})",
        "updates.restore": "Restaurer",
        # --- aggregate.html ------------------------------------------------------------
        "aggregate.bias_title": "Rapport de biais",
        "aggregate.bias_description": "Affiché avant tout résultat agrégé, sans qu'on le demande (section 12) "
        "&mdash; {n} éléments dans le corpus actif.",
        "aggregate.no_warnings": "Ce rapport ne soulève aucune alerte.",
        "aggregate.title": "Agrégation : éléments par source",
        "aggregate.col_source": "source",
        "aggregate.col_items": "éléments",
        "aggregate.col_drilldown": "détail",
        # --- claims.html -----------------------------------------------------------------
        "claims.title": "Affirmations",
        "claims.new_link": "+ évaluer une nouvelle affirmation",
        "claims.col_status": "statut",
        "claims.col_claim": "affirmation",
        "claims.none": "Aucune affirmation évaluée pour l'instant.",
        # --- claim_new.html --------------------------------------------------------------
        "claim_new.title": "Évaluer une affirmation",
        "claim_new.description": "Le statut est attribué par du code déterministe à partir des preuves "
        "listées ici &mdash; jamais par le modèle, jamais sous forme de nombre "
        "(section 10). Un repère par ligne : <code>item_id,rep_id,start,end</code>.",
        "claim_new.claim_id_label": "Identifiant de l'affirmation",
        "claim_new.claim_text_label": "Texte de l'affirmation",
        "claim_new.actor_label": "Personne",
        "claim_new.supporting_label": "Repères à l'appui",
        "claim_new.contradicting_label": "Repères contradictoires",
        "claim_new.negating_label": "Repères infirmatifs (la source affirme positivement la non-occurrence)",
        "claim_new.independence_label": "Exécuter d'abord le moteur d'indépendance sur les repères à l'appui (les passages contradictoires sont conservés ; E2 exige en plus vos motifs d'indépendance consignés)",
        "claim_new.removal_label": "Motif, si vous omettez des passages contradictoires ou infirmants enregistrés auparavant pour cette affirmation",
        "claim_new.submit": "Évaluer",
        # --- claim_detail.html -----------------------------------------------------------
        "claim_detail.hover_note": "(survolez pour voir la signification &mdash; jamais affiché sous forme de nombre)",
        "claim_detail.supporting": "À l'appui",
        "claim_detail.contradicting": "Contradictoire",
        "claim_detail.negating": "Infirmatif",
        "claim_detail.strip_status": "Statut",
        "claim_detail.strip_independence": "Indépendance",
        "claim_detail.independence_recorded": "Motifs consignés",
        "claim_detail.independence_none": "Non démontrée",
        "claim_detail.supports": "Appuie",
        "claim_detail.contradicts": "Contredit",
        "claim_detail.negates": "Infirme",
        "claim_detail.about_status": "À propos de ce statut",
        "claim_detail.history": "Historique",
        "claim_detail.clusters": "Sources de même filiation",
        "claim_detail.clusters_help": "Chaque groupe compte pour un seul témoin. Choisissez la source qui le représente ; les autres sont alors exclues et peuvent être rétablies.",
        "claim_detail.cluster_choose": "Prendre la source choisie comme représentante",
        "claim_detail.cluster_confirmed": "Les autres membres de ce groupe ont été exclus.",
        "claim_detail.independence": "Motifs d'indépendance",
        "claim_detail.independence_help": "Peu de texte commun ne prouve pas l'indépendance : une traduction ou une paraphrase se présente de la même façon. Les sources ne comptent comme témoins distincts (E2) qu'avec vos motifs consignés. Une filiation commune détectée n'est pas annulée.",
        "claim_detail.grounds": "Pourquoi ces sources ne dépendent pas les unes des autres",
        "claim_detail.judgements": "Jugements d’indépendance à l’appui de ce statut",
        "claim_detail.withdraw": "Retirer le jugement",
        "claim_detail.withdraw_reason": "Pourquoi le retirer ?",
        "claim_detail.old_rule": "Aucun jugement d’indépendance consigné n’appuie cette corroboration (E2), par exemple parce qu’elle a été évaluée selon une règle antérieure. Traitez-la comme non confirmée et réévaluez ; vérifiez aussi qu’aucun passage contradictoire n’a été omis.",
        "claims.reassess_flag": "à réévaluer",
        "candidates.title": "Candidats par le sens",
        "candidates.lede": "Paires pouvant être des traductions ou des paraphrases l’une de l’autre. Un candidat est une question, jamais un verdict.",
        "candidates.none": "Aucune paire n’est assez proche. Cela ne démontre pas l’indépendance.",
        "candidates.button": "Chercher traductions et paraphrases",
        "candidates.unavailable": "Aucun modèle de plongement ne vous est disponible.",
        "nav.integrity": "Révision et classement",
        "integrity.title": "Révision, classement et enseignement",
        "integrity.lede": "Ce qui doit être revu, la sensibilité de chaque source et des supports d’enseignement qui conservent le statut de chaque affirmation.",
        "integrity.review": "À revoir",
        "integrity.none": "Rien n’est signalé.",
        "integrity.checked": "Qu’avez-vous vérifié ?",
        "integrity.resolve": "Marquer comme revu",
        "integrity.labels": "Classement des sources",
        "integrity.labels_help": "Une source classée n’est envoyée qu’aux modèles autorisés pour sa catégorie. Les sources restreintes ou sous protocole communautaire sont exclues des exports et des vues d’ensemble sans déverrouillage motivé. Les sources non classées ne sont pas restreintes.",
        "integrity.source": "Identifiant de la source ou de la transcription",
        "integrity.label": "Catégorie",
        "integrity.justification": "Justification",
        "integrity.save": "Consigner",
        "integrity.unlock": "Déverrouiller",
        "integrity.lock": "Reverrouiller",
        "integrity.infer": "Inférence à partir de prémisses énoncées (E3)",
        "integrity.infer_help": "Elle n’est jamais plus forte que sa prémisse la plus faible ; une chaîne de plus de trois étapes est refusée.",
        "integrity.claim_id": "Identifiant de la nouvelle affirmation",
        "integrity.claim_text": "Formulation",
        "integrity.premises": "Identifiants des prémisses, un par ligne",
        "integrity.premises_head": "Prémisses",
        "integrity.teach": "Supports à partir d’affirmations évaluées",
        "integrity.teach_help": "Une affirmation par ligne : identifiant | votre formulation (facultatif) | ce qu’une simplification omet (facultatif). Une formulation affirmant la certitude est refusée pour les affirmations contestées, à témoin unique, non étayées ou hors corpus.",
        "integrity.deck_title": "Titre",
        "integrity.statements": "Affirmations",
        "integrity.format": "Format",
        "integrity.build": "Générer",
        "integrity.metrics": "Mesures consignées mais non optimisées",
        "integrity.metrics_help": "Plus rapide ou plus long n’est pas mieux ici.",
        "integrity.metrics_warning": "Les réponses arrivent plus vite alors que moins de complications apparaissent. À examiner comme une régression.",
        "integrity.m_began": "Séance",
        "integrity.m_length": "Durée (s)",
        "integrity.m_first": "Première réponse (s)",
        "integrity.m_docs": "Documents",
        "integrity.m_complications": "Complications",
        "claim_new.about_literature": "Cette affirmation porte sur la littérature savante, non sur le passé (autorise notices et résumés comme passages).",
        "student.place": "Le texte étudiant est traité par",
        "student.retention": "Le retour est supprimé après ce nombre de jours :",
        "student.not_here": "Le retour sur grille n’est disponible que dans votre espace personnel avec un modèle de l’institution ou local. Rien n’est envoyé ailleurs.",
        "student.notice": "Modèle d’information aux étudiants",
        "tutorial.integrity_body": "signale les affirmations et diapositives touchées par un changement du corpus, classe les sources sensibles, consigne les inférences avec leurs prémisses et produit des diapositives affichant le statut. Terminal : dhra review, dhra label, dhra claims infer, dhra teach.",
        "claim_detail.independence_submit": "Consigner et réévaluer",
        "claim_detail.col_status": "statut",
        "claim_detail.col_note": "note",
        "claim_detail.reassess": "+ réévaluer avec de nouvelles preuves",
        # --- trace.html ------------------------------------------------------------------
        "trace.title": "Journal des décisions",
        "trace.filter_placeholder": "identifiant de tâche (vide = tout)",
        "trace.filter_button": "Filtrer",
        "trace.level1": "Niveau 1 &mdash; résumé",
        "trace.event_count": "{n} événement(s)",
        "trace.for_task": "pour la tâche",
        "trace.col_type": "type",
        "trace.col_count": "nombre",
        "trace.level2": "Niveau 2 &mdash; décisions",
        "trace.level2_desc": "Chaque jugement discrétionnaire : exclusions, restaurations, évaluations d'affirmations, approbations.",
        "trace.col_seq": "n°",
        "trace.col_ts": "horodatage",
        "trace.none_pick_task": "Aucun &mdash; choisissez une tâche pour voir les niveaux 2/3.",
        "trace.none": "Aucun.",
        "trace.level3": "Niveau 3 &mdash; données brutes",
        # --- assistant.html ----------------------------------------------------------------
        "assistant.title": "Assistant de recherche &amp; d'enseignement",
        "assistant.lede": "Le modèle ne fait jamais que proposer &mdash; chaque résultat ci-dessous est "
        "un brouillon à relire, jamais appliqué automatiquement. "
        '<a href="/tutorial">Ce qui est fondé ou non &rarr;</a>',
        "assistant.not_configured": "Aucun backend LLM configuré. Définissez <code>DHRA_GLM_BASE_URL</code> et "
        '<code>DHRA_GLM_API_KEY</code> (voir <a href="/tutorial">Prise en main</a>) '
        "avant d'utiliser quoi que ce soit sur cette page.",
        "assistant.research_heading": "Recherche",
        "assistant.suggest_title": "Suggérer des questions de recherche",
        "assistant.suggest_desc": "Recherche le sujet dans votre corpus, ne montre au modèle que des extraits réels correspondants.",
        "assistant.topic_label": "Sujet / requête",
        "assistant.your_name_label": "Votre nom",
        "assistant.suggest_button": "Suggérer",
        "assistant.disconfirm_title": "Recherche de réfutation",
        "assistant.disconfirm_desc": "Le modèle propose des formulations de recherche orientées réfutation pour une affirmation ; la recherche réelle dans le corpus exécute chacune d'elles pour de vrai.",
        "assistant.claim_text_label": "Affirmation à tenter de réfuter",
        "assistant.disconfirm_button": "Rechercher une réfutation",
        "assistant.review_title": "Confronter un article à votre corpus",
        "assistant.review_desc": "Extrait des affirmations candidates (proposition), trouve pour chacune de vraies preuves du corpus. N'attribue jamais de statut.",
        "assistant.paper_text_label": "Texte de l'article",
        "assistant.review_button": "Confronter",
        "assistant.teaching_heading": "Enseignement",
        "assistant.exam_title": "Rédiger des questions d'examen",
        "assistant.course_material_label": "Matériel de cours",
        "assistant.n_questions_label": "Nombre de questions",
        "assistant.draft_button": "Rédiger",
        "assistant.rubric_title": "Première lecture selon une grille",
        "assistant.rubric_desc": "Jamais une note &mdash; signale des points à examiner au regard de votre grille.",
        "assistant.rubric_label": "Grille d'évaluation",
        "assistant.student_submission_label": "Copie de l'étudiant",
        "assistant.read_button": "Lire",
        "assistant.reading_list_title": "Liste de lecture / syllabus",
        "assistant.reading_list_desc": "Deux parties : de vrais extraits de votre propre corpus, et des suggestions "
        "<strong>non vérifiées</strong> clairement séparées (chapitres de livres, "
        "articles) issues des connaissances du modèle &mdash; à vérifier une par une avant de les ajouter à un syllabus.",
        "assistant.reading_list_websearch_on": "La recherche web est configurée : les lectures secondaires s'appuient sur de vrais résultats récupérés plutôt que sur les connaissances du modèle.",
        "assistant.reading_list_websearch_off": "Aucun backend de recherche web configuré (<code>DHRA_SEARXNG_URL</code>) &mdash; les lectures secondaires proviennent toujours des connaissances du modèle, non vérifiées.",
        "assistant.course_topic_label": "Sujet du cours",
        "assistant.reading_list_button": "Rédiger la liste de lecture",
        # --- tutorial.html ------------------------------------------------------------------
        "tutorial.title": "Prise en main",
        "tutorial.lede": "DHRA garde chaque affirmation traçable jusqu'à une source, et vous le "
        "signale quand ce n'est pas possible. Tout ce qui suit fonctionne de la même "
        "manière que vous naviguiez sur cette page ou tapiez des commandes "
        "<code>dhra</code> dans un terminal &mdash; utilisez ce qui convient sur le moment.",
        "tutorial.step1_heading": "1. Ajouter quelque chose au corpus",
        "tutorial.step1_body": '<a href="/ingest">Ajouter un élément &rarr;</a> &mdash; collez du texte, ou '
        "importez un fichier <code>.pdf</code>/<code>.png</code>/<code>.jpg</code>/"
        "<code>.tif</code>/<code>.xml</code>. Les PDF sont lus avec <code>pdftotext</code>, "
        "les images avec une véritable OCR Tesseract &mdash; pas simulée. Vous arriverez "
        "sur la page du nouvel élément une fois importé.",
        "tutorial.terminal_equivalent": "Équivalent en terminal :",
        "tutorial.step2_heading": "2. Le rechercher",
        "tutorial.step2_body": '<a href="/evidence">Recherche &rarr;</a> est une recherche plein texte littérale, '
        "insensible à la casse. Un résultat montre exactement d'où il vient (un repère "
        "que vous pouvez cliquer pour voir la source complète et sa provenance) et "
        "pourquoi il correspond. Une absence de résultat vous dit combien du corpus a "
        "réellement été fouillé et sa lisibilité &mdash; jamais simplement « introuvable ».",
        "tutorial.step3_heading": "3. Évaluer une affirmation",
        "tutorial.step3_body": "Vous avez trouvé une preuve pour quelque chose ? Cliquez sur "
        "<em>utiliser comme preuve pour une affirmation</em> à côté de n'importe quel "
        'résultat, ou allez directement sur <a href="/claims">Affirmations &rarr;</a>. '
        "Plusieurs sources ne comptent comme témoins indépendants que si vous consignez pourquoi "
        "sur la page de l'affirmation : une traduction n'est pas un second témoin. "
        "Vous pouvez y retirer un tel jugement à tout moment. "
        "Vous rédigez l'affirmation dans vos propres mots et listez les repères qui "
        "l'appuient (ou la contredisent, ou l'infirment) &mdash; c'est le code de DHRA "
        "lui-même qui décide du statut à partir de cette liste, jamais un modèle, jamais un nombre :",
        "tutorial.status_attested": "attestée",
        "tutorial.status_single_witness": "témoin unique",
        "tutorial.status_contested": "contestée",
        "tutorial.status_unsupported": "non étayée",
        "tutorial.step3_hover_note": "Survolez n'importe quel code de statut dans l'application pour en voir la "
        "signification &mdash; cette infobulle est le seul endroit où vit la signification d'un statut.",
        "tutorial.step4_heading": "4. Vérifier les biais du corpus",
        "tutorial.step4_body": '<a href="/aggregate">Agrégation &rarr;</a> montre toujours d\'abord un rapport '
        "de biais &mdash; concentration des sources, couverture temporelle inégale, "
        "langues attendues mais jamais présentes, acquisitions échouées &mdash; avant "
        "toute ventilation du corpus lui-même. Ce n'est pas à vous d'y penser.",
        "tutorial.step5_heading": "5. Exclure, ne pas supprimer",
        "tutorial.step5_body": "Mauvaise OCR, mauvaise période, hors sujet &mdash; exclure un élément le "
        "retire de la recherche et des agrégations, mais l'élément lui-même n'est "
        'jamais supprimé. <a href="/exclusions">Exclusions &rarr;</a> les liste toutes, '
        "groupées par motif, restaurables en un clic.",
        "tutorial.step6_heading": "6. Suivre les nouvelles publications",
        "tutorial.step6_body": 'Enregistrez une requête par mots-clés, et <a href="/updates">Actualités &rarr;</a> '
        "la vérifie à la demande contre l'index ouvert des travaux d'OpenAlex &mdash; "
        "aucun processus en arrière-plan, rien ne surveille entre deux vérifications. Les "
        "nouveaux résultats affichent titre, auteurs, date et un lien ; ignorez ceux "
        "dont vous n'avez pas besoin, restaurez-les si vous changez d'avis.",
        "tutorial.step7_heading": "7. Voir exactement ce qui s'est passé",
        "tutorial.step7_body": '<a href="/trace">Journal &rarr;</a> est la piste d\'audit : chaque recherche, '
        "chaque exclusion, chaque évaluation d'affirmation, comme un événement horodaté. "
        "Rien dans cette application ne modifie l'état du corpus en dehors de ce journal.",
        "tutorial.terminal_heading": "Travailler depuis un terminal ou un script",
        "tutorial.terminal_body": "Chaque commande ci-dessus est réelle, scriptable, et s'adresse au même "
        "répertoire de stockage que cette page &mdash; pointez <code>--store</code> "
        "(ou la variable d'environnement <code>DHRA_STORE_DIR</code>) vers celui-ci :",
        "tutorial.terminal_mcp_note": "Un agent connecté via MCP (p. ex. Claude Code/Desktop) peut aussi "
        "piloter DHRA directement &mdash; voir <code>dhra.mcp_server</code> dans le dépôt.",
        "tutorial.download_heading": "Obtenir votre propre copie",
        "tutorial.download_body": "Ce site est une démo partagée &mdash; ses données sont réinitialisées à "
        "chaque redémarrage et ne sont pas privées. Pour un corpus persistant et privé, "
        "exécutez DHRA sur votre propre machine : "
        '<a href="https://github.com/Kutlu24/dhra/releases">téléchargez une copie prête à '
        "l'emploi</a> (aucun terminal requis), ou "
        '<a href="https://github.com/Kutlu24/dhra">clonez le code source</a> et suivez les '
        "instructions d'installation du README.",
        # --- status meanings (E1-E8 tooltips) ------------------------------------------------
        "status.attested": "E1 -- explicitement énoncé dans une source du corpus.",
        "status.corroborated": "E2 -- attesté dans &gt;=2 sources ayant passé un contrôle d'indépendance.",
        "status.inferred": "E3 -- découle de E1/E2 par une chaîne explicite.",
        "status.contested": "E4 -- les sources du corpus se contredisent.",
        "status.single_witness": "E5 -- une seule source, fiabilité non établie.",
        "status.unsupported": "E6 -- introuvable ; portée de la recherche indiquée. N'est pas une preuve de non-occurrence.",
        "status.negative": "E7 -- une source affirme positivement la non-occurrence.",
        "status.out_of_scope": "E8 -- ce corpus ne peut en principe pas traiter cette affirmation.",
        # --- status short labels (status_badge macro) -----------------------------------
        "status_label.attested": "Attesté",
        "status_label.corroborated": "Corroboré",
        "status_label.inferred": "Déduit",
        "status_label.contested": "Contesté",
        "status_label.single_witness": "Témoin unique",
        "status_label.unsupported": "Non étayé",
        "status_label.negative": "Négatif",
        "status_label.out_of_scope": "Hors champ",
        # --- v2 nav (base.html) -----------------------------------------------------------
        "nav.section_research": "Recherche",
        "nav.section_sources": "Sources",
        "nav.section_audit": "Audit",
        "nav.section_teaching": "Enseignement",
        "nav.overview": "Aperçu",
        "nav.evidence": "Preuves",
        "nav.research_assistant": "Assistant de recherche",
        "nav.analysis": "Analyse",
        "nav.corpus": "Corpus",
        "nav.add_sources": "Ajouter des sources",
        "nav.help": "Aide",
        "nav.section_ecosystem": "Autres outils",
        "nav.interpreter": "Interprète simultané",
        "nav.compliance_assistant": "Assistant de conformité DSG et DSA",
        # --- footer (base.html) and legal pages (privacy.html / terms.html) ---------------
        "footer.about": "À propos",
        "footer.privacy": "Confidentialité",
        "footer.terms": "Conditions",
        "footer.contact": "Contact",
        "footer.copyright": "&copy; 2026 DHRA &mdash; Digital Humanities Research Assistant. Tous droits réservés.",
        "footer.operator": "Maintenu par le projet DHRA. Un outil non lucratif et orienté recherche pour une recherche fondée sur des preuves dans les humanités numériques.",
        "legal.title": "Politique de confidentialité",
        "legal.updated": "Dernière mise à jour",
        "legal.overview_h": "Aperçu",
        "legal.overview_p": "DHRA (Digital Humanities Research Assistant \u2014 l'application web de ce site) est un outil de recherche fondé sur des preuves pour les humanités numériques. Cette politique explique ce que ce site traite et pourquoi.",
        "legal.sources_h": "Ce que nous traitons",
        "legal.sources_p": "Dans le déploiement de démonstration public, aucun compte n'est requis et aucune donnée personnelle n'est collectée pour utiliser le site : les sources téléversées, les recherches, les affirmations et les journaux d'audit sont traités en mémoire/côté serveur pour la durée de la session et sont réinitialisés au redémarrage. Le cookie de session (dhra_lang) ne conserve que votre langue choisie.",
        "legal.accounts_h": "Comptes",
        "legal.accounts_p": "Les déploiements avec comptes activés peuvent stocker un nom d'utilisateur ou une adresse e-mail, un hachage de mot de passe, l'identifiant d'une connexion associée via Google, Apple ou SWITCH edu-ID, ainsi que des données de recherche par compte. Lorsque vous vous connectez via l'un de ces fournisseurs, celui-ci apprend que vous utilisez ce service. Les données de compte ne sont jamais vendues ni utilisées à des fins de marketing. La page du compte permet de supprimer des sources isolées ou le compte entier avec toutes ses données ; les copies de sauvegarde de l'exploitant expirent plus tard.",
        'auth.with_email': "S'inscrire avec n'importe quelle adresse e-mail",
        'auth.email_label': 'Adresse e-mail',
        'auth.send_link': "M'envoyer un lien",
        'auth.email_or_username': "Adresse e-mail ou nom d'utilisateur",
        'auth.continue_with': 'Continuer avec {provider}',
        'auth.choose_password': 'Choisir un mot de passe',
        'auth.save_password': 'Enregistrer le mot de passe et se connecter',
        'auth.forgot_title': 'Mot de passe oublié ?',
        'auth.forgot_lede': 'Saisissez votre adresse : nous vous enverrons un lien pour choisir un nouveau mot de passe.',
        'auth.link_sent': 'Si cette adresse peut recevoir nos messages, un lien est en route. Vérifiez votre boîte de réception et le dossier indésirable.',
        'auth.bad_email': "Cette adresse e-mail n'est pas valide.",
        'auth.too_many': 'Trop de tentatives. Veuillez réessayer plus tard.',
        'auth.link_invalid': "Ce lien n'est pas valide, a expiré ou a déjà été utilisé. Veuillez en demander un nouveau.",
        'auth.provider_failed': 'La connexion avec {provider} a échoué. Veuillez réessayer.',
        'auth.signup_closed': 'Les inscriptions sont fermées sur cette installation.',
        'auth.email_taken': 'Un compte existe déjà pour cette adresse e-mail. Connectez-vous comme auparavant, puis associez {provider} sur la page du compte.',
        'mail.signup_subject': 'DHRA : confirmez votre adresse e-mail',
        'mail.signup_body': "Quelqu'un, probablement vous, souhaite créer un compte DHRA pour cette adresse. Ouvrez ce lien dans les 24 heures pour choisir un mot de passe. Si ce n'était pas vous, ignorez ce message : rien n'a été créé.",
        'mail.reset_subject': 'DHRA : choisissez un nouveau mot de passe',
        'mail.reset_body': "Quelqu'un, probablement vous, a demandé un lien vers votre compte DHRA. Ouvrez-le dans l'heure pour choisir un nouveau mot de passe. Si ce n'était pas vous, ignorez ce message : rien n'a changé.",
        'account.title': 'Mon compte',
        "account.sign_out_everywhere": "Se déconnecter partout",
        "account.sign_out_everywhere_help": "Met fin à toutes les sessions de ce compte, sur tous les appareils. À utiliser en cas d’appareil perdu ou d’ordinateur partagé.",
        'account.sign_in_methods': 'Méthodes de connexion',
        'account.connected': 'associé',
        'account.connect': 'associer',
        'account.sources_title': 'Mes sources',
        'account.sources_lede': "Supprimer une source efface son fichier, son texte, les notes qui s'y rapportent et toute affirmation qui la cite. Cette action est irréversible.",
        'account.col_added': 'Ajoutée le',
        'account.col_size': 'Taille',
        'account.col_claims': 'Affirmations qui la citent',
        'account.confirm_delete': 'supprimer définitivement',
        'account.delete': 'Supprimer',
        'account.confirm_missing': 'Veuillez cocher la case pour confirmer.',
        'account.source_deleted': 'La source a été supprimée.',
        'account.drafts_title': "Brouillons rédigés par l'IA ({n})",
        'account.drafts_lede': "Les brouillons peuvent citer vos sources sans les nommer ; de telles citations peuvent subsister après la suppression d'une source. Vous pouvez supprimer ici tous les brouillons.",
        'account.delete_drafts': 'Supprimer tous les brouillons',
        'account.drafts_deleted': 'Tous les brouillons ont été supprimés.',
        'account.delete_title': 'Supprimer mon compte',
        'account.delete_lede': "Supprime votre compte et votre espace personnel. Les contributions aux projets partagés peuvent y rester et nécessitent un examen distinct. Les sauvegardes de l'exploitant expirent plus tard.",
        'account.type_name': 'Pour confirmer, saisissez {name}',
        'account.delete_button': 'Supprimer mon compte et toutes les données',
        'account.name_mismatch': 'Le nom saisi ne correspond pas.',
        'account.wrong_password': 'Mot de passe incorrect.',
        'account.sign_in_again': 'Par sécurité, déconnectez-vous, reconnectez-vous puis supprimez le compte dans les 15 minutes.',
        'account.deleted': 'Votre compte et votre espace personnel ont été supprimés. Les contributions aux projets partagés nécessitent un examen distinct.',
        'limit.llm_hour': 'Vous avez atteint la limite de {n} requêtes au modèle par heure. Veuillez réessayer plus tard.',
        'limit.llm_day': 'Vous avez atteint la limite quotidienne de {n} requêtes au modèle. Elle est réinitialisée à minuit UTC.',
        'limit.total': 'Cette installation a atteint la limite globale du jour ({n}). Veuillez réessayer demain.',
        'limit.input_too_long': 'Ce texte est trop long pour une seule requête au modèle (limite {n} caractères).',
        'limit.model_tokens': "Le budget quotidien estimé en jetons du modèle ({n}) est épuisé. Réessayez demain.",
        'limit.project_tokens': "Le budget estimé en jetons du modèle pour ce projet ({n}) est épuisé aujourd’hui.",
        'limit.speech': "Vous avez atteint la limite quotidienne de {n} requêtes d'interprétation.",
        'limit.checks': 'Vous avez atteint la limite quotidienne de {n} vérifications.',
        'limit.storage': 'Votre espace pour les fichiers ({n} Mo) est plein. Supprimez des sources sur la page du compte.',
        'limit.text': "Votre espace pour le texte et l'historique ({n} Mo) est plein. Supprimez des sources ou des brouillons sur la page du compte.",
        'limit.sources': 'Vous avez atteint la limite de {n} sources. Supprimez-en sur la page du compte.',
        'limit.disk': "L'espace disque du serveur s'épuise (moins de {n} Mo libres) ; rien ne peut être ajouté. Veuillez prévenir l'exploitant.",
        'auth.signup_limit': "Aucun nouveau compte ne peut plus être créé aujourd'hui. Veuillez réessayer demain.",
        'auth.not_member': "L'accès est réservé aux membres actuels de : {allowed}. Votre edu-ID n'indique pas une telle affiliation. Associez votre compte universitaire dans votre profil edu-ID ou contactez l'exploitant de ce site.",
        'account.usage_title': 'Mon utilisation',
        'account.usage_models': "Requêtes au modèle aujourd'hui",
        'account.usage_speech': "Requêtes d'interprétation aujourd'hui",
        'account.usage_files': 'Fichiers (Mo)',
        'account.usage_text': 'Texte et historique (Mo)',
        'account.usage_sources': 'Sources',
        'account.continue_to': 'Continuer vers {provider}',
        'account.connected_now': 'La méthode de connexion a été associée.',
        'mail.linked_subject': 'DHRA : une méthode de connexion a été ajoutée à votre compte',
        'mail.linked_body': "La connexion via {provider} vient d'être associée à votre compte DHRA. Si ce n'était pas vous, dissociez-la sur la page du compte, choisissez un nouveau mot de passe et contactez l'exploitant de ce site.",
        'account.disconnect': 'dissocier',
        'account.disconnected_now': 'La méthode de connexion a été retirée. Les autres appareils ont été déconnectés.',
        "legal.llm_h": "Fonctionnalités IA",
        "legal.llm_p": "Les fonctions de chat, d'assistant de recherche et d'enseignement sont facultatives : si un backend LLM est configuré, les requêtes et les extraits de sources peuvent lui être envoyés uniquement pour produire la réponse générée. Rien n'est utilisé pour entraîner des modèles tiers, sauf si les conditions de ce fournisseur le prévoient.",
        "legal.rights_h": "Vos droits",
        "legal.rights_p": "En vertu du RGPD / de la LPD suisse (DSG) et de la DSA, vous pouvez demander à tout moment l'accès, la rectification ou la suppression de vos données et retirer votre consentement \u2014 écrivez aux responsables à l'adresse indiquée sur cette page.",
        "legal.contact_h": "Contact",
        "legal.contact_p": "Questions sur cette politique : écrivez au projet DHRA via la page de contact de ce site, ou ouvrez un problème dans le dépôt public (github.com/Kutlu24/dhra).",
        "legal.terms_title": "Conditions d'utilisation",
        "legal.terms_updated": "Dernière mise à jour",
        "legal.terms_overview_h": "Objet",
        "legal.terms_overview_p": "DHRA est fourni comme outil de recherche pour les humanités numériques. Il est offert tel quel, gratuitement, à des fins éducatives et de recherche légitimes.",
        "legal.terms_use_h": "Utilisation acceptable",
        "legal.terms_use_p": "Vous acceptez d'utiliser l'outil de manière légale : respecter le droit d'auteur lors du téléversement de sources, ne pas tenter de perturber le service et ne pas l'utiliser pour générer ou diffuser de la désinformation.",
        "legal.terms_data_h": "Vos données",
        "legal.terms_data_p": "Vous conservez la propriété des documents que vous téléversez (sur votre propre machine dans les installations autonomes) ainsi que des affirmations et analyses que vous créez. Nous ne revendiquons aucune propriété sur vos résultats de recherche.",
        "legal.terms_liability_h": "Limitation de responsabilité",
        "legal.terms_liability_p": "L'outil est fourni sans garantie. Les sorties automatisées (réponses générées par IA, évaluations, listes de lecture) ne sont que des suggestions et ne remplacent jamais votre propre vérification des sources primaires.",
        "legal.terms_contact_h": "Contact",
        "legal.terms_contact_p": "Questions sur ces conditions : écrivez au projet DHRA via la page de contact de ce site.",
        # --- macros/cards.html (evidence_card) ---------------------------------------------
        "evidence.open_source": "Ouvrir la source &rarr;",
        # --- dashboard.html (new homepage, was search.html's empty state) -----------------
        "dashboard.h1": "Recherche fondée sur des preuves pour les humanités numériques",
        "dashboard.lede": "Recherchez dans vos sources, retracez chaque affirmation jusqu'à sa source et remettez en question vos propres conclusions.",
        "dashboard.hero_note": "Les preuves avant le récit : ajoutez une source, trouvez le passage exact, construisez une affirmation traçable, auditez avant de faire confiance.",
        "dashboard.hero_step1": "Ajouter une source",
        "dashboard.hero_step2": "Trouver le passage",
        "dashboard.hero_step3": "Construire une affirmation",
        "dashboard.hero_step4": "Auditer",
        "dashboard.search_placeholder": "Que recherchez-vous ?",
        "dashboard.search_button": "Démarrer la recherche",
        "dashboard.stat_sources": "Sources",
        "dashboard.stat_claims": "Affirmations",
        "dashboard.stat_contested": "Contestées",
        "dashboard.how_it_works_heading": "Comment ça marche",
        "dashboard.step1_heading": "Ajouter des sources",
        "dashboard.step1_body": "Téléversez un PDF, une image scannée, un fichier TEI/XML, ou collez du texte directement.",
        "dashboard.step2_heading": "Trouver des preuves",
        "dashboard.step2_body": "La recherche littérale, liée à un repère précis, trouve le passage exact, jamais un résumé.",
        "dashboard.step3_heading": "Construire des affirmations",
        "dashboard.step3_body": "Rédigez votre affirmation, reliez les preuves qui la soutiennent ou la contredisent.",
        "dashboard.step4_heading": "Auditer votre recherche",
        "dashboard.step4_body": "Vérifiez la concentration des sources, la couverture temporelle et les lacunes avant de faire confiance à une conclusion.",
        "dashboard.recent_heading": "Récent",
        "dashboard.recent_none": "Rien pour l'instant &mdash; essayez une recherche ou ajoutez votre première source.",
        "dashboard.first_visit_cta": '<a href="/start">Nouveau ici ? La visite de 60 secondes &rarr;</a>',
        # --- start.html (onboarding wizard) -------------------------------------------------
        "start.title": "Démarrer un projet de recherche",
        "start.step1_heading": "Que recherchez-vous ?",
        "start.step1_placeholder": "p. ex. histoire urbaine ottomane",
        "start.continue": "Continuer &rarr;",
        "start.step2_heading": "Ajoutez vos sources",
        "start.step2_body": "Téléversez ce que vous avez, ou explorez avec ce qui se trouve déjà dans ce corpus.",
        "start.step2_add": "Ajouter des sources &rarr;",
        "start.step2_skip": "Passer pour l'instant &rarr;",
        "start.step3_heading": "Que souhaitez-vous faire ?",
        "start.step3_evidence": "Trouver des preuves",
        "start.step3_claim": "Tester une affirmation",
        "start.step3_paper": "Examiner un article",
        "start.step4_heading": "Prêt",
        "start.step4_body": "Votre espace de recherche est prêt.",
        "start.step4_cta_evidence": "Commencer l'exploration &rarr;",
        "start.step4_cta_claims": "Évaluer une affirmation &rarr;",
        # --- sources.html (corpus browse, new) ----------------------------------------------
        "sources.title": "Corpus",
        "sources.lede": "Chaque source active de ce corpus, regroupée par provenance.",
        "sources.col_source": "source",
        "sources.col_items": "objets",
        "sources.col_items_list": "objets",
        "sources.none": "Aucune source pour l'instant.",
        # --- claim_detail.html additions ---------------------------------------------------
        "claim_detail.view_provenance": "Voir le graphe de preuves &rarr;",
        # --- macros/graph.html ---------------------------------------------------------------
        "graph.none": "Aucun.",
        # --- trace.html / audit trail --------------------------------------------------------
        "trace.audit_heading": "Journal d'audit de recherche",
        "trace.audit_none": "Aucune activité enregistrée pour l'instant.",
        "trace.export": "Exporter le journal d'audit",
        "trace.decisions_toggle": "Journal des décisions",
        "trace.raw_toggle": "Journal brut des événements",
        # --- aggregate.html (Corpus Analysis redesign) ---------------------------------------
        "aggregate.no_warnings_heading": "&#10003; Aucun avertissement au niveau du corpus détecté",
        "aggregate.no_warnings_body": "Nous avons vérifié la concentration des sources, la couverture temporelle, la couverture linguistique et les échecs d'acquisition.",
        "aggregate.limitations_detected": "{n} limitation(s) détectée(s)",
        "aggregate.source_concentration_heading": "Concentration des sources",
        "aggregate.date_coverage_heading": "Couverture temporelle",
        "aggregate.language_heading": "Langue",
        "aggregate.gap_detected": "Lacune détectée",
        # --- exclusions.html (5-bucket regroup) ----------------------------------------------
        "exclusions.group_duplicate": "Doublon",
        "exclusions.group_low_quality": "Qualité insuffisante",
        "exclusions.group_outside_scope": "Hors du champ de recherche",
        "exclusions.group_acquisition_problem": "Problème d'acquisition",
        "exclusions.group_other": "Autre",
        "exclusions.remain_auditable": "Les sources exclues restent vérifiables.",
        "exclusions.view_history": "Voir l'historique des exclusions &rarr;",
        "exclusions.col_reason": "motif",
        # --- assistant.html / teaching.html (Research/Teaching split) -----------------------
        "assistant.title_v2": "Assistant de recherche",
        "presentation.title": "Présentation",
        "presentation.lede": "Crée une présentation (.pptx) à partir de votre corpus dans une autre langue. Les diapositives ne reposent que sur les extraits trouvés ; les dernières les listent textuellement avec leurs localisateurs.",
        "presentation.topic": "Sujet",
        "presentation.lang": "Langue de la présentation",
        "presentation.n": "Diapositives de contenu",
        "presentation.button": "Créer le .pptx",
        "teaching.title": "Enseignement",
        "teaching.lede": "Le modèle ne fait que proposer &mdash; chaque résultat ci-dessous est un brouillon à examiner, jamais appliqué automatiquement.",
        # --- demo banner (visual redesign, copy stays operator-controlled) ------------------
        "demo_banner.label": "Environnement de démonstration",
        # --- chat.html action buttons ----------------------------------------------------------
        "chat.action_find_supporting": "Trouver des preuves à l'appui",
        "chat.action_find_contradicting": "Trouver des preuves contradictoires",
        "chat.action_compare_sources": "Comparer les sources",
        "chat.action_identify_gaps": "Identifier les lacunes",
        # --- content pages (how-it-works / about / evidence-based-research) -----------------
        "how_it_works.title": "Comment fonctionne DHRA",
        "how_it_works.lede": "Quatre étapes d'une source sur votre bureau à une conclusion vérifiable et fondée sur des preuves.",
        "about.title": "À propos de DHRA",
        "about.body": "<p>DHRA est un espace de recherche fondé sur des preuves pour les humanités. Sa règle centrale est simple : "
        "<strong>toujours la preuve avant le récit</strong>. Chaque affirmation que vous évaluez reçoit un statut &mdash; attesté, "
        "contesté, témoin unique, non étayé &mdash; par un code déterministe qui lit les preuves qui lui sont liées, jamais par "
        "le jugement d'un modèle.</p>"
        "<p>DHRA n'est pas une autorité et ne résout pas les désaccords entre sources à votre place : lorsque les sources se "
        "contredisent, ce désaccord est lui-même le résultat (statut E4, contesté), conservé et affiché, jamais tranché "
        "silencieusement à votre place.</p>"
        '<p>DHRA s’utilise par l’interface web ou la CLI scriptable. Un serveur MCP permet aussi l’intégration d’agents. '
        'Ces interfaces ne partagent un corpus que si elles accèdent au même dossier de stockage &mdash; voir <a href="/tutorial">Prise en main</a>.</p>',
        "evidence_based_research.title": "Une recherche fondée sur des preuves, ancrée dans vos propres sources",
        "evidence_based_research.body": "<p>La recherche fondée sur des preuves commence par une discipline simple : ne jamais "
        "affirmer plus que ce que vos sources soutiennent réellement, et toujours garder intact le chemin d'une conclusion "
        "jusqu'à sa source. DHRA intègre cette discipline dans l'outil lui-même plutôt que de la laisser à la mémoire ou à "
        "l'hygiène des notes de bas de page.</p>"
        "<p>Chaque résultat de recherche est lié à un repère précis &mdash; il nomme la source exacte, la page et le "
        "passage dont il provient. Chaque affirmation que vous évaluez porte un statut épistémique (attesté, contesté, témoin "
        "unique, non étayé) calculé par du code à partir des preuves liées, jamais affirmé par un modèle d'IA. Lorsque deux "
        "sources se contredisent, DHRA montre la contradiction plutôt que de choisir un camp.</p>"
        '<p>C\'est ce qui distingue un assistant de recherche fondé sur des preuves d\'un chatbot généraliste : DHRA ne répond '
        'jamais sans preuve, et ne cache jamais ce qu\'il n\'a pas pu trouver. Voir <a href="/how-it-works">comment ça '
        'marche</a> ou <a href="/tutorial">premiers pas</a>.</p>',
        # --- signup.html / login.html (accounts) ---------------------------------------------
        "signup.title": "S'inscrire",
        "signup.lede": "Créez votre propre espace de travail privé -- un corpus, des affirmations et un journal d'audit que vous seul pouvez voir.",
        "signup.ephemeral_note": "Le stockage de ce déploiement est réinitialisé à chaque redémarrage, votre compte y compris. Pour une copie privée réellement persistante, hébergez DHRA vous-même ou utilisez un déploiement avec stockage persistant.",
        "signup.username_label": "Nom d'utilisateur",
        "signup.password_label": "Mot de passe",
        "signup.password_confirm_label": "Confirmer le mot de passe",
        "signup.submit": "Créer un compte",
        "signup.have_account": 'Déjà un compte ? <a href="/login">Se connecter</a>.',
        "login.title": "Se connecter",
        "login.submit": "Se connecter",
        "login.no_account": 'Pas encore de compte ? <a href="/signup">S\'inscrire</a>.',
        # --- base.html sidebar auth status --------------------------------------------------
        "auth.signed_in_as": "Connecté en tant que {username}",
        "auth.log_out": "Se déconnecter",
        "auth.sign_up": "S'inscrire",
        "auth.log_in": "Se connecter",
        # --- content pages, batch 2 (remaining SEO pages + documentation/blog/welcome) --------
        "dh_research.title": "Un logiciel de recherche en humanités numériques construit autour des preuves",
        "dh_research.body": "<p>Les chercheurs en humanités numériques travaillent déjà avec des éditions TEI, "
        "des serveurs d'images IIIF, des instruments de recherche d'archives et des chaînes OCR -- mais la plupart "
        "des outils de cette chaîne sont optimisés pour le catalogage ou la publication d'une source, pas pour le "
        "tissu conjonctif entre une source et la conclusion qu'on en tire. DHRA n'est ni un outil d'édition "
        "numérique ni un dépôt ; c'est l'espace de recherche qui se situe après l'acquisition et avant la "
        "publication.</p>"
        "<p>Importez ce que vous avez déjà -- scans, transcriptions, texte brut, TEI/XML -- et DHRA garde intacte "
        "toute la chaîne, du fichier brut à la transcription puis à la traduction, sans jamais la réduire à un "
        "texte final d'apparence propre. La recherche est littérale et liée à un repère précis, pas une "
        "supposition sémantique. Les affirmations que vous construisez portent un statut calculé par du code "
        "déterministe à partir des preuves réellement liées, jamais affirmé par un modèle.</p>"
        '<p>Voir <a href="/how-it-works">comment ça marche</a> ou lire l\'argumentaire pour la '
        '<a href="/evidence-based-research">recherche fondée sur des preuves</a>.</p>',
        "research_assistant_page.title": "Un assistant de recherche IA qui ne fait que proposer, jamais décider",
        "research_assistant_page.body": "<p>L'assistant de recherche de DHRA -- chat, suggestions de questions de "
        "recherche, recherche de réfutation et examen d'articles -- est ancré de la même manière que toute autre "
        "surface de l'outil : il rédige, vous examinez, rien n'est appliqué automatiquement.</p>"
        "<p>Le chat ne répond jamais sans avoir d'abord effectué une recherche réelle dans votre corpus -- pas de "
        "preuve, pas de réponse, pas même une réserve. La recherche de réfutation demande au modèle de proposer des "
        "formulations de recherche orientées vers la réfutation d'une affirmation, puis exécute chacune comme une "
        "recherche réelle dans vos sources -- le modèle ne décide jamais lui-même si l'affirmation a tenu. "
        "L'examen d'articles extrait des affirmations candidates d'un article et trouve pour chacune de vraies "
        "preuves du corpus ; il n'attribue jamais de verdict.</p>"
        "<p>Chaque résultat arrive comme un brouillon à examiner, horodaté et attribué, à côté des vrais résultats "
        "de recherche qui l'ont produit -- jamais noyé dans une prose qu'il faudrait croire sur parole.</p>",
        "claims_evidence_page.title": "Comment DHRA détermine le statut d'une affirmation",
        "claims_evidence_page.body": "<p>Chaque affirmation que vous évaluez dans DHRA reçoit l'un de huit codes "
        "de statut -- E1 attesté, E2 corroboré, E3 déduit, E4 contesté, E5 témoin unique, E6 non étayé, E7 négatif, "
        "E8 hors champ -- et chacun est calculé par une petite fonction déterministe qui lit les repères de preuve "
        "que vous avez liés. Il n'existe dans DHRA aucun chemin de code où un modèle de langage attribue un "
        "statut.</p>"
        "<p>Les règles sont simples et fixes : tout repère contradictoire rend une affirmation E4 (contestée), "
        "quelle que soit la quantité de preuves à l'appui -- le désaccord entre sources est lui-même le résultat, "
        "pas quelque chose à moyenner. Le statut d'une affirmation peut baisser librement à mesure que les preuves "
        "changent, mais ne peut monter que si l'ensemble de preuves sous-jacent croît réellement strictement -- "
        "reposer la même question, ou la reformuler, ne peut jamais à lui seul faire monter le statut d'une "
        "affirmation.</p>"
        '<p>Voir le tableau complet des statuts dans <a href="/tutorial">Premiers pas</a>, ou lire l\'argumentaire '
        'plus large pour la <a href="/evidence-based-research">recherche fondée sur des preuves</a>.</p>',
        "dh_ai_page.title": "L'IA pour les humanités numériques : ancrée, pas devinée",
        "dh_ai_page.body": "<p>La plupart des outils \"IA pour la recherche\" sont optimisés pour produire "
        "rapidement une réponse fluide et sûre d'elle-même. DHRA est optimisé pour produire une réponse défendable "
        "-- même si cela signifie répondre plus lentement, ou ne pas répondre du tout. La différence se voit "
        "partout : un chat qui refuse de répondre sans preuve, un statut d'affirmation qu'un modèle ne peut "
        "structurellement pas attribuer, un rapport de biais qui s'exécute avant toute vue agrégée plutôt qu'après "
        "que vous ayez déjà tiré une conclusion.</p>"
        "<p>DHRA propose deux accès principaux aux personnes : l’interface web hébergée et l’outil en ligne de commande "
        "à installer. Un serveur MCP permet aussi l’intégration d’agents selon les mêmes règles de preuve. "
        'Une CLI locale et cette démo ne partagent pas automatiquement leurs données; voir <a href="/tutorial">Prise en main</a>.</p>',
        "historical_docs_page.title": "Travailler avec des documents historiques et des sources primaires",
        "historical_docs_page.body": "<p>Une source historique arrive rarement comme un texte propre. C'est un "
        "scan, puis une transcription OCR ou manuelle, parfois une traduction ou une normalisation par-dessus -- "
        "chaque étape une vraie transformation avec son propre producteur, sa propre version, son propre taux "
        "d'erreur. DHRA modélise cela explicitement comme une chaîne de représentations (transcription &rarr; "
        "traduction &rarr; normalisation, chacune avec un parent pointant vers le fichier brut d'origine) au lieu "
        "de la faire discrètement disparaître une fois qu'un texte final d'apparence propre existe.</p>"
        "<p>Téléversez un PDF, une image scannée ou un fichier TEI/XML directement. La confiance OCR et les autres "
        "signaux de qualité restent attachés au passage qu'ils décrivent -- affichés comme une note de qualité de "
        "transcription, jamais lissés ou cachés. Quand un scan est réellement trop mauvais pour être recherché de "
        "façon fiable, il est exclu (jamais supprimé) avec un motif énoncé et réversible, et reste hors des "
        "recherches et agrégats jusqu'à sa restauration.</p>"
        '<p>Voir <a href="/how-it-works">comment ça marche</a> pour le parcours complet, de la source à '
        "l'affirmation.</p>",
        "documentation_page.title": "Documentation",
        "documentation_page.body": "<p>DHRA est accessible de trois façons sur le même corpus : cette interface "
        "web, un outil en ligne de commande scriptable, et un serveur MCP pour les workflows d'agents IA. Le guide "
        '<a href="/tutorial">Premiers pas</a> intégré à l\'application couvre l\'interface web étape par étape, '
        "avec la commande terminal équivalente pour chaque étape. Ci-dessous, une courte référence pour travailler "
        "directement depuis un terminal ou un script.</p>",
        "documentation_page.cli_note": "Chaque commande ci-dessus s'adresse au même répertoire de stockage que l'interface web -- pointez --store (ou DHRA_STORE_DIR) vers lui.",
        "documentation_page.source_link": "Code source et README complet sur GitHub",
        "blog_page.title": "Blog",
        "blog_page.lede": "Notes sur la construction d'un outil de recherche fondé sur des preuves -- décisions de conception et pourquoi DHRA fonctionne ainsi.",
        "blog_page.post1_title": "Pourquoi DHRA ne laisse jamais le modèle décider",
        "blog_page.post1_body": "<p>La décision de conception unique qui façonne tout le reste dans DHRA est "
        "celle-ci : le statut épistémique d'une affirmation -- attestée, contestée, témoin unique, non étayée -- "
        "n'est jamais quelque chose qu'un modèle de langage peut attribuer. Il est calculé par une petite fonction "
        "déterministe qui lit les repères de preuve qu'un chercheur (ou une vérification d'indépendance validée) a "
        "déjà liés à cette affirmation.</p>"
        "<p>Cela ressemble à un petit détail technique, mais cela change ce que l'outil peut honnêtement affirmer "
        "sur lui-même. Un modèle qui attribue des scores de confiance prend une décision arbitraire déguisée en "
        "nombre -- impossible à auditer pour quiconque d'autre, et pouvant se tromper de façon triviale tout en "
        "paraissant autoritaire. Un code déterministe qui lit un ensemble de preuves explicite est ennuyeux en "
        "comparaison, et c'est précisément le but : vous pouvez lire la fonction, vous voyez exactement pourquoi "
        "une affirmation est E1 plutôt que E4, et la réponse ne change pas selon le modèle qui a répondu, ni "
        "selon la formulation de la question.</p>"
        "<p>Partout ailleurs où DHRA utilise un modèle de langage -- chat, suggestions de questions de recherche, "
        "recherche de réfutation, examen d'articles -- la même discipline s'applique : le modèle propose, et "
        "quelque chose de vérifiable (une vraie recherche, un vrai repère, l'examen du chercheur lui-même) décide. "
        "C'est un rôle plus étroit pour l'IA que ce que demandent la plupart des outils de recherche, et cette "
        "étroitesse est toute la proposition de valeur.</p>",
        "welcome_page.hero_title": "La recherche à partir de preuves, pas d'hypothèses.",
        "welcome_page.hero_lede": "DHRA aide les chercheurs en humanités à trouver, tester et retracer des affirmations dans leur propre corpus de sources.",
        "welcome_page.cta_try": "Essayer la démo",
        "welcome_page.cta_signup": "S'inscrire pour votre propre espace",
        "welcome_page.flow_heading": "De la source à l'affirmation",
        "welcome_page.flow_source": "SOURCE",
        "welcome_page.flow_evidence": "PREUVE",
        "welcome_page.flow_claim": "AFFIRMATION",
        "welcome_page.flow_contradiction": "CONTRADICTION",
        "welcome_page.flow_audit": "AUDIT",
        "welcome_page.why_heading": "Pourquoi DHRA est différent",
        "welcome_page.why1_title": "Chaque résultat a un repère",
        "welcome_page.why1_body": "Pas une paraphrase -- la source, la page et le passage exacts d'où provient un résultat.",
        "welcome_page.why2_title": "Les affirmations sont traçables jusqu'à la preuve",
        "welcome_page.why2_body": "Chaque statut est calculé à partir de repères liés, jamais affirmé par un modèle.",
        "welcome_page.why3_title": "Les preuves contradictoires sont préservées",
        "welcome_page.why3_body": "Quand les sources se contredisent, cette contradiction est elle-même le résultat -- montrée, pas résolue à votre place.",
        "welcome_page.why4_title": "Les sources sont exclues, jamais supprimées silencieusement",
        "welcome_page.why4_body": "Une annotation réversible et motivée -- l'objet original n'a jamais disparu.",
        "welcome_page.why5_title": "Chaque action de recherche est vérifiable",
        "welcome_page.why5_body": "Recherches, exclusions et évaluations d'affirmations figurent toutes dans un journal lisible.",
        "welcome_page.why6_title": "L'IA propose, les humains décident",
        "welcome_page.why6_body": "Le modèle rédige ; le code déterministe et votre propre examen décident ce qui tient.",
    },
}

# --- empty states and page furniture for the v4 visual refresh -----------
# One tuple per key (en, de, fr) so the three language tables can never
# drift apart -- the parity test in tests/acceptance/test_i18n.py checks
# the key sets, this structure makes adding a key all-but-impossible to
# do in only one language.
_V4_COPY: dict[str, tuple[str, str, str]] = {
    "search.empty_title": (
        "Start from a word in your sources",
        "Beginnen Sie mit einem Wort aus Ihren Quellen",
        "Commencez par un mot de vos sources",
    ),
    "search.empty_body": (
        'Every hit shows the exact passage and its locator. Try a word, a name or a date &mdash; or <a href="/ingest">add a source</a> first.',
        'Jeder Treffer zeigt die genaue Passage und ihren Locator. Versuchen Sie ein Wort, einen Namen oder ein Datum &mdash; oder <a href="/ingest">fügen Sie zuerst eine Quelle hinzu</a>.',
        'Chaque résultat montre le passage exact et son localisateur. Essayez un mot, un nom ou une date &mdash; ou <a href="/ingest">ajoutez d\'abord une source</a>.',
    ),
    "claims.empty_body": (
        "A claim is a sentence you want to stand behind. Assess it against the passages that support or contradict it.",
        "Eine Behauptung ist ein Satz, den Sie vertreten wollen. Prüfen Sie ihn an den Passagen, die ihn stützen oder ihm widersprechen.",
        "Une affirmation est une phrase que vous défendez. Évaluez-la à partir des passages qui la soutiennent ou la contredisent.",
    ),
    "sources.empty_body": (
        "Add a PDF, a scan, a TEI file or plain text &mdash; everything you search later comes from here.",
        "Fügen Sie ein PDF, einen Scan, eine TEI-Datei oder Klartext hinzu &mdash; alles, was Sie später durchsuchen, kommt von hier.",
        "Ajoutez un PDF, un scan, un fichier TEI ou du texte brut &mdash; tout ce que vous rechercherez plus tard vient d\'ici.",
    ),
    "trace.empty_body": (
        "Every search, assessment and export is written here as it happens. The trail begins with your first action.",
        "Jede Suche, Bewertung und jeder Export wird hier beim Geschehen festgehalten. Das Protokoll beginnt mit Ihrer ersten Aktion.",
        "Chaque recherche, évaluation et export est écrit ici au fil de l\'eau. Le journal commence avec votre première action.",
    ),
    "entities.empty_body": (
        "Open a source and ask the model for proposals &mdash; only what you accept appears here, each with the passage it comes from.",
        "Öffnen Sie eine Quelle und fragen Sie das Modell nach Vorschlägen &mdash; nur das, was Sie annehmen, erscheint hier, jeweils mit der Passage, aus der es stammt.",
        "Ouvrez une source et demandez des propositions au modèle &mdash; seules celles que vous acceptez apparaissent ici, chacune avec son passage d\'origine.",
    ),
    "jobs.empty_body": (
        "Scans and images are read in the background &mdash; you can leave this page while they run. Finished transcriptions stay.",
        "Scans und Bilder werden im Hintergrund gelesen &mdash; Sie können die Seite verlassen, während sie laufen. Fertige Transkriptionen bleiben erhalten.",
        "Les scans et les images sont lus en arrière-plan &mdash; vous pouvez quitter cette page pendant ce temps. Les transcriptions terminées restent.",
    ),
    "events.empty_title": (
        "No events checked yet",
        "Noch keine Events geprüft",
        "Aucun événement vérifié",
    ),
    "events.empty_body": (
        "Press <strong>Check now</strong> to scan the feeds for calls for papers, workshops and conferences matching your keywords.",
        "Klicken Sie auf <strong>Jetzt prüfen</strong>, um die Feeds nach Calls for Papers, Workshops und Konferenzen zu Ihren Stichwörtern zu durchsuchen.",
        "Cliquez sur <strong>Vérifier maintenant</strong> pour analyser les flux d\'appels à communications, ateliers et colloques correspondant à vos mots-clés.",
    ),
    "updates.empty_title": (
        "No new works yet",
        "Noch keine neuen Werke",
        "Pas de nouveaux travaux",
    ),
    "updates.empty_body": (
        "Save a query and press <strong>Check now</strong> to look for new publications matching it in OpenAlex.",
        "Speichern Sie eine Abfrage und klicken Sie auf <strong>Jetzt prüfen</strong>, um in OpenAlex nach passenden neuen Publikationen zu suchen.",
        "Enregistrez une requête et cliquez sur <strong>Vérifier maintenant</strong> pour chercher de nouvelles publications correspondantes dans OpenAlex.",
    ),
    "exclusions.empty_body": (
        "Items you exclude stay in the history and can be restored here with one click.",
        "Ausgeschlossene Objekte bleiben in der Geschichte und können hier mit einem Klick wiederhergestellt werden.",
        "Les éléments exclus restent dans l\'historique et peuvent être restaurés ici en un clic.",
    ),
    "chat.empty_title": (
        "Ask the corpus a question",
        "Stellen Sie dem Korpus eine Frage",
        "Posez une question au corpus",
    ),
    "chat.empty_body": (
        "Answers are grounded in a real search and cited by locator &mdash; no evidence, no answer.",
        "Antworten basieren auf einer echten Suche und werden mit Locator zitiert &mdash; keine Belege, keine Antwort.",
        "Les réponses s\'appuient sur une vraie recherche et citent le localisateur &mdash; pas de preuve, pas de réponse.",
    ),
    "assistant.empty_drafts_title": (
        "No drafts yet",
        "Noch keine Entwürfe",
        "Aucun brouillon",
    ),
    "assistant.empty_drafts_body": (
        "Everything the model proposes lands here as a draft for you to review &mdash; nothing is sent, submitted or published.",
        "Alles, was das Modell vorschlägt, landet hier als Entwurf zur Prüfung &mdash; nichts wird gesendet, eingereicht oder veröffentlicht.",
        "Tout ce que le modèle propose arrive ici comme brouillon à examiner &mdash; rien n\'est envoyé, soumis ni publié.",
    ),
    "conn.empty_body": (
        "Add an API key to let the assistant search and draft. Keys stay on this server and are never shared.",
        "Fügen Sie einen API-Schlüssel hinzu, damit der Assistent suchen und entwerfen kann. Schlüssel bleiben auf diesem Server und werden nie weitergegeben.",
        "Ajoutez une clé API pour permettre à l\'assistant de rechercher et de rédiger. Les clés restent sur ce serveur et ne sont jamais partagées.",
    ),
    "dashboard.recent_empty_title": (
        "Nothing recorded yet",
        "Noch nichts aufgezeichnet",
        "Rien d'enregistré",
    ),
    "chat.assistant": (
        "Assistant",
        "Assistent",
        "Assistant",
    ),
    "claim_new.section_claim": (
        "The claim",
        "Die Behauptung",
        "L'affirmation",
    ),
    "claim_new.section_evidence": (
        "The evidence",
        "Die Belege",
        "Les preuves",
    ),
    "ingest.section_provenance": (
        "Provenance and licence",
        "Herkunft und Lizenz",
        "Provenance et licence",
    ),
    "ingest.section_content": (
        "Content",
        "Inhalt",
        "Contenu",
    ),
    "ingest.section_reading": (
        "Reading (OCR / HTR)",
        "Lesen (OCR / HTR)",
        "Lecture (OCR / HTR)",
    ),
}
for _index, _code in enumerate(("en", "de", "fr")):
    TRANSLATIONS[_code].update({key: values[_index] for key, values in _V4_COPY.items()})


# --- text recognition (OCR/HTR) and personal model connections -------------
_OCR = {
    'nav.reading': ('Text recognition', 'Texterkennung', 'Reconnaissance de texte'),
    'ingest.read_later': ('Do not read images with the built-in OCR; I will choose an engine', 'Bilder nicht mit der eingebauten OCR lesen; ich wähle selbst ein Modell', "Ne pas lire les images avec l'OCR intégré ; je choisirai un moteur"),
    'ingest.read_hint': ('Scans and photographs can afterwards be read with an AI model of your choice (<a href="/connections">your API keys</a>), also for handwriting.', 'Scans und Fotos lassen sich danach mit einem KI-Modell Ihrer Wahl lesen (<a href="/connections">eigene API-Schlüssel</a>), auch Handschriften.', 'Les numérisations et photos peuvent ensuite être lues avec le modèle d\'IA de votre choix (<a href="/connections">vos clés API</a>), y compris l\'écriture manuscrite.'),
    'ocr.read_link': ('Read this page image (OCR / handwriting)', 'Dieses Seitenbild lesen (OCR / Handschrift)', 'Lire cette image (OCR / écriture manuscrite)'),
    'ocr.note': ('Note', 'Hinweis', 'Remarque'),
    'ocr.title': ('Read page images', 'Seitenbilder lesen', 'Lire des images de pages'),
    'ocr.lede': ("The result is added as a new transcription next to the image; nothing is overwritten. A model's reading is a proposal: check it against the image before you cite it.", 'Das Ergebnis wird als neue Transkription neben dem Bild gespeichert; nichts wird überschrieben. Die Lesung eines Modells ist ein Vorschlag: prüfen Sie sie am Bild, bevor Sie zitieren.', "Le résultat est ajouté comme nouvelle transcription à côté de l'image ; rien n'est écrasé. La lecture d'un modèle est une proposition : vérifiez-la sur l'image avant de citer."),
    'ocr.page_count': ('{n} pages', '{n} Seiten', '{n} pages'),
    'ocr.engine': ('Engine', 'Modell', 'Moteur'),
    'ocr.tesseract': ('Tesseract (on this server, printed text only)', 'Tesseract (auf diesem Server, nur Druckschrift)', 'Tesseract (sur ce serveur, texte imprimé uniquement)'),
    'ocr.add_connection': ('Add your own API key (Claude Fable or another vision model)', 'Eigenen API-Schlüssel hinzufügen (Claude Fable oder ein anderes Bildmodell)', 'Ajouter votre propre clé API (Claude Fable ou un autre modèle de vision)'),
    'ocr.languages': ('Tesseract language(s), e.g. deu or eng+fra', 'Tesseract-Sprache(n), z. B. deu oder eng+fra', 'Langue(s) Tesseract, p. ex. fra ou eng+deu'),
    'ocr.pages': ('Pages (empty = all, at most {n})', 'Seiten (leer = alle, höchstens {n})', 'Pages (vide = toutes, au plus {n})'),
    'ocr.hint': ('Describe the material (optional)', 'Material beschreiben (optional)', 'Décrire le document (facultatif)'),
    'ocr.hint_example': ('e.g. German Kurrent, parish register, 1790s', 'z. B. deutsche Kurrentschrift, Kirchenbuch, 1790er', 'p. ex. écriture cursive française, registre paroissial, 1790'),
    'ocr.consent': ('I am allowed to send these page images to the chosen external service', 'Ich darf diese Seitenbilder an den gewählten externen Dienst senden', "J'ai le droit d'envoyer ces images au service externe choisi"),
    'ocr.consent_note': ('Needed for every AI model (not for Tesseract). Recorded access basis of this source: {basis}. Check licence and data protection first.', 'Für jedes KI-Modell nötig (nicht für Tesseract). Erfasste Zugangsgrundlage dieser Quelle: {basis}. Prüfen Sie zuerst Lizenz und Datenschutz.', "Nécessaire pour tout modèle d'IA (pas pour Tesseract). Base d'accès enregistrée pour cette source : {basis}. Vérifiez d'abord la licence et la protection des données."),
    'ocr.start': ('Start reading', 'Lesen starten', 'Lancer la lecture'),
    'jobs.title': ('Text recognition', 'Texterkennung', 'Reconnaissance de texte'),
    'jobs.lede': ('Pages are read in the background; you can leave this page. The list is cleared when the server restarts, finished transcriptions stay.', 'Die Seiten werden im Hintergrund gelesen; Sie können diese Seite verlassen. Die Liste wird beim Neustart des Servers geleert, fertige Transkriptionen bleiben.', 'Les pages sont lues en arrière-plan ; vous pouvez quitter cette page. La liste est vidée au redémarrage du serveur, les transcriptions terminées restent.'),
    'jobs.refresh': ('Refresh', 'Aktualisieren', 'Actualiser'),
    'jobs.progress': ('Pages', 'Seiten', 'Pages'),
    'jobs.state': ('State', 'Status', 'État'),
    'jobs.state_queued': ('waiting', 'wartet', 'en attente'),
    'jobs.state_running': ('reading', 'liest', 'lecture'),
    'jobs.state_done': ('done', 'fertig', 'terminé'),
    'jobs.state_partial': ('partly done', 'teilweise fertig', 'partiellement terminé'),
    'jobs.state_failed': ('failed', 'fehlgeschlagen', 'échec'),
    'jobs.state_cancelled': ('cancelled', 'abgebrochen', 'annulé'),
    'jobs.cancel': ('Cancel', 'Abbrechen', 'Annuler'),
    'jobs.none': ('No reading jobs yet.', 'Noch keine Aufträge.', "Aucune tâche pour l'instant."),
    'jobs.unread': ('Sources without any text yet', 'Quellen noch ohne Text', 'Sources encore sans texte'),
    'conn.title': ('My model connections (API keys)', 'Meine Modellverbindungen (API-Schlüssel)', 'Mes connexions aux modèles (clés API)'),
    'conn.lede': ('Use your own account with a vision model to read scans and handwriting. The provider bills you. Keys are stored encrypted and never shown again; whoever administers this server could technically decrypt them, so use a key with a spending limit and delete it when you no longer need it. The same key can be chosen as your chat and drafting model; it is never picked on its own.', 'Nutzen Sie Ihr eigenes Konto bei einem Bildmodell, um Scans und Handschriften zu lesen. Der Anbieter rechnet mit Ihnen ab. Schlüssel werden verschlüsselt gespeichert und nie wieder angezeigt; wer diesen Server administriert, könnte sie technisch entschlüsseln. Verwenden Sie darum einen Schlüssel mit Ausgabenlimit und löschen Sie ihn, wenn Sie ihn nicht mehr brauchen. Derselbe Schlüssel kann als Chat- und Entwurfsmodell gewählt werden; er wird nie von selbst gewählt.', "Utilisez votre propre compte auprès d'un modèle de vision pour lire numérisations et manuscrits. Le fournisseur vous facture. Les clés sont stockées chiffrées et ne sont plus jamais affichées ; l'administrateur de ce serveur pourrait techniquement les déchiffrer : utilisez une clé avec plafond de dépenses et supprimez-la quand vous n'en avez plus besoin. La même clé peut servir de modèle de discussion et de rédaction ; elle n'est jamais choisie d'office."),
    'models.academic_only': ('This uses the institution\'s model, which is only for members of the University of Bern and admitted academic accounts.', 'Dies nutzt das Modell der Institution, das nur Angehörigen der Universität Bern und zugelassenen akademischen Konten offensteht.', 'Cette fonction utilise le modèle de l’institution, réservé aux membres de l’Université de Berne et aux comptes académiques admis.'),
    'audio.sign_in': ('Sign in to work with recordings; they are never kept in a space that visitors share.', 'Bitte anmelden, um mit Tonaufnahmen zu arbeiten; sie werden nie in einem von Gästen geteilten Bereich gespeichert.', 'Connectez-vous pour travailler avec des enregistrements ; ils ne sont jamais conservés dans un espace partagé par les visiteurs.'),
    'models.llm_task': ('The chosen model is not assigned to this kind of task, or no assigned model is open to you. Nothing was sent. See the Models page.', 'Das gewählte Modell ist dieser Art von Aufgabe nicht zugeordnet, oder kein zugeordnetes Modell steht Ihnen offen. Nichts wurde gesendet. Siehe Seite „Modelle“.', 'Le modèle choisi n’est pas affecté à ce type de tâche, ou aucun modèle affecté ne vous est ouvert. Rien n’a été envoyé. Voir la page Modèles.'),
    'models.routing_broken': ('The model assignment of this server cannot be read; the operator must correct it. Nothing was sent.', 'Die Modellzuordnung dieses Servers ist nicht lesbar; der Betreiber muss sie berichtigen. Nichts wurde gesendet.', 'L’affectation des modèles de ce serveur est illisible ; l’exploitant doit la corriger. Rien n’a été envoyé.'),
    'nav.models': ('Models', 'Modelle', 'Modèles'),
    'models.page_title': ('Models', 'Modelle', 'Modèles'),
    'models.page_lede': ('What you may use here, and which task goes to which model. "reported" means taken from the institution’s list, not measured.', 'Was Sie hier nutzen dürfen und welche Aufgabe an welches Modell geht. „reported“ heißt: aus der Liste der Institution, nicht gemessen.', 'Ce que vous pouvez utiliser et quelle tâche va à quel modèle. « reported » : repris de la liste de l’institution, non mesuré.'),
    'models.col_model': ('Model', 'Modell', 'Modèle'),
    'models.col_place': ('Runs', 'Läuft', 'Exécution'),
    'models.col_kind': ('Kind', 'Art', 'Type'),
    'models.col_context': ('Context (tokens)', 'Kontext (Token)', 'Contexte (jetons)'),
    'models.col_basis': ('Basis', 'Grundlage', 'Base'),
    'models.no_record': ('no record', 'kein Eintrag', 'aucune fiche'),
    'models.none': ('No model is open to you.', 'Ihnen steht kein Modell offen.', 'Aucun modèle ne vous est ouvert.'),
    'models.tasks_title': ('Tasks', 'Aufgaben', 'Tâches'),
    'models.col_task': ('Task', 'Aufgabe', 'Tâche'),
    'models.col_assigned': ('Assigned', 'Zugeordnet', 'Affectés'),
    'models.col_now': ('Used for you', 'Für Sie verwendet', 'Utilisé pour vous'),
    'models.your_choice': ('your choice', 'Ihre Wahl', 'votre choix'),
    'models.task_reasoning': ('Scholarly reasoning', 'Wissenschaftliches Schließen', 'Raisonnement savant'),
    'models.task_long_document': ('Long documents', 'Lange Dokumente', 'Longs documents'),
    'models.task_routine': ('Routine work (terms, queries, names)', 'Routine (Begriffe, Anfragen, Namen)', 'Routine (termes, requêtes, noms)'),
    'meaning.source': ('Source', 'Quelle', 'Source'),
    'meaning.all_sources': ('all sources', 'alle Quellen', 'toutes les sources'),
    'meaning.note_no_meaning': ('Search by meaning did not answer; these candidates come from words only.', 'Die Bedeutungssuche antwortete nicht; diese Kandidaten stammen nur aus der Wortsuche.', 'La recherche par le sens n’a pas répondu ; ces candidats viennent des mots seuls.'),
    'meaning.note_rerank_failed': ('The reranking model did not answer; the order is the unranked one.', 'Das Neuordnungsmodell antwortete nicht; die Reihenfolge ist die ursprüngliche.', 'Le modèle de reclassement n’a pas répondu ; l’ordre est celui d’origine.'),
    'meaning.note_too_long': ('Some passages were too long for the reranking model and were not shortened; they follow the others.', 'Einige Passagen waren für das Neuordnungsmodell zu lang und wurden nicht gekürzt; sie folgen am Ende.', 'Certains passages étaient trop longs pour le reclassement et n’ont pas été coupés ; ils suivent les autres.'),
    'nav.runs': ('Research runs', 'Forschungsläufe', 'Parcours de recherche'),
    'nav.standards': ('Standards', 'Standards', 'Standards'),
    'runs.title': ('Research runs', 'Forschungsläufe', 'Parcours de recherche'),
    'runs.lede': ('A fixed sequence over your corpus: search, look for counter-evidence, describe the sources and, if you allow it, ask catalogues and a model. Nothing runs before you approve the plan, and no claim is assessed.', 'Ein fester Ablauf über Ihr Korpus: suchen, Gegenbelege suchen, Quellen beschreiben und, wenn Sie es erlauben, Kataloge und ein Modell befragen. Ohne Ihre Freigabe läuft nichts, und keine Behauptung wird bewertet.', 'Une séquence fixe sur votre corpus : chercher, chercher des contre-preuves, décrire les sources et, si vous l’autorisez, interroger des catalogues et un modèle. Rien ne démarre sans votre accord et aucune affirmation n’est évaluée.'),
    'runs.objective': ('Research objective', 'Forschungsziel', 'Objectif de recherche'),
    'runs.propose': ('Let the model propose search phrases', 'Suchbegriffe vom Modell vorschlagen lassen', 'Faire proposer des termes par le modèle'),
    'runs.queries': ('Search phrases (one per line)', 'Suchbegriffe (einer je Zeile)', 'Termes de recherche (un par ligne)'),
    'runs.counter': ('Counter phrases (what would speak against it)', 'Gegenbegriffe (was dagegen spräche)', 'Termes contraires (ce qui s’y opposerait)'),
    'runs.limits': ('Limits', 'Grenzen', 'Limites'),
    'runs.calls': ('model calls', 'Modellaufrufe', 'appels au modèle'),
    'runs.tokens': ('tokens (estimate)', 'Token (geschätzt)', 'jetons (estimation)'),
    'runs.seconds': ('seconds', 'Sekunden', 'secondes'),
    'runs.plan': ('Save plan', 'Plan speichern', 'Enregistrer le plan'),
    'runs.approve': ('Approve and run', 'Freigeben und ausführen', 'Approuver et lancer'),
    'runs.use_model': ('Send the found passages to my model for a summary', 'Gefundene Passagen zur Zusammenfassung an mein Modell senden', 'Envoyer les passages trouvés à mon modèle pour une synthèse'),
    'runs.send_to': ('send the search phrases to', 'Suchbegriffe senden an', 'envoyer les termes à'),
    'runs.cancel': ('Cancel', 'Abbrechen', 'Annuler'),
    'runs.reload': ('Reload the page to see progress.', 'Seite neu laden, um den Fortschritt zu sehen.', 'Rechargez la page pour suivre.'),
    'runs.log': ('Steps', 'Schritte', 'Étapes'),
    'runs.report': ('Report', 'Bericht', 'Rapport'),
    'runs.accept': ('Accept', 'Annehmen', 'Accepter'),
    'runs.reject': ('Reject', 'Verwerfen', 'Rejeter'),
    'runs.reason': ('Reason', 'Grund', 'Motif'),
    'runs.state_planned': ('waiting for approval', 'wartet auf Freigabe', 'en attente d’approbation'),
    'runs.state_running': ('running', 'läuft', 'en cours'),
    'runs.state_interrupted': ('interrupted', 'unterbrochen', 'interrompu'),
    'runs.state_done': ('done', 'fertig', 'terminé'),
    'runs.state_done_with_errors': ('done, with errors', 'fertig, mit Fehlern', 'terminé avec erreurs'),
    'runs.state_cancelled': ('cancelled', 'abgebrochen', 'annulé'),
    'runs.state_timed_out': ('time limit reached', 'Zeitgrenze erreicht', 'délai dépassé'),
    'runs.state_failed': ('failed', 'fehlgeschlagen', 'échec'),
    'standards.title': ('Standards and identifiers', 'Standards und Kennungen', 'Standards et identifiants'),
    'standards.lede': ('Descriptions of your corpus in common formats. They contain no source text.', 'Beschreibungen Ihres Korpus in verbreiteten Formaten. Sie enthalten keinen Quellentext.', 'Descriptions de votre corpus dans des formats courants. Elles ne contiennent aucun texte source.'),
    'standards.person': ('Name as used here', 'Name, wie hier verwendet', 'Nom tel qu’utilisé ici'),
    'standards.save': ('Save', 'Speichern', 'Enregistrer'),
    'standards.note': ('The check digit is verified; nothing is looked up at orcid.org. An empty iD removes the entry.', 'Die Prüfziffer wird geprüft; bei orcid.org wird nichts abgefragt. Eine leere iD entfernt den Eintrag.', 'La clé de contrôle est vérifiée ; rien n’est consulté sur orcid.org. Un iD vide supprime l’entrée.'),
    'nav.demo': ('Demonstration', 'Demonstration', 'Démonstration'),
    'nav.methodology': ('Methodology', 'Methodik', 'Méthodologie'),
    'nav.benchmark': ('Evaluation', 'Evaluation', 'Évaluation'),
    'demo.title': ('Guided demonstration: who fired first at Lexington?', 'Geführte Demonstration: Wer schoss in Lexington zuerst?', 'Démonstration guidée : qui a tiré en premier à Lexington ?'),
    'demo.lede': ('Two eighteenth-century narratives, twelve steps from question to slides. Evidence before narrative, always.', 'Zwei Erzählungen des 18. Jahrhunderts, zwölf Schritte von der Frage zu den Folien. Evidenz vor Erzählung, immer.', 'Deux récits du XVIIIe siècle, douze étapes de la question aux diapositives. La preuve avant le récit, toujours.'),
    'demo.notice': ('An illustration, not a completed piece of research. No AI model is called. Steps marked "prepared" were written in advance with an AI assistant and have not been reviewed by a historian. Sources and quotations are in English.', 'Eine Veranschaulichung, keine abgeschlossene Forschung. Es wird kein KI-Modell aufgerufen. Als „vorbereitet“ markierte Schritte wurden vorab mit einem KI-Assistenten verfasst und nicht historisch begutachtet. Quellen und Zitate sind englisch.', 'Une illustration, non une recherche achevée. Aucun modèle d’IA n’est appelé. Les étapes « préparées » ont été rédigées à l’avance avec un assistant d’IA, sans relecture par un historien. Sources et citations en anglais.'),
    'demo.computed': ('computed by DHRA', 'von DHRA berechnet', 'calculé par DHRA'),
    'demo.prepared': ('prepared', 'vorbereitet', 'préparé'),
    'demo.s_question': ('Research question', 'Forschungsfrage', 'Question de recherche'),
    'demo.s_selection': ('Source selection', 'Quellenauswahl', 'Choix des sources'),
    'demo.s_ingest': ('Ingestion and metadata', 'Aufnahme und Metadaten', 'Intégration et métadonnées'),
    'demo.s_criticism': ('Source criticism', 'Quellenkritik', 'Critique des sources'),
    'demo.s_retrieval': ('Evidence retrieval', 'Belegsuche', 'Recherche de preuves'),
    'demo.s_claim': ('Claim', 'Behauptung', 'Affirmation'),
    'demo.s_counter': ('Counter-evidence', 'Gegenbelege', 'Contre-preuves'),
    'demo.s_citations': ('Citation verification', 'Zitatprüfung', 'Vérification des citations'),
    'demo.s_audit': ('Research audit', 'Forschungsprotokoll', 'Journal de recherche'),
    'demo.s_synthesis': ('Synthesis', 'Synthese', 'Synthèse'),
    'demo.s_teaching': ('Teaching material', 'Lehrmaterial', 'Matériel pédagogique'),
    'demo.s_presentation': ('Presentation', 'Präsentation', 'Présentation'),
    'demo.selection': ('Chosen to disagree in kind: a contemporary annual (1775) and a history by a participant in the political events, published thirty years later (1805). Left out: the sworn depositions, the Gazette itself, British officers’ reports. A study would need them.', 'Gewählt, weil sie verschiedener Art sind: ein zeitgenössisches Jahrbuch (1775) und eine dreißig Jahre später erschienene Geschichte einer politisch Beteiligten (1805). Nicht enthalten: die beeideten Aussagen, die Gazette selbst, Berichte britischer Offiziere. Eine Studie bräuchte sie.', 'Choisies pour leur nature différente : un annuaire contemporain (1775) et une histoire publiée trente ans plus tard (1805) par une actrice de la vie politique. Absents : les dépositions sous serment, la Gazette, les rapports d’officiers britanniques. Une étude les exigerait.'),
    'demo.criticism': ('The Register reports and weighs others’ statements; Warren narrates with open partisanship ("wanton precipitation"). Neither text shows its author on the green. The text here is a web transcription not compared with a page image.', 'Das Register berichtet und gewichtet fremde Aussagen; Warren erzählt offen parteiisch („wanton precipitation“). Keiner der Texte zeigt seine Verfasser vor Ort. Der Text ist eine Webtranskription ohne Abgleich mit einem Seitenbild.', 'Le Register rapporte et pèse les dires d’autrui ; Warren raconte avec un parti pris déclaré (« wanton precipitation »). Aucun texte ne montre son auteur sur place. Il s’agit d’une transcription en ligne non comparée à un fac-similé.'),
    'demo.no_gaps': ('nothing obvious missing', 'nichts Offensichtliches fehlt', 'rien d’évident ne manque'),
    'demo.supporting': ('supports', 'stützt', 'appuie'),
    'demo.contradicting': ('contradicts', 'widerspricht', 'contredit'),
    'demo.matches': ('the quotation is exactly at this place', 'das Zitat steht genau an dieser Stelle', 'la citation se trouve exactement ici'),
    'demo.differs': ('differs', 'weicht ab', 'diffère'),
    'demo.check': ('Automatic check of the synthesis: {cited} citations found, {unknown} unknown, {uncited} sentences without citation. Whether a passage supports its sentence is for the reader.', 'Automatische Prüfung der Synthese: {cited} Zitate gefunden, {unknown} unbekannt, {uncited} Sätze ohne Beleg. Ob eine Stelle ihren Satz trägt, entscheidet die Leserin oder der Leser.', 'Contrôle automatique : {cited} citations trouvées, {unknown} inconnues, {uncited} phrases sans citation. Au lecteur de juger si un passage soutient sa phrase.'),
    'demo.deck': ('slides with the cited sentences and their claim status', 'Folien mit den zitierten Sätzen und dem Status der Behauptung', 'diapositives avec les phrases citées et le statut de l’affirmation'),
    'demo.live': ('Try it: search these two texts', 'Selbst suchen in diesen zwei Texten', 'Essayez : chercher dans ces deux textes'),
    'bench.title': ('Evaluation', 'Evaluation', 'Évaluation'),
    'bench.lede': ('How DHRA is to be measured and compared.', 'Wie DHRA gemessen und verglichen werden soll.', 'Comment DHRA doit être mesuré et comparé.'),
    'bench.none': ('There are no comparative results yet. Nothing here is claimed to be better than another tool.', 'Es gibt noch keine Vergleichsergebnisse. Es wird nicht behauptet, besser als ein anderes Werkzeug zu sein.', 'Aucun résultat comparatif pour l’instant. Aucune supériorité sur un autre outil n’est affirmée.'),
    'bench.method': ('Method', 'Methode', 'Méthode'),
    'bench.method_body': ('Labelled questions over openly licensed sources, expert and where possible blinded assessment, recorded versions and dates, and publication of negative and inconclusive results. A tool for retrieval measurements is part of DHRA (dhra benchmark).', 'Annotierte Fragen zu frei lizenzierten Quellen, fachliche und möglichst verblindete Bewertung, festgehaltene Versionen und Daten, Veröffentlichung auch negativer und unklarer Ergebnisse. Ein Werkzeug für Retrievalmessungen ist Teil von DHRA (dhra benchmark).', 'Questions annotées sur des sources librement réutilisables, évaluation par des experts, si possible en aveugle, versions et dates consignées, publication aussi des résultats négatifs ou non concluants. Un outil de mesure de la recherche fait partie de DHRA (dhra benchmark).'),
    'bench.protocol': ('Protocol and framework (repository)', 'Protokoll und Rahmen (Repository)', 'Protocole et cadre (dépôt)'),
    'nav.section_about_method': ('Method','Methode','Méthode'),
    'models.llm_choose': ('Choose a model', 'Modell wählen', 'Choisir un modèle'),
    'conn.sign_in': ('Sign in to use your own API key.', 'Melden Sie sich an, um einen eigenen API-Schlüssel zu verwenden.', 'Connectez-vous pour utiliser votre propre clé API.'),
    'conn.none': ('No connections yet.', 'Noch keine Verbindungen.', "Aucune connexion pour l'instant."),
    'conn.add': ('Add connection', 'Verbindung hinzufügen', 'Ajouter une connexion'),
    'conn.delete': ('Delete', 'Löschen', 'Supprimer'),
    'conn.label': ('Name', 'Name', 'Nom'),
    'conn.kind': ('Type', 'Typ', 'Type'),
    'conn.kind_anthropic': ('Claude (Anthropic), e.g. Fable', 'Claude (Anthropic), z. B. Fable', 'Claude (Anthropic), p. ex. Fable'),
    'conn.kind_openai': ('Other service with an OpenAI-compatible API that accepts images', 'Anderer Dienst mit OpenAI-kompatibler API, die Bilder annimmt', 'Autre service avec une API compatible OpenAI acceptant les images'),
    'conn.model': ('Model name (empty = Claude Fable or Gemini Neon, by type)', 'Modellname (leer = Claude Fable bzw. Gemini Neon)', 'Nom du modèle (vide = Claude Fable ou Gemini Neon selon le type)'),
    'conn.base_url': ('API address (only for other services; public https)', 'API-Adresse (nur für andere Dienste; öffentliches https)', "Adresse de l'API (autres services uniquement ; https public)"),
    'conn.key': ('API key', 'API-Schlüssel', 'Clé API'),
    'tutorial.ocr_title': ('Reading scans and handwriting', 'Scans und Handschriften lesen', 'Lire numérisations et manuscrits'),
    'tutorial.ocr_body': ('Upload an image or a scanned PDF under <a href="/ingest">Add sources</a>. Choose an engine: Tesseract for print, or a vision model such as Claude Fable with <a href="/connections">your own API key</a>. Choose pages, describe the script, and confirm that you may send the images. Progress is under <a href="/jobs">Text recognition</a>. Always check a model\'s reading against the image.', 'Laden Sie unter <a href="/ingest">Quellen hinzufügen</a> ein Bild oder ein gescanntes PDF hoch. Wählen Sie ein Modell: Tesseract für Druckschrift oder ein Bildmodell wie Claude Fable mit <a href="/connections">eigenem API-Schlüssel</a>. Wählen Sie Seiten, beschreiben Sie die Schrift und bestätigen Sie, dass Sie die Bilder senden dürfen. Der Fortschritt steht unter <a href="/jobs">Texterkennung</a>. Prüfen Sie jede Modelllesung am Bild.', 'Téléversez une image ou un PDF numérisé sous <a href="/ingest">Ajouter des sources</a>. Choisissez un moteur : Tesseract pour l\'imprimé, ou un modèle de vision comme Claude Fable avec <a href="/connections">votre propre clé API</a>. Choisissez les pages, décrivez l\'écriture et confirmez que vous pouvez envoyer les images. L\'avancement figure sous <a href="/jobs">Reconnaissance de texte</a>. Vérifiez toujours la lecture d\'un modèle sur l\'image.'),
}
for _index, _code in enumerate(("en", "de", "fr")):
    TRANSLATIONS[_code].update({key: values[_index] for key, values in _OCR.items()})


# --- citing, correcting, variants, export ----------------------------------
_WORK = {
    'correct.link': ('Correct the transcription', 'Transkription korrigieren', 'Corriger la transcription'),
    'correct.title': ('Correct a transcription', 'Transkription korrigieren', 'Corriger une transcription'),
    'correct.lede': ('Saving adds a new version marked as corrected by hand. Earlier versions and citations of them stay as they are.', 'Speichern legt eine neue, als von Hand korrigiert markierte Fassung an. Frühere Fassungen und Zitate daraus bleiben unverändert.', "L'enregistrement ajoute une nouvelle version marquée comme corrigée à la main. Les versions antérieures et leurs citations restent inchangées."),
    'correct.versions': ('Versions:', 'Fassungen:', 'Versions :'),
    'correct.page': ('Page', 'Seite', 'Page'),
    'correct.save': ('Save as new version', 'Als neue Fassung speichern', 'Enregistrer comme nouvelle version'),
    'cite.title': ('Cite from this text', 'Aus diesem Text zitieren', 'Citer à partir de ce texte'),
    'cite.how': ('Select words with the mouse, then choose how they bear on your claim. You can collect passages from several sources.', 'Markieren Sie Wörter mit der Maus und wählen Sie, wie sie zu Ihrer These stehen. Sie können Stellen aus mehreren Quellen sammeln.', 'Sélectionnez des mots à la souris, puis indiquez leur rapport à votre affirmation. Vous pouvez rassembler des passages de plusieurs sources.'),
    'cite.supporting': ('Supports', 'Stützt', 'Soutient'),
    'cite.contradicting': ('Contradicts', 'Widerspricht', 'Contredit'),
    'cite.negating': ('Negates', 'Verneint', 'Nie'),
    'cite.added': ('Collected:', 'Gesammelt:', 'Recueilli :'),
    'cite.to_claim': ('Assess a claim with the collected passages', 'These mit den gesammelten Stellen bewerten', 'Évaluer une affirmation avec les passages recueillis'),
    'cite.clear': ('Empty the collected passages', 'Gesammelte Stellen leeren', 'Vider les passages recueillis'),
    'variants.title': ('Spelling variants', 'Schreibvarianten', 'Variantes graphiques'),
    'variants.own': ('Also search for (separate with commas)', 'Außerdem suchen nach (mit Komma trennen)', 'Chercher aussi (séparer par des virgules)'),
    'variants.pick': ('Proposed by the model; tick those to search, then press Search:', 'Vom Modell vorgeschlagen; ankreuzen und suchen:', 'Proposées par le modèle ; cochez puis lancez la recherche :'),
    'variants.suggest': ('Ask the model for variants', 'Modell nach Varianten fragen', 'Demander des variantes au modèle'),
    'export.title': ('Take your work with you', 'Arbeit mitnehmen', 'Emporter votre travail'),
    'export.methods_word': ('Methods statement (Word)', 'Methodenbericht (Word)', 'Description de la méthode (Word)'),
    'export.methods_print': ('Methods statement to print or save as PDF', 'Methodenbericht zum Drucken oder als PDF', 'Description de la méthode à imprimer ou enregistrer en PDF'),
    'export.corpus': ('Complete corpus (for yourself)', 'Vollständiges Korpus (für Sie selbst)', 'Corpus complet (pour vous)'),
    'export.corpus_sharing': ('Corpus for sharing: without files and texts that are not marked redistributable', 'Korpus zum Weitergeben: ohne Dateien und Texte, die nicht als weiterverbreitbar markiert sind', 'Corpus à partager : sans les fichiers et textes non marqués comme rediffusables'),
    'ingest.redistributable': ('May this source be passed on to others?', 'Darf diese Quelle weitergegeben werden?', 'Cette source peut-elle être transmise ?'),
    'ingest.redist_unknown': ('unknown (treated as no)', 'unbekannt (gilt als nein)', 'inconnu (traité comme non)'),
    'ingest.redist_yes': ('yes', 'ja', 'oui'),
    'ingest.redist_no': ('no', 'nein', 'non'),
    'tutorial.work_title': ('Citing, correcting, exporting', 'Zitieren, korrigieren, exportieren', 'Citer, corriger, exporter'),
    'tutorial.work_body': ('Open a source and select words to collect them as evidence, then assess the claim. <em>Correct the transcription</em> shows the page image beside the text and saves a new version. In search, open <em>Spelling variants</em> to add forms yourself or ask the model and tick what to search. The <a href="/trace">audit trail</a> offers the methods statement and the corpus as downloads.', 'Öffnen Sie eine Quelle, markieren Sie Wörter als Belege und bewerten Sie die These. <em>Transkription korrigieren</em> zeigt das Seitenbild neben dem Text und speichert eine neue Fassung. In der Suche fügen Sie unter <em>Schreibvarianten</em> eigene Formen hinzu oder fragen das Modell und kreuzen an. Im <a href="/trace">Prüfpfad</a> laden Sie Methodenbericht und Korpus herunter.', 'Ouvrez une source et sélectionnez des mots pour les recueillir comme preuves, puis évaluez l\'affirmation. <em>Corriger la transcription</em> affiche l\'image à côté du texte et enregistre une nouvelle version. Dans la recherche, sous <em>Variantes graphiques</em>, ajoutez des formes ou demandez au modèle et cochez. Le <a href="/trace">journal d\'audit</a> propose la description de la méthode et le corpus en téléchargement.'),
}
for _index, _code in enumerate(("en", "de", "fr")):
    TRANSLATIONS[_code].update({key: values[_index] for key, values in _WORK.items()})


# --- search by meaning, import, administration -----------------------------
_MORE = {
    'meaning.link': ('Search by meaning, across languages', 'Nach Bedeutung suchen, über Sprachen hinweg', 'Recherche par le sens, entre les langues'),
    'meaning.title': ('Search by meaning', 'Suche nach Bedeutung', 'Recherche par le sens'),
    'meaning.lede': ('Ask in any language; passages that mean something similar are ranked, also in other languages. Your texts are sent to the embedding service the operator configured.', 'Fragen Sie in beliebiger Sprache; ähnlich bedeutende Stellen werden gereiht, auch anderssprachige. Ihre Texte werden an den vom Betreiber eingerichteten Einbettungsdienst gesendet.', "Interrogez dans n'importe quelle langue ; les passages de sens proche sont classés, même en d'autres langues. Vos textes sont envoyés au service de plongements configuré par l'exploitant."),
    'meaning.literal': ('Literal evidence search', 'Wörtliche Belegsuche', 'Recherche littérale de preuves'),
    'meaning.off': ('Search by meaning is not set up on this server.', 'Die Bedeutungssuche ist auf diesem Server nicht eingerichtet.', "La recherche par le sens n'est pas configurée sur ce serveur."),
    'meaning.candidates': ('Candidates ({n})', 'Kandidaten ({n})', 'Candidats ({n})'),
    'meaning.warning': ('These are places to read, not evidence that a source mentions anything: a ranking always returns something.', 'Das sind Lesehinweise, kein Beleg, dass eine Quelle etwas erwähnt: eine Rangliste liefert immer etwas.', "Ce sont des pistes de lecture, non la preuve qu'une source mentionne quoi que ce soit : un classement renvoie toujours quelque chose."),
    'meaning.index': ('Passages searched: {n}.', 'Durchsuchte Abschnitte: {n}.', 'Passages examinés : {n}.'),
    'meaning.pending': ('Not yet indexed: {n}. Search again to continue.', 'Noch nicht indexiert: {n}. Erneut suchen, um fortzufahren.', 'Pas encore indexés : {n}. Relancez pour continuer.'),
    'import.link': ('Import many files (ZIP) or from a IIIF manifest', 'Viele Dateien (ZIP) oder aus einem IIIF-Manifest importieren', 'Importer plusieurs fichiers (ZIP) ou un manifeste IIIF'),
    'import.title': ('Import', 'Import', 'Importation'),
    'import.added': ('{n} sources added', '{n} Quellen hinzugefügt', '{n} sources ajoutées'),
    'import.paired': ('{n} PAGE transcriptions attached to their images', '{n} PAGE-Transkriptionen ihren Bildern zugeordnet', '{n} transcriptions PAGE rattachées à leurs images'),
    'import.skipped': ('Not imported:', 'Nicht importiert:', 'Non importés :'),
    'import.zip_title': ('ZIP archive', 'ZIP-Archiv', 'Archive ZIP'),
    'import.zip_lede': ('Text, PDF, image, TEI and PAGE XML files. A PAGE XML file named like an image (e.g. 0001.xml and 0001.jpg) becomes its transcription.', 'Text-, PDF-, Bild-, TEI- und PAGE-XML-Dateien. Eine wie ein Bild benannte PAGE-XML-Datei (z. B. 0001.xml und 0001.jpg) wird dessen Transkription.', 'Fichiers texte, PDF, image, TEI et PAGE XML. Un fichier PAGE XML nommé comme une image (p. ex. 0001.xml et 0001.jpg) en devient la transcription.'),
    'import.iiif_title': ('IIIF manifest (digitised manuscripts and prints)', 'IIIF-Manifest (digitalisierte Handschriften und Drucke)', 'Manifeste IIIF (manuscrits et imprimés numérisés)'),
    'import.iiif_lede': ("The chosen pages are downloaded as images and can then be read. Check the library's terms of use first.", 'Die gewählten Seiten werden als Bilder geladen und können dann gelesen werden. Prüfen Sie zuerst die Nutzungsbedingungen der Bibliothek.', "Les pages choisies sont téléchargées comme images puis peuvent être lues. Vérifiez d'abord les conditions d'utilisation de la bibliothèque."),
    'import.manifest': ('Manifest address', 'Adresse des Manifests', 'Adresse du manifeste'),
    'admin.title': ('Administration', 'Verwaltung', 'Administration'),
    'admin.disk': ('Free disk space', 'Freier Speicher', 'Espace disque libre'),
    'admin.llm_today': ('Model requests today', 'Modellanfragen heute', "Requêtes aux modèles aujourd'hui"),
    'admin.user': ('User', 'Person', 'Utilisateur'),
    'admin.since': ('Since', 'Seit', 'Depuis'),
    'admin.sources': ('Sources', 'Quellen', 'Sources'),
    'admin.files': ('Files', 'Dateien', 'Fichiers'),
    'admin.text': ('Text and history', 'Text und Verlauf', 'Texte et historique'),
    'admin.note': ("Read-only; nobody's sources are shown. To delete an account: <code>dhra user-delete NAME</code> on the server.", 'Nur lesend; es werden keine Quellen angezeigt. Konto löschen: <code>dhra user-delete NAME</code> auf dem Server.', "Lecture seule ; aucune source n'est affichée. Pour supprimer un compte : <code>dhra user-delete NOM</code> sur le serveur."),
    'tutorial.more_title': ('Importing, and searching by meaning', 'Importieren und nach Bedeutung suchen', 'Importer et chercher par le sens'),
    'tutorial.more_body': ('<a href="/import">Import</a> takes a ZIP of many files (PAGE XML from Transkribus or Kraken pairs with its image) or pages of a IIIF manifest. <a href="/meaning">Search by meaning</a>, where the operator has set it up, ranks similar passages across languages; treat the results as places to read, then cite from the source itself.', '<a href="/import">Import</a> nimmt ein ZIP mit vielen Dateien (PAGE XML aus Transkribus oder Kraken wird dem Bild zugeordnet) oder Seiten eines IIIF-Manifests. Die <a href="/meaning">Bedeutungssuche</a>, falls eingerichtet, reiht ähnliche Stellen über Sprachen hinweg; verstehen Sie die Treffer als Lesehinweise und zitieren Sie aus der Quelle selbst.', '<a href="/import">Importation</a> accepte un ZIP de nombreux fichiers (le PAGE XML de Transkribus ou Kraken est rattaché à son image) ou des pages d\'un manifeste IIIF. La <a href="/meaning">recherche par le sens</a>, si elle est configurée, classe des passages proches entre les langues ; prenez les résultats comme des pistes de lecture, puis citez la source elle-même.'),
}
for _index, _code in enumerate(("en", "de", "fr")):
    TRANSLATIONS[_code].update({key: values[_index] for key, values in _MORE.items()})


# --- projects, entities, archives, delivery --------------------------------
_TEAM = {
    'nav.entities': ('People, places, dates', 'Personen, Orte, Daten', 'Personnes, lieux, dates'),
    'projects.title': ('Projects', 'Projekte', 'Projets'),
    'projects.lede': ('A project is a shared corpus. Everything added while you work in it belongs to the project and is visible to its members. It stays if you leave or delete your account, unless you were the only member.', 'Ein Projekt ist ein gemeinsames Korpus. Alles, was Sie darin hinzufügen, gehört zum Projekt und ist für die Mitglieder sichtbar. Es bleibt, wenn Sie austreten oder Ihr Konto löschen, ausser Sie waren das einzige Mitglied.', 'Un projet est un corpus partagé. Tout ce que vous y ajoutez appartient au projet et est visible par ses membres. Cela reste si vous le quittez ou supprimez votre compte, sauf si vous étiez le seul membre.'),
    'projects.your_role': ('Role', 'Rolle', 'Rôle'),
    'projects.role_owner': ('owner', 'Leitung', 'responsable'),
    'projects.role_editor': ('editor', 'Mitarbeit', 'éditeur'),
    'projects.role_reader': ('reader', 'Lesen', 'lecteur'),
    'projects.open': ('Work in this project', 'In diesem Projekt arbeiten', 'Travailler dans ce projet'),
    'projects.open_tab': ('Open in a new tab (this tab only)', 'In neuem Tab öffnen (nur dieser Tab)', 'Ouvrir dans un nouvel onglet (cet onglet seulement)'),
    'source_role.title': ('Role of this source', 'Rolle dieser Quelle', 'Rôle de cette source'),
    'source_role.none': ('No role recorded. That does not mean the source is an original witness: nobody has said what it is.', 'Keine Rolle erfasst. Das heisst nicht, dass die Quelle ein Originalzeugnis ist: niemand hat gesagt, was sie ist.', "Aucun rôle enregistré. Cela ne veut pas dire que la source est un témoin original : personne n'a dit ce qu'elle est."),
    'source_role.clear': ('(no role)', '(keine Rolle)', '(aucun rôle)'),
    'source_role.satire': ('Satire', 'Satire', 'Satire'),
    'source_role.repeated_report': ('Repeats another report', 'Wiederholt einen anderen Bericht', 'Répète un autre rapport'),
    'source_role.secondary_summary': ('Secondary summary', 'Sekundäre Zusammenfassung', 'Résumé secondaire'),
    'source_role.transcription': ('Transcription of another text', 'Abschrift eines anderen Textes', "Transcription d'un autre texte"),
    'source_role.note': ('Note', 'Anmerkung', 'Remarque'),
    'source_role.save': ('Save role', 'Rolle speichern', 'Enregistrer le rôle'),
    'source_role.badge_title': ('Role recorded by a researcher for this source; it changes no status', 'Von einer Forscherin oder einem Forscher erfasste Rolle dieser Quelle; ändert keinen Status', 'Rôle enregistré par un chercheur pour cette source ; ne change aucun statut'),
    'source_role.explain': ("A person records the role; DHRA does not guess it from the words. It is shown wherever this source's passages appear and changes no status and no count.", 'Eine Person erfasst die Rolle; DHRA rät sie nicht aus dem Wortlaut. Sie erscheint überall, wo Stellen dieser Quelle gezeigt werden, und ändert weder Status noch Zählung.', "Une personne enregistre le rôle ; DHRA ne le devine pas d'après les mots. Il apparaît partout où les passages de cette source sont montrés et ne change ni statut ni compte."),
    'projects.who': ('User name or confirmed e-mail of an existing account', 'Benutzername oder E-Mail eines bestehenden Kontos', "Nom d'utilisateur ou e-mail d'un compte existant"),
    'projects.remove': ('remove', 'entfernen', 'retirer'),
    'projects.apply': ('Apply', 'Übernehmen', 'Appliquer'),
    'projects.danger': ('Delete content', 'Inhalte löschen', 'Supprimer du contenu'),
    'projects.erase': ('Delete this source for good', 'Quelle endgültig löschen', 'Supprimer définitivement la source'),
    'projects.confirm': ("Type the project's name", 'Projektnamen eingeben', 'Saisissez le nom du projet'),
    'projects.close': ('Delete the whole project', 'Ganzes Projekt löschen', 'Supprimer tout le projet'),
    'projects.leave': ('Leave', 'Austreten', 'Quitter'),
    'projects.new': ('New project', 'Neues Projekt', 'Nouveau projet'),
    'projects.name': ('Name', 'Name', 'Nom'),
    'projects.create': ('Create', 'Anlegen', 'Créer'),
    'projects.working_in': ('Project:', 'Projekt:', 'Projet :'),
    'projects.back': ('Back to my own corpus', 'Zurück zum eigenen Korpus', 'Retour à mon corpus'),
    'projects.bad_name': ('Give a name of at most 120 characters.', 'Geben Sie einen Namen mit höchstens 120 Zeichen an.', "Donnez un nom d'au plus 120 caractères."),
    'projects.too_many': ('You already lead the maximum number of projects.', 'Sie leiten bereits die Höchstzahl an Projekten.', 'Vous dirigez déjà le nombre maximal de projets.'),
    'projects.too_many_members': ('This project is full.', 'Dieses Projekt ist voll.', 'Ce projet est complet.'),
    'projects.last_owner': ('A project needs at least one owner.', 'Ein Projekt braucht mindestens eine Leitung.', "Un projet a besoin d'au moins un responsable."),
    'projects.no_account': ('No such account.', 'Kein solches Konto.', 'Aucun compte de ce nom.'),
    'projects.name_mismatch': ('The name does not match.', 'Der Name stimmt nicht.', 'Le nom ne correspond pas.'),
    'projects.unknown': ('No such project.', 'Kein solches Projekt.', 'Projet introuvable.'),
    'entities.title': ('People, places, dates', 'Personen, Orte, Daten', 'Personnes, lieux, dates'),
    'entities.lede': ('Only what a person has accepted, each with the passage it comes from. Open a source and ask the model for proposals.', 'Nur was ein Mensch angenommen hat, jeweils mit der Belegstelle. Öffnen Sie eine Quelle und bitten Sie das Modell um Vorschläge.', "Uniquement ce qu'une personne a accepté, avec le passage d'origine. Ouvrez une source et demandez des propositions au modèle."),
    'entities.timeline': ('Timeline', 'Zeitleiste', 'Chronologie'),
    'entities.places': ('Places', 'Orte', 'Lieux'),
    'entities.persons': ('People', 'Personen', 'Personnes'),
    'entities.none': ('Nothing accepted yet.', 'Noch nichts angenommen.', "Rien d'accepté pour l'instant."),
    'entities.map': ('map', 'Karte', 'carte'),
    'entities.propose': ('Ask the model for people, places and dates', 'Modell nach Personen, Orten und Daten fragen', 'Demander au modèle personnes, lieux et dates'),
    'entities.review': ('Review proposals', 'Vorschläge prüfen', 'Examiner les propositions'),
    'entities.review_lede': ('Tick what is right, correct the normalised form, and add coordinates for places if you know them. Quotations that are not in the text were already dropped.', 'Kreuzen Sie Richtiges an, korrigieren Sie die Normalform und ergänzen Sie bekannte Koordinaten. Zitate, die nicht im Text stehen, wurden bereits verworfen.', 'Cochez ce qui est juste, corrigez la forme normalisée et ajoutez les coordonnées connues. Les citations absentes du texte ont déjà été écartées.'),
    'entities.partial': ('Only the beginning of this long text was analysed.', 'Nur der Anfang dieses langen Textes wurde untersucht.', 'Seul le début de ce long texte a été analysé.'),
    'entities.kind_person': ('person', 'Person', 'personne'),
    'entities.kind_place': ('place', 'Ort', 'lieu'),
    'entities.kind_date': ('date', 'Datum', 'date'),
    'entities.value': ('Normalised form', 'Normalform', 'Forme normalisée'),
    'entities.point': ('latitude, longitude', 'Breite, Länge', 'latitude, longitude'),
    'entities.accept': ('Accept the ticked ones', 'Angekreuzte übernehmen', 'Accepter la sélection'),
    'entities.nothing': ('The model proposed nothing that stands in the text.', 'Das Modell hat nichts vorgeschlagen, was im Text steht.', "Le modèle n'a rien proposé qui figure dans le texte."),
    'archives.title': ('Zenodo and Zotero', 'Zenodo und Zotero', 'Zenodo et Zotero'),
    'archives.zenodo_lede': ('Without a file name: the title, description and file list of one record. With a file name: that one file (up to 100 MB). Nothing is fetched before you approve the exact request.', 'Ohne Dateinamen: Titel, Beschreibung und Dateiliste eines Datensatzes. Mit Dateinamen: diese eine Datei (bis 100 MB). Vor Ihrer Genehmigung der genauen Anfrage wird nichts geladen.', "Sans nom de fichier : titre, description et liste des fichiers d'une notice. Avec un nom : ce seul fichier (jusqu'à 100 Mo). Rien n'est récupéré avant approbation de la requête exacte."),
    'archives.record': ('Record number', 'Datensatznummer', 'Numéro de notice'),
    'archives.preview': ('Show the request', 'Anfrage anzeigen', 'Afficher la requête'),
    'archives.confirm': ('DHRA would do exactly this:', 'DHRA würde genau dies tun:', 'DHRA ferait exactement ceci :'),
    'archives.approve': ('Approve', 'Genehmigen', 'Approuver'),
    'archives.deny': ('Decline', 'Ablehnen', 'Refuser'),
    'archives.acquired': ('The record was added to your sources.', 'Der Datensatz wurde zu Ihren Quellen hinzugefügt.', 'La notice a été ajoutée à vos sources.'),
    'archives.declined': ('Declined; nothing was fetched.', 'Abgelehnt; nichts wurde geladen.', "Refusé ; rien n'a été récupéré."),
    'archives.zotero_lede': ('Reads up to 50 records (titles, abstracts, authors, dates). Nothing is written to Zotero and the key is not stored.', 'Liest bis zu 50 Einträge (Titel, Abstracts, Autoren, Daten). Nichts wird nach Zotero geschrieben, der Schlüssel wird nicht gespeichert.', "Lit jusqu'à 50 notices (titres, résumés, auteurs, dates). Rien n'est écrit dans Zotero et la clé n'est pas conservée."),
    'archives.user_library': ('my library', 'meine Bibliothek', 'ma bibliothèque'),
    'archives.group_library': ('group library', 'Gruppenbibliothek', 'bibliothèque de groupe'),
    'archives.library_id': ('Library id', 'Bibliotheks-ID', 'Identifiant de bibliothèque'),
    'archives.start': ('Skip the first', 'Überspringen', 'Ignorer les premières'),
    'archives.zotero_done': ('{added} added, {known} already there, {seen} records read.', '{added} hinzugefügt, {known} schon vorhanden, {seen} Einträge gelesen.', '{added} ajoutées, {known} déjà présentes, {seen} notices lues.'),
    'archives.zotero_export': ('Download your sources as Zotero JSON', 'Quellen als Zotero-JSON herunterladen', 'Télécharger vos sources en JSON Zotero'),
    'archives.mail_report': ('Send me this report by e-mail', 'Diesen Bericht per E-Mail senden', "M'envoyer ce rapport par e-mail"),
    'archives.mail_sent': ('The report was sent to your address.', 'Der Bericht wurde an Ihre Adresse gesendet.', 'Le rapport a été envoyé à votre adresse.'),
    'archives.mail_failed': ('The mail could not be sent.', 'Die E-Mail konnte nicht gesendet werden.', "L'e-mail n'a pas pu être envoyé."),
    'tutorial.team_title': ('Projects, people and places, archives', 'Projekte, Personen und Orte, Archive', 'Projets, personnes et lieux, archives'),
    'tutorial.team_body': ('With an account, <a href="/projects">Projects</a> gives you a shared corpus with owners, editors and readers. On a source, ask the model for people, places and dates, accept what is right, and see the <a href="/entities">timeline and places</a> (GeoJSON for any map tool). <a href="/archives">Zenodo and Zotero</a> brings in records. The events report can be mailed to your address.', 'Mit Konto bieten <a href="/projects">Projekte</a> ein gemeinsames Korpus mit Leitung, Mitarbeit und Lesenden. Bitten Sie an einer Quelle das Modell um Personen, Orte und Daten, übernehmen Sie Richtiges und sehen Sie <a href="/entities">Zeitleiste und Orte</a> (GeoJSON für jedes Kartenwerkzeug). <a href="/archives">Zenodo und Zotero</a> holt Einträge. Der Veranstaltungsbericht lässt sich per E-Mail senden.', 'Avec un compte, <a href="/projects">Projets</a> offre un corpus partagé avec responsables, éditeurs et lecteurs. Sur une source, demandez au modèle personnes, lieux et dates, acceptez ce qui est juste et consultez la <a href="/entities">chronologie et les lieux</a> (GeoJSON pour tout outil cartographique). <a href="/archives">Zenodo et Zotero</a> importe des notices. Le rapport d\'événements peut vous être envoyé par e-mail.'),
}
for _index, _code in enumerate(("en", "de", "fr")):
    TRANSLATIONS[_code].update({key: values[_index] for key, values in _TEAM.items()})


# --- Gemini connections, Zenodo files ---------------------------------------
_EXTRA = {
    "conn.kind_gemini": ("Gemini (Google), e.g. Neon", "Gemini (Google), z. B. Neon", "Gemini (Google), p. ex. Neon"),
    "archives.filename": ("File name (optional)", "Dateiname (optional)", "Nom du fichier (facultatif)"),
    "archives.token": ("Your Zenodo token (only for restricted records; not stored)", "Ihr Zenodo-Token (nur für beschränkte Datensätze; wird nicht gespeichert)", "Votre jeton Zenodo (notices restreintes seulement ; non conservé)"),
}
for _index, _code in enumerate(("en", "de", "fr")):
    TRANSLATIONS[_code].update({key: values[_index] for key, values in _EXTRA.items()})


# --- compliance assistant ----------------------------------------------------
_COMPLIANCE = {
    'compliance.nav': ('Compliance (this server)', 'Compliance (dieser Server)', 'Conformité (ce serveur)'),
    'compliance.title': ('Swiss compliance assistant (DSG / DSA)', 'Compliance-Assistent (DSG / DSA)', 'Assistant de conformité (LPD / DSA)'),
    'compliance.lede': ("Answers with the passages it relies on, from this installation's own copy of the assistant. Your question is sent to that service and its language models. Answers come in English or German.", 'Antworten mit den zugrunde liegenden Textstellen, aus der eigenen Kopie des Assistenten dieser Installation. Ihre Frage geht an diesen Dienst und seine Sprachmodelle. Antworten auf Deutsch oder Englisch.', "Réponses avec les passages sur lesquels elles s'appuient, fournies par la copie de l'assistant propre à cette installation. Votre question est transmise à ce service et à ses modèles. Réponses en anglais ou en allemand."),
    'compliance.not_advice': ('Information, not legal advice. Check the original text before relying on an answer.', 'Information, keine Rechtsberatung. Prüfen Sie den Originaltext, bevor Sie sich auf eine Antwort stützen.', 'Information, pas un conseil juridique. Vérifiez le texte original avant de vous fier à une réponse.'),
    'compliance.law': ('Law', 'Gesetz', 'Loi'),
    'compliance.dsg': ('Swiss Data Protection Act (DSG)', 'Datenschutzgesetz (DSG)', 'Loi suisse sur la protection des données (LPD)'),
    'compliance.dsa': ('EU Digital Services Act (DSA)', 'EU Digital Services Act (DSA)', 'Règlement européen sur les services numériques (DSA)'),
    'compliance.question': ('Question', 'Frage', 'Question'),
    'compliance.ask': ('Ask', 'Fragen', 'Demander'),
    'compliance.model': ('Answered by', 'Beantwortet von', 'Réponse de'),
    'compliance.sources': ('Passages used', 'Verwendete Textstellen', 'Passages utilisés'),
    'compliance.original': ('Original source', 'Originalquelle', 'Source originale'),
    'compliance.length': ('Write a question of 3 to 2000 characters.', 'Schreiben Sie eine Frage mit 3 bis 2000 Zeichen.', 'Écrivez une question de 3 à 2000 caractères.'),
    'compliance.down': ('The compliance service did not answer. If it uses a university model, check the network connection.', 'Der Compliance-Dienst hat nicht geantwortet. Prüfen Sie die Netzverbindung zum Universitätsmodell.', "Le service de conformité n'a pas répondu. Vérifiez la connexion au réseau universitaire."),
    'compliance.busy': ('The compliance service is busy; try again in a few minutes.', 'Der Compliance-Dienst ist ausgelastet; versuchen Sie es in einigen Minuten erneut.', 'Le service de conformité est occupé ; réessayez dans quelques minutes.'),
}
for _index, _code in enumerate(("en", "de", "fr")):
    TRANSLATIONS[_code].update({key: values[_index] for key, values in _COMPLIANCE.items()})


# Help text for the two user-facing access channels. MCP remains an
# integration surface, and a local CLI does not connect to the hosted demo.
_ACCESS_HELP = {
    'access.heading': ('Two ways to use DHRA', 'Zwei Wege zu DHRA', 'Deux façons d’utiliser DHRA'),
    'access.web_title': ('Web browser', 'Webbrowser', 'Navigateur web'),
    'access.web_body': (
        'Use the hosted demo without installing software. It is shared, temporary and unsuitable for confidential sources.',
        'Nutzen Sie die gehostete Demo ohne Installation. Sie ist gemeinsam genutzt, vorübergehend und nicht für vertrauliche Quellen geeignet.',
        'Utilisez la démo hébergée sans installer de logiciel. Elle est partagée, temporaire et inadaptée aux sources confidentielles.',
    ),
    'access.web_cta': ('Open the web demo', 'Web-Demo öffnen', 'Ouvrir la démo web'),
    'access.terminal_title': ('Terminal / command line', 'Terminal / Kommandozeile', 'Terminal / ligne de commande'),
    'access.terminal_body': (
        'Install DHRA from the source repository to run scriptable commands against a store on your computer or server.',
        'Installieren Sie DHRA aus dem Quellcode, um skriptfähige Befehle mit einem Store auf Ihrem Rechner oder Server auszuführen.',
        'Installez DHRA depuis le dépôt source pour exécuter des commandes automatisables sur un corpus de votre ordinateur ou serveur.',
    ),
    'access.terminal_cta': ('Installation and source code', 'Installation und Quellcode', 'Installation et code source'),
    'access.brochure': ('Download brochure (PDF)', 'Broschüre herunterladen (PDF)', 'Télécharger la brochure (PDF)'),
    'access.store_note': (
        'Web and terminal use the same corpus only when both can access the same store directory. A local terminal does not sync with the hosted demo. MCP is an additional integration for agents.',
        'Web und Terminal nutzen nur dann dasselbe Korpus, wenn beide auf dasselbe Store-Verzeichnis zugreifen. Ein lokales Terminal synchronisiert sich nicht mit der gehosteten Demo. MCP ist eine zusätzliche Schnittstelle für Agenten.',
        'Le web et le terminal partagent un corpus seulement s’ils accèdent au même dossier de stockage. Un terminal local ne se synchronise pas avec la démo hébergée. MCP est une interface supplémentaire pour les agents.',
    ),
    'access.feedback_heading': ('Feedback and bug reports', 'Rückmeldungen und Fehlermeldungen', 'Avis et signalement d’erreurs'),
    'access.feedback_body': (
        'Send platform feedback and error reports to the contact address below. Include the page, what you tried and the error message; do not email confidential source material.',
        'Senden Sie Rückmeldungen und Fehlermeldungen an die folgende Adresse. Nennen Sie Seite, Aktion und Fehlermeldung; senden Sie keine vertraulichen Quellen per E-Mail.',
        'Envoyez vos avis et signalements à l’adresse ci-dessous. Indiquez la page, l’action et le message d’erreur ; n’envoyez pas de sources confidentielles par e-mail.',
    ),
    'tutorial.lede': (
        'DHRA keeps claims traceable to sources. Use the hosted web demo without installing anything, or install the terminal tool for local, scriptable work.',
        'DHRA macht Aussagen bis zu ihren Quellen nachvollziehbar. Nutzen Sie die gehostete Web-Demo ohne Installation oder installieren Sie das Terminalwerkzeug für lokale, skriptfähige Arbeit.',
        'DHRA relie les affirmations à leurs sources. Utilisez la démo web hébergée sans installation, ou installez l’outil en ligne de commande pour travailler localement.',
    ),
    'tutorial.terminal_body': (
        'The CLI remains available. Set --store or DHRA_STORE_DIR to the store directory on the computer or server where the commands run:',
        'Die CLI ist weiterhin verfügbar. Geben Sie mit --store oder DHRA_STORE_DIR das Store-Verzeichnis auf dem Rechner oder Server der Befehle an:',
        'La CLI reste disponible. Indiquez avec --store ou DHRA_STORE_DIR le dossier de stockage sur l’ordinateur ou le serveur qui exécute les commandes :',
    ),
    'documentation_page.body': (
        '<p>DHRA has two main user access channels: a hosted web interface that needs no local installation, and an installable terminal tool for local or server use. <a href="/tutorial">Getting started</a> explains both. MCP is an additional agent integration.</p>',
        '<p>DHRA hat zwei Hauptzugänge: eine gehostete Weboberfläche ohne lokale Installation und ein installierbares Terminalwerkzeug für Rechner oder Server. <a href="/tutorial">Erste Schritte</a> erklärt beide. MCP ist eine zusätzliche Schnittstelle für Agenten.</p>',
        '<p>DHRA propose deux accès principaux : une interface web hébergée sans installation locale et un outil de terminal à installer sur ordinateur ou serveur. <a href="/tutorial">Prise en main</a> explique les deux. MCP est une interface supplémentaire pour les agents.</p>',
    ),
    'documentation_page.cli_note': (
        'These commands operate on the store directory supplied with --store or DHRA_STORE_DIR.',
        'Diese Befehle arbeiten mit dem über --store oder DHRA_STORE_DIR angegebenen Store-Verzeichnis.',
        'Ces commandes utilisent le dossier de stockage indiqué par --store ou DHRA_STORE_DIR.',
    ),
}
for _index, _code in enumerate(("en", "de", "fr")):
    TRANSLATIONS[_code].update({key: values[_index] for key, values in _ACCESS_HELP.items()})


# --- claim comparison (feature A) --------------------------------------------
_COMPARE = {
    'compare.title': ('Why did this assessment change?', 'Warum hat sich diese Bewertung geändert?', 'Pourquoi cette évaluation a-t-elle changé ?'),
    'compare.link': ('Compare two assessments', 'Zwei Bewertungen vergleichen', 'Comparer deux évaluations'),
    'compare.lede': ('Read-only: nothing is recorded by looking. Automatic notes are shown apart from what a researcher wrote.', 'Nur lesend: Ansehen speichert nichts. Automatische Notizen stehen getrennt von dem, was Forschende geschrieben haben.', "Lecture seule : consulter n'enregistre rien. Les notes automatiques sont séparées de ce qu'a écrit un chercheur."),
    'compare.before': ('Earlier assessment', 'Frühere Bewertung', 'Évaluation antérieure'),
    'compare.after': ('Later assessment', 'Spätere Bewertung', 'Évaluation postérieure'),
    'compare.go': ('Compare', 'Vergleichen', 'Comparer'),
    'compare.single': ('This claim has been assessed only once, so there is nothing to compare yet.', 'Diese Aussage wurde erst einmal bewertet; es gibt noch nichts zu vergleichen.', "Cette affirmation n'a été évaluée qu'une fois ; il n'y a encore rien à comparer."),
    'compare.review': ('This claim should be looked at again:', 'Diese Aussage sollte erneut geprüft werden:', 'Cette affirmation devrait être réexaminée :'),
    'compare.status_changed': ('The status changed.', 'Der Status hat sich geändert.', 'Le statut a changé.'),
    'compare.status_same': ('The status is the same; check the evidence and reasoning.', 'Der Status ist gleich; prüfen Sie Belege und Begründung.', 'Le statut est identique ; vérifiez les preuves et la justification.'),
    'compare.text_changed': ('The wording changed.', 'Die Formulierung hat sich geändert.', 'La formulation a changé.'),
    'compare.text_same': ('The wording is the same.', 'Die Formulierung ist gleich.', 'La formulation est identique.'),
    'compare.claim_text': ('Claim', 'Aussage', 'Affirmation'),
    'compare.status': ('Status', 'Status', 'Statut'),
    'compare.corpus': ('Corpus version recorded', 'Erfasste Korpusversion', 'Version du corpus enregistrée'),
    'compare.absence': ('Search scope (not found is not evidence of absence)', 'Suchbereich (nicht gefunden ist kein Beleg für Abwesenheit)', "Portée de la recherche (non trouvé ne prouve pas l'absence)"),
    'compare.reasoning': ('Reasoning', 'Begründung', 'Justification'),
    'compare.rule': ('Rule applied', 'Angewandte Regel', 'Règle appliquée'),
    'compare.rule_version': ('Rule version', 'Regelversion', 'Version de la règle'),
    'compare.premises': ('Premises', 'Prämissen', 'Prémisses'),
    'compare.independence': ('Independence verdicts', 'Unabhängigkeitsurteile', "Verdicts d'indépendance"),
    'compare.judgements': ("Researcher's independence judgements", 'Unabhängigkeitsurteile der Forschenden', "Jugements d'indépendance du chercheur"),
    'compare.removal_reason': ('Reason for removing evidence', 'Grund für entfernte Belege', 'Raison du retrait de preuves'),
    'compare.automatic_note': ("Automatic note (not a researcher's reason)", 'Automatische Notiz (keine Begründung von Forschenden)', "Note automatique (pas la raison d'un chercheur)"),
    'compare.actor': ('Recorded by', 'Erfasst von', 'Enregistré par'),
    'compare.not_recorded': ('not recorded', 'nicht erfasst', 'non enregistré'),
    'compare.withdrawn': ('withdrawn', 'zurückgezogen', 'retiré'),
    'compare.erased': ('erased with its source', 'mit der Quelle gelöscht', 'effacé avec sa source'),
    'compare.evidence': ('Evidence', 'Belege', 'Preuves'),
    'compare.no_lineage': ('Passages are matched by exact position only. Across different transcriptions no link is assumed, so a passage may appear as removed and added.', 'Textstellen werden nur nach exakter Position zugeordnet. Zwischen verschiedenen Transkriptionen wird keine Verbindung angenommen; eine Stelle kann daher als entfernt und hinzugefügt erscheinen.', "Les passages ne sont associés que par position exacte. Entre transcriptions différentes, aucun lien n'est supposé : un passage peut donc apparaître retiré puis ajouté."),
    'compare.added': ('Added', 'Hinzugefügt', 'Ajoutés'),
    'compare.removed': ('Removed', 'Entfernt', 'Retirés'),
    'compare.role_changed': ('Role changed at the same place', 'Rolle an derselben Stelle geändert', 'Rôle modifié au même endroit'),
    'compare.unchanged': ('Unchanged', 'Unverändert', 'Inchangés'),
    'compare.none_in_group': ('None.', 'Keine.', 'Aucun.'),
    'compare.unavailable': ('Text not available (the source or its transcription is no longer in this store).', 'Text nicht verfügbar (die Quelle oder ihre Transkription ist nicht mehr in diesem Speicher).', "Texte indisponible (la source ou sa transcription n'est plus dans ce stockage)."),
    'compare.excluded': ('(source currently excluded)', '(Quelle derzeit ausgeschlossen)', '(source actuellement exclue)'),
    "runs.version": ("searched against corpus version", "durchsucht in Korpusversion", "recherché dans la version du corpus"),
    "runs.version_not_recorded": ("corpus version not recorded", "Korpusversion nicht erfasst", "version du corpus non enregistrée"),
    "compare.chains": ("Recorded transmission chains", "Erfasste Überlieferungsketten", "Chaînes de transmission enregistrées"),
    "review.decision_uncertain": ("uncertain", "unklar", "incertain"),
    "nav.support": ("Citation support", "Beleg-Prüfung", "Soutien des citations"),
    "nav.missed": ("Miss audit", "Fehlende Treffer", "Résultats manqués"),
    "nav.table": ("Extraction table", "Extraktionstabelle", "Tableau d'extraction"),
    "nav.flow": ("Flow and status", "Ablauf und Stand", "Flux et état"),
    "flow.title": ("Flow and status", "Ablauf und Stand", "Flux et état"),
    "flow.lede": ("Counts come from the event log. Erased records are in no count.", "Die Zahlen stammen aus dem Ereignisprotokoll. Gelöschte Einträge zählen nirgends mit.", "Les chiffres viennent du journal d'événements. Les enregistrements effacés ne comptent nulle part."),
    "flow.steps": ("First steps", "Erste Schritte", "Premières étapes"),
    "flow.step_topic_and_language": ("Topic and language", "Thema und Sprache", "Sujet et langue"),
    "flow.step_add_sources": ("Add sources", "Quellen hinzufügen", "Ajouter des sources"),
    "flow.step_search_and_discover": ("Search and discovery (coverage is limited to the searches made)", "Suche und Entdeckung (die Abdeckung beschränkt sich auf die gemachten Suchen)", "Recherche et découverte (la couverture se limite aux recherches faites)"),
    "flow.step_screening": ("Screening decisions (made by a person)", "Sichtungsentscheide (von einer Person)", "Décisions de tri (prises par une personne)"),
    "flow.step_citation_check": ("Citation and claim check (unchecked stays \"not assessed\")", "Beleg- und Aussagenprüfung (Ungeprüftes bleibt \"nicht bewertet\")", "Contrôle des citations (le non vérifié reste \"non évalué\")"),
    "flow.step_export_and_flow": ("Export and flow summary", "Export und Ablaufübersicht", "Export et synthèse du flux"),
    "flow.state_done": ("done", "erledigt", "fait"),
    "flow.state_waiting": ("waiting", "ausstehend", "en attente"),
    "flow.state_skipped": ("skipped", "übersprungen", "ignoré"),
    "flow.status": ("At a glance", "Auf einen Blick", "En un coup d'œil"),
    "flow.processed": ("Sources processed", "Verarbeitete Quellen", "Sources traitées"),
    "flow.waiting": ("Decisions waiting", "Offene Entscheide", "Décisions en attente"),
    "flow.rejected": ("Records rejected", "Abgelehnte Einträge", "Enregistrements rejetés"),
    "flow.counts": ("Records", "Einträge", "Enregistrements"),
    "flow.identified": ("Identified", "Erfasst", "Identifiés"),
    "flow.included": ("Included", "Einbezogen", "Inclus"),
    "flow.excluded": ("Excluded", "Ausgeschlossen", "Exclus"),
    "flow.access": ("Access problems", "Zugangsprobleme", "Problèmes d'accès"),
    "flow.assessed": ("Cited by an assessed claim", "Von einer bewerteten Aussage zitiert", "Cités par une affirmation évaluée"),
    "flow.queries": ("Searches run", "Durchgeführte Suchen", "Recherches effectuées"),
    "flow.sum_note": ("Identified = included + excluded + access problems. If the log contradicts itself, no summary is shown.", "Erfasst = einbezogen + ausgeschlossen + Zugangsprobleme. Widerspricht sich das Protokoll, wird keine Übersicht gezeigt.", "Identifiés = inclus + exclus + problèmes d'accès. Si le journal se contredit, aucune synthèse n'est affichée."),
    "flow.inconsistent": ("No summary: the log contradicts itself.", "Keine Übersicht: Das Protokoll widerspricht sich.", "Pas de synthèse : le journal se contredit."),
    "flow.screening": ("Literature screening", "Literatursichtung", "Tri de la littérature"),
    "flow.screening_note": ("Only a person's recorded decision counts. A model's suggestion is never counted.", "Nur der erfasste Entscheid einer Person zählt. Ein Modellvorschlag wird nie gezählt.", "Seule la décision enregistrée d'une personne compte. La suggestion d'un modèle n'est jamais comptée."),
    "flow.package": ("Text package for analysis tools", "Textpaket für Analysewerkzeuge", "Paquet de textes pour outils d'analyse"),
    "flow.package_help": ("One text file per source and a metadata table, made on this server. Locked, excluded and erased sources are left out; unknown quality is marked \"not recorded\". The column names were not checked against any tool's documentation.", "Eine Textdatei pro Quelle und eine Metadatentabelle, auf diesem Server erstellt. Gesperrte, ausgeschlossene und gelöschte Quellen fehlen; unbekannte Qualität steht als \"nicht erfasst\". Die Spaltennamen wurden nicht mit der Dokumentation eines Werkzeugs abgeglichen.", "Un fichier texte par source et un tableau de métadonnées, créés sur ce serveur. Les sources verrouillées, exclues et effacées sont omises ; la qualité inconnue est notée \"non enregistré\". Les noms de colonnes n'ont pas été vérifiés dans la documentation d'un outil."),
    "flow.download": ("Download package (zip)", "Paket herunterladen (zip)", "Télécharger le paquet (zip)"),
    "missed.title": ("Miss audit", "Fehlende Treffer prüfen", "Contrôle des résultats manqués"),
    "missed.lede": ("Compares what the exact words find with what words and meaning together find.", "Vergleicht, was die genauen Wörter finden, mit dem, was Wörter und Bedeutung zusammen finden.", "Compare ce que trouvent les mots exacts avec ce que trouvent les mots et le sens ensemble."),
    "missed.query": ("Search", "Suche", "Recherche"),
    "missed.go": ("Compare", "Vergleichen", "Comparer"),
    "missed.statement": ("A difference between the methods does not mean a passage supports or contradicts a claim. A search that finds nothing is not evidence that nothing exists.", "Ein Unterschied zwischen den Methoden heisst nicht, dass eine Stelle eine Aussage stützt oder widerlegt. Eine Suche ohne Treffer ist kein Beleg dafür, dass nichts existiert.", "Une différence entre les méthodes ne signifie pas qu'un passage soutient ou contredit une affirmation. Une recherche sans résultat ne prouve pas que rien n'existe."),
    "missed.words_only": ("Only the word search took part; no meaning search is set up here.", "Nur die Wortsuche war beteiligt; hier ist keine Bedeutungssuche eingerichtet.", "Seule la recherche par mots a participé ; aucune recherche par sens n'est configurée ici."),
    "missed.neither": ("Neither method found anything. That says something about this search, not about the sources.", "Keine der Methoden fand etwas. Das sagt etwas über diese Suche aus, nicht über die Quellen.", "Aucune méthode n'a rien trouvé. Cela concerne cette recherche, pas les sources."),
    "missed.only_literal": ("Found only by exact words", "Nur durch genaue Wörter gefunden", "Trouvés seulement par mots exacts"),
    "missed.only_hybrid": ("Found only with meaning added", "Nur mit Bedeutung gefunden", "Trouvés seulement avec le sens"),
    "missed.both": ("Found by both", "Von beiden gefunden", "Trouvés par les deux"),
    "table.title": ("Extraction table", "Extraktionstabelle", "Tableau d'extraction"),
    "table.lede": ("Every value is tied to a place in a source. An empty cell means nothing is recorded; nothing is guessed.", "Jeder Wert ist an eine Stelle in einer Quelle gebunden. Eine leere Zelle heisst: nichts erfasst; es wird nichts geraten.", "Chaque valeur est liée à un endroit d'une source. Une cellule vide signifie que rien n'est enregistré ; rien n'est deviné."),
    "table.columns": ("Columns, one per line as name:kind", "Spalten, eine pro Zeile als name:art", "Colonnes, une par ligne sous la forme nom:genre"),
    "table.columns_help": ("Kinds: text or date. A date takes YYYY, YYYY-MM or YYYY-MM-DD and is checked by a fixed rule.", "Arten: text oder date. Ein Datum hat die Form JJJJ, JJJJ-MM oder JJJJ-MM-TT und wird nach fester Regel geprüft.", "Genres : text ou date. Une date prend la forme AAAA, AAAA-MM ou AAAA-MM-JJ et est vérifiée par une règle fixe."),
    "table.save_columns": ("Save columns", "Spalten speichern", "Enregistrer les colonnes"),
    "table.source": ("Source", "Quelle", "Source"),
    "table.column": ("Column", "Spalte", "Colonne"),
    "table.value": ("Value", "Wert", "Valeur"),
    "table.place": ("Place in the source", "Stelle in der Quelle", "Endroit dans la source"),
    "table.is_proposal": ("This value was proposed by a model", "Dieser Wert wurde von einem Modell vorgeschlagen", "Cette valeur a été proposée par un modèle"),
    "table.proposal": ("model proposal", "Modellvorschlag", "proposition d'un modèle"),
    "table.approved_by": ("approved by", "bestätigt von", "approuvé par"),
    "table.approve": ("Approve this value", "Diesen Wert bestätigen", "Approuver cette valeur"),
    "table.add_cell": ("Add a value", "Wert hinzufügen", "Ajouter une valeur"),
    "table.save_cell": ("Save value", "Wert speichern", "Enregistrer la valeur"),
    "table.csv": ("Download CSV", "CSV herunterladen", "Télécharger le CSV"),
    "table.csv_note": ("Unapproved model proposals and locked sources are not included.", "Nicht bestätigte Modellvorschläge und gesperrte Quellen sind nicht enthalten.", "Les propositions de modèle non approuvées et les sources verrouillées ne sont pas incluses."),
    "support.title": ("Does the passage support the sentence?", "Stützt die Stelle den Satz?", "Le passage soutient-il la phrase ?"),
    "support.lede": ("Only a person can mark support as confirmed. A model can only suggest, and only when it quotes the passage word for word.", "Nur eine Person kann Unterstützung bestätigen. Ein Modell kann nur vorschlagen, und nur wenn es die Stelle wörtlich zitiert.", "Seule une personne peut confirmer un soutien. Un modèle ne peut que suggérer, et seulement s'il cite le passage mot pour mot."),
    "support.sentence": ("Sentence", "Satz", "Phrase"),
    "support.place": ("Cited place", "Zitierte Stelle", "Endroit cité"),
    "support.use_model": ("Ask the model for a suggestion", "Das Modell um einen Vorschlag bitten", "Demander une suggestion au modèle"),
    "support.check": ("Check", "Prüfen", "Vérifier"),
    "support.human": ("Support confirmed by a person", "Von einer Person bestätigte Unterstützung", "Soutien confirmé par une personne"),
    "support.model": ("Model suggestion: appears to support (not confirmed)", "Modellvorschlag: scheint zu stützen (nicht bestätigt)", "Suggestion du modèle : semble soutenir (non confirmé)"),
    "support.none": ("No support or unclear", "Keine Unterstützung oder unklar", "Pas de soutien ou peu clair"),
    "support.no_model_asked": ("No model was asked; this is not \"no support\".", "Es wurde kein Modell gefragt; das heißt nicht \"keine Unterstützung\".", "Aucun modèle n'a été interrogé ; ce n'est pas « pas de soutien »."),
    "support.no_model_configured": ("No model is set up here, so no suggestion could be made. Nothing was recorded.", "Hier ist kein Modell eingerichtet, daher gab es keinen Vorschlag. Nichts wurde gespeichert.", "Aucun modèle n'est configuré ici ; aucune suggestion n'a été faite. Rien n'a été enregistré."),
    "support.not_assessed": ("Not assessed (this is not the same as no support)", "Nicht bewertet (das ist nicht dasselbe wie keine Unterstützung)", "Non évalué (ce n'est pas la même chose que l'absence de soutien)"),
    "support.your_decision": ("Your decision", "Ihr Entscheid", "Votre décision"),
    "support.yes": ("The passage supports the sentence", "Die Stelle stützt den Satz", "Le passage soutient la phrase"),
    "support.no": ("It does not", "Sie stützt ihn nicht", "Il ne la soutient pas"),
    "support.note": ("Note", "Notiz", "Note"),
    "support.record": ("Record decision", "Entscheid festhalten", "Enregistrer la décision"),
    "review.decided_by": ("Decided by", "Entschieden von", "Décidé par"),
    "review.history": ("Earlier decisions", "Frühere Entscheide", "Décisions antérieures"),
    "review.suggested": ("A model suggested:", "Ein Modell schlug vor:", "Un modèle a suggéré :"),
    "review.suggestion_note": ("not a decision; it is not counted", "kein Entscheid; wird nicht mitgezählt", "pas une décision ; non comptée"),
    "review.suggest": ("Ask a model for a suggestion", "Ein Modell um einen Vorschlag bitten", "Demander une suggestion à un modèle"),
    "roles.choose": ("Who are you working as?", "In welcher Rolle arbeiten Sie?", "En quel rôle travaillez-vous ?"),
    "roles.choose_help": ("This only changes what the home page shows first. Every page stays open to everyone, and you can change it at any time.", "Das ändert nur, was die Startseite zuerst zeigt. Alle Seiten bleiben für alle offen, und Sie können es jederzeit ändern.", "Cela ne change que ce que la page d'accueil montre en premier. Toutes les pages restent ouvertes à tous, et vous pouvez changer à tout moment."),
    "roles.student": ("Student", "Studierende", "Étudiant"),
    "roles.student_help": ("Add a source, ask questions and see the passage behind every answer.", "Eine Quelle hinzufügen, Fragen stellen und die Stelle hinter jeder Antwort sehen.", "Ajouter une source, poser des questions et voir le passage derrière chaque réponse."),
    "roles.researcher": ("Researcher", "Forschende", "Chercheur"),
    "roles.researcher_help": ("Build a corpus, find and screen literature, record claims and export your work.", "Ein Korpus aufbauen, Literatur finden und sichten, Aussagen festhalten und Ergebnisse exportieren.", "Constituer un corpus, trouver et trier la littérature, consigner des affirmations et exporter votre travail."),
    "roles.educator": ("Educator", "Lehrende", "Enseignant"),
    "roles.educator_help": ("Prepare course material, set exercises and share a project with students.", "Kursmaterial vorbereiten, Übungen stellen und ein Projekt mit Studierenden teilen.", "Préparer le matériel de cours, proposer des exercices et partager un projet avec les étudiants."),
    "roles.your_path": ("Your path", "Ihr Weg", "Votre parcours"),
    "roles.all_pages": ("Every page is still in the menu.", "Alle Seiten bleiben im Menü.", "Toutes les pages restent dans le menu."),
    "roles.change": ("Change role", "Rolle wechseln", "Changer de rôle"),
    "roles.step_add_source": ("Add a source (text, PDF or file)", "Eine Quelle hinzufügen (Text, PDF oder Datei)", "Ajouter une source (texte, PDF ou fichier)"),
    "roles.step_ask": ("Ask a question about your sources", "Eine Frage zu Ihren Quellen stellen", "Poser une question sur vos sources"),
    "roles.step_search": ("Search the passages themselves", "Die Stellen selbst durchsuchen", "Rechercher dans les passages eux-mêmes"),
    "roles.step_check": ("Check that a citation supports a sentence", "Prüfen, ob ein Beleg einen Satz stützt", "Vérifier qu'une citation soutient une phrase"),
    "roles.step_claims": ("Record and compare claims", "Aussagen festhalten und vergleichen", "Consigner et comparer des affirmations"),
    "roles.step_exercises": ("Exercises and teaching material", "Übungen und Lehrmaterial", "Exercices et matériel pédagogique"),
    "roles.step_sources": ("Build and review your corpus", "Ihr Korpus aufbauen und prüfen", "Constituer et examiner votre corpus"),
    "roles.step_discover": ("Find literature", "Literatur finden", "Trouver de la littérature"),
    "roles.step_screen": ("Screen literature with recorded reasons", "Literatur mit festgehaltenen Gründen sichten", "Trier la littérature avec des raisons consignées"),
    "roles.step_table": ("Extract values into a table", "Werte in eine Tabelle übernehmen", "Extraire des valeurs dans un tableau"),
    "roles.step_flow": ("See the flow and status of your work", "Ablauf und Stand Ihrer Arbeit sehen", "Voir le flux et l'état de votre travail"),
    "roles.step_export": ("Export in standard formats", "In Standardformaten exportieren", "Exporter dans des formats standard"),
    "roles.step_slides": ("Draft slides from your sources", "Folien aus Ihren Quellen entwerfen", "Rédiger des diapositives à partir de vos sources"),
    "roles.step_share": ("Share a project with students", "Ein Projekt mit Studierenden teilen", "Partager un projet avec les étudiants"),
    "roles.step_examples": ("Use claims as worked examples", "Aussagen als Beispiele verwenden", "Utiliser des affirmations comme exemples"),
}
for _index, _code in enumerate(("en", "de", "fr")):
    TRANSLATIONS[_code].update({key: values[_index] for key, values in _COMPARE.items()})


# Italian is complete in its own file rather than a fourth column in the tables above.
TRANSLATIONS["it"] = IT


for _language, _texts in SCHOLARSHIP.items():
    TRANSLATIONS[_language].update(_texts)


def translate(lang: str, key: str, **kwargs: object) -> Markup:
    """Returns a markupsafe.Markup, not a plain str -- every translation
    value is static and developer-authored (never user input), including
    the ones with literal HTML (<a>, <code>, <strong>) or apostrophes
    ("Couldn't", French "l'appui"), so it must never be re-escaped by
    Jinja's autoescaping. Markup.format() still escapes any *interpolated*
    kwargs (n=..., variants=...) normally -- only the translation template
    itself is trusted, exactly like Python's own MarkupSafe machinery is
    designed for."""
    table = TRANSLATIONS.get(lang) or TRANSLATIONS[DEFAULT_LANGUAGE]
    text = table.get(key)
    if text is None:
        text = TRANSLATIONS[DEFAULT_LANGUAGE].get(key)
    if text is None:
        # A missing key can be derived from route data. It is not a trusted
        # translation template, so escape it before returning Markup.
        escaped = Markup.escape(str(key))
        return escaped.format(**kwargs) if kwargs else escaped
    markup = Markup(text)
    return markup.format(**kwargs) if kwargs else markup


def resolve_language(raw: str | None) -> str:
    return raw if raw in LANGUAGES else DEFAULT_LANGUAGE
