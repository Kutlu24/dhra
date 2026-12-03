# Model capability matrix and routing plan

Configured = named in repository configuration. Reported = Master §71 table. Live verification: NOT RUN
in Phase 0 (no requests to institutional services). Earlier informal checks recorded outside the repository
are not counted.

| Model | Reported capability / context | Configured in repo | Code path today |
|---|---|---|---|
| qwen3.8-27b | LLM, 188K | `deploy/vm/.env.example` DHRA_LLM_MODELS; `interpreter/config.py` | text tasks, translation |
| gpt-oss-120b | LLM, 78K | `deploy/vm/.env.example` | text tasks |
| lfm2.5-24b-a2b | LLM, 125K | no | — |
| qwen3-embedding-4b | embedding, 31K | commented example | `semantic.py` |
| granite-embedding-107m-multilingual | embedding | no | — |
| jina-reranker-v2-base-multilingual | reranker, 1K | no | no reranker client |
| qwen3-vl-30b-a3b-instruct, internvl3-8b-instruct | vision, 64K | DHRA_OCR_MODELS left empty | `ocr.py` OpenAI-vision engine |
| faster-whisper-large-v3 | speech-to-text | `interpreter/config.py` | interpreter |
| moss-transcribe-diarize | transcription + diarization, 8K | no | — |

## Routing plan (design only)

1. A capability record per profile: modality, context, output limit, structured output, environment
   (institutional / external / local), allowed tasks. Extend `llm.py` profiles; no second registry.
2. A task → ordered allowlist map. A missing capability disables the task with an explanation. No automatic
   cross-environment fallback.
3. Authorization is Agent B's interface: `allowed_profiles(identity) -> set[id]`, applied in `_selected_profile`
   and `/llm/select` (today any configured profile is selectable, `web/app.py:562-568`).
4. Every call records profile id, model, environment, template version, parameters, corpus version.
5. Task assignments in Master §73 stay hypotheses until measured on licensed fixtures.
