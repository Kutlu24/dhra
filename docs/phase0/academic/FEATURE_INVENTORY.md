# Feature inventory (verified by reading code at a39dfb8; behaviour covered by the baseline tests unless noted)

| Area | What exists | Files |
|---|---|---|
| Corpus core | event log, blobs, immutable corpus versions, exclusions, assertions, erasure | `store/`, `repo.py`, `corpus.py`, `models.py`, `erasure.py` |
| Ingest | text, PDF (pdftotext), TEI, image (tesseract), ZIP, PAGE XML, IIIF, Zenodo, Zotero | `repo.py`, `importers.py`, `zenodo.py`, `zotero_import.py` |
| OCR/HTR | background page jobs; tesseract, Anthropic, OpenAI-compatible vision; correction screen | `ocr.py`, `ocr_jobs.py`, `transcribe.py`, `web/work_routes.py` |
| Retrieval | literal FTS5 phrase search, researcher-picked variants, quality-qualified absence | `index.py`, `evidence.py`, `variants.py` |
| Candidates by meaning | embeddings over 900-char chunks, separate from evidence | `semantic.py` |
| Epistemics | E1–E8, monotonicity, independence/descent, bias report, disconfirmation | `status.py`, `independence.py`, `bias.py`, `disconfirm.py` |
| Annotation of sources | entities proposed then accepted, map (GeoJSON), calendar conversion | `entities.py`, `calendar.py` |
| Audit/export | trace (3 levels), methods JSON/HTML/DOCX, corpus ZIP with shareable filter, Zotero JSON, TEI writer | `trace.py`, `methods_export.py`, `methods_document.py`, `export.py`, `interchange/` |
| Monitoring | corpus monitors, OpenAlex watch, event/CFP watch, mail/Telegram report | `monitoring.py`, `literature_watch.py`, `event_watch.py`, `delivery.py` |
| Research help | grounded chat, research questions, peer-review support, drafts with approval | `chat.py`, `research_assistant.py`, `peer_review.py`, `drafting.py` |
| Teaching | exam questions, rubric first pass, reading list | `teaching.py` |
| Presentation | PPTX from search excerpts, 8 languages, excerpt list with locators | `presentation.py` |
| Interpreter | live rooms, STT, translation, read-aloud | `interpreter/` |
| UI | EN/DE/FR, content pages, tutorial; axe tests exist (not run here) | `web/i18n.py`, `web/templates/` |
| Models | env-configured profiles, user picks by cookie; read-only HTR registry; gateway client not implemented | `llm.py`, `web/app.py:562-568`, `model_registry.py` |
