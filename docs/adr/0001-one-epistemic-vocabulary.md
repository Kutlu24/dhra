# ADR 0001: One epistemic vocabulary (addendum A2-22)

Status: proposed, 2026-12-04 (owner to accept). Decision: the distinctions of Master section 4 are expressed with the
existing E1-E8 scale and statement types. No second scale is introduced.

| Master section 4 category | Existing E-code or statement type |
|---|---|
| Direct quotation | Evidence passage: locator, verbatim check. Not a status of its own |
| Source-supported statement | E1 (attested), E5 (single witness), E2 (corroborated, only with recorded independence) |
| AI interpretation | Narrative channel and drafts; never an E-code |
| Scholarly hypothesis | Researcher-asserted claim: E3 with explicit premises (`assess_inference`), or not assessed |
| Unsupported assertion | E6, always with the searched scope; or not assessed |
| Contradictory evidence | E4; E7 where a source asserts non-occurrence |
| Insufficient evidence | E6 with scope, or E5 |
| Outside the corpus | E8 |

A claim about the scholarly literature carries the flag `about_literature` beside its E-code (A2-25); the flag is a
statement type, not a level.
