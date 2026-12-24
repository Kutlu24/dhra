# Changelog

- 2026-12-24: chat answers claim by claim: each statement stands beside the words of the source it rests on, and code looks the words up (`DHRA_CHAT_STYLE=prose` restores running text). "Look here first" hints where a number, a name or a denial stands on one side only. "Ask a model what to check first": a second reading on request that can point at problems and never confirms. Earlier answers keep their warnings when the conversation goes on (they lost them), and checks are made anew on the server instead of being taken from the form.
- 2026-12-24: citation check: quotations in single marks and reversed guillemets are checked, short ones are pointed at, and words that stand in another excerpt than the cited one are told apart. Places and quotations written with other dashes or marks are no longer called wrong, and a full stop inside a quotation no longer cuts the sentence. The research run uses the same quotation rule. Chat and research run name their sources to the classification check. Admission rule admission-4.
- 2026-12-24: mutation test of the answer checks (`eval/mutation`), also run with the test suite.
- 2026-12-04: evidence and claim graph with inspectable passage links, counter-evidence and researcher link reviews; structured source criticism with separately labelled AI suggestions. Added JSON and printable methods records, restricted-source redaction across claim histories and inference chains, and browser accessibility coverage for both pages.
- 2026-12-04: "DHRA" beside the logo is set as four illuminated tiles, a red capital in a gold frame on parchment (Cormorant Garamond, OFL, four-letter subset).
- 2026-12-04: new logo, an open manuscript with one line marked in red; also on the sharing image.
- 2026-12-04: journal-style masthead: the name large between heavy and thin rules, the motto in italics beneath it.
- 2026-12-04: larger accent-coloured sidebar group headings; the stylesheet address now changes with its content, so browsers do not keep an old look.
- 2026-12-04: the header slogan is again "Evidence before narrative, always." in all four interface languages.
- 2026-12-04: Italian as fourth interface language (including methodology page, chat answers, presentations, debate coverage); each language button shows its own name on hover. The Italian texts were drafted with an AI assistant and await review by a native speaker.
- 2026-12-04: interface refresh: Instrument Sans and Newsreader (self-hosted, OFL) replace IBM Plex Sans and Serif; light paper frame, one cobalt accent, matching dark theme; claim page with the claim as headline, a status strip and passages marked as supporting or contradicting; line icons in the navigation.
- 2026-12-04: addendum v2: review flags, E3 premises, DE/FR/TR denial and certainty linting, remaining descent signals, representative rationale, source classification, student-work boundary, teaching from assessed claims, model-call provenance, candidates by meaning, independence benchmark (synthetic), study toolkit (off), ADRs, claims matrix, citation metadata. New event types: review.resolved, classification.set, restriction.unlocked, restriction.locked, model.completed, proposal.checked; claim.assessed may carry premises and about_literature. A store containing the new event types cannot be written by older code with them.
- 2026-12-04: guided demonstration, methodology and evaluation pages (behind DHRA_PUBLIC_PAGES on the open demo), `dhra benchmark`, evaluation and publication drafts.
- 2026-12-04: bounded research runs, PROV-O, Dublin Core, ORCID; model records, task routing, hybrid candidates.

## Unreleased — security completion branch

- Added a minimal liveness endpoint and a Compose health check.
- Disabled demo seeding on the institutional VM Compose profile.
- Added a read-only staging smoke script and deployment, operations, recovery, upgrade, incident and release documentation.
- Closed self-service sign-up in the VM example; added a fail-closed configuration preflight and a pinned Python dependency SBOM.
- Tightened the internal VM preflight for model, speech and TLS routes; removed browser requests to Google Fonts and escaped unknown translation keys.
- Refreshed the local image SBOM and security evidence against the current merged source; Debian image findings remain open.

These changes have not been deployed. They do not satisfy Gate B by themselves.
