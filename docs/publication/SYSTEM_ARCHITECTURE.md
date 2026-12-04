# System architecture

```mermaid
flowchart LR
  S[Sources: files, TEI, IIIF, Zotero, recordings] --> I[Intake, confined parsers]
  I --> L[(Append-only event log and content-addressed files)]
  L --> P[Projection: items, representations, claims]
  P --> R[Literal evidence search] --> C[Claims and status]
  P --> H[Candidates: words, embeddings, reranker]
  C --> A[Audit, exports, PROV-O]
  H --> W[Research runs with approval]
  R --> W
  M[Models: institutional or a person's own key] -. proposals only .-> W
  W --> D[Drafts awaiting approval] --> T[Teaching, slides]
```

A Python (FastAPI) application over a file store; indexes are disposable projections. Models are reached over
OpenAI-compatible interfaces; which model serves which task is configured, and institutional models are limited
to the institution's people.
