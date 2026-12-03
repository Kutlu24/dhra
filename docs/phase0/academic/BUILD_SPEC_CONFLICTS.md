# Conflicts with docs/DHRA_BUILD_SPEC.md

**Resolved 2026-12-03:** the owner accepted the recommendations; see Amendment 1 in `docs/DHRA_BUILD_SPEC.md`.

| ID | Build Spec | Master | Recommendation |
|---|---|---|---|
| C-1 | §0.5 "Do not add features" | §32–83 add large new scope | Amend the Build Spec with an approved scope list before Phase 2 |
| C-2 | §15 forbids automatic sending | §40 configurable report frequency and notifications; `delivery.py` already sends to the researcher's own address or an operator chat | State whether opt-in reports to oneself are outside §15 |
| C-3 | §16 model access: Anthropic SDK | §61, §65 institutional GPU and GLM; code is already provider-neutral (`llm.py` docstring) | Update §16 to match |
| C-4 | §16 local-first, must run without network | §69–83 rely on remote services | Keep: every new feature degrades without network |
| C-5 | §15 no single confidence score | §72–74 ranking scores (`semantic.py` shows "closeness") | Scores order candidates only, never shown as reliability |
| C-6 | §17 phase order | Master §21, §46, §87 use three other orderings | Adopt one mapping table |

## C-7: invariant I4 / section 4.1 (nothing is deleted) versus erasure

`src/dhra/erasure.py` physically removes events and files when a user deletes their data. This contradicts the append-only invariant; the module documents it as the one deliberate exception, the build spec does not. Owner decision needed: amend the spec (recommended) or change erasure.
