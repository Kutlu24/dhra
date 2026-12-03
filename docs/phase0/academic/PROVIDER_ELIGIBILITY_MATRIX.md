# Provider eligibility (official pages fetched 2026-12-03 through a summarising fetch agent)

No provider is enabled by this document. Before enabling, a person re-reads the official page and records the date.
"—" = not stated on the fetched page.

| Provider | Key | Allowance / limit | Data licence | Constraint | Proposed status | URL |
|---|---|---|---|---|---|---|
| OpenAlex | free key recommended | free key $1 usage/day; 30 req/s (10 keyless) | CC0 | one app, one key, shared day; paid plans exist | candidate; hard stop at free allowance | help.openalex.org/api-reference/authentication, /access/pricing/ |
| Crossref | none; mailto for polite pool | polite: DOI 10/s, queries 3/s, concurrency 3 | — | paid Plus tier exists, not used | candidate | crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/ |
| Semantic Scholar | optional | keyed 1 req/s; keyless pool shared by all users | licence agreement: non-commercial research/education, attribution | key sharing restricted | needs licence review (shared institutional app) | api.semanticscholar.org/license |
| OpenCitations | optional token | 180 req/min per IP | — (index licence unconfirmed) | dumps for bulk | candidate after licence check | api.opencitations.net/index/v2 |
| DataCite | none | per 5 min: 500 unidentified, 1000 identified | — | | candidate | support.datacite.org/docs/rate-limit |
| Open Library | none; contact in User-Agent | 1/s, 3/s identified | — | "not intended to serve as a data backend for third-party services" | unsuitable as backend; link out | openlibrary.org/developers/api |
| DOAJ | search key requirement — | 2 req/s | — | | candidate after terms check | doaj.org/api/docs |
| arXiv | none | 1 request / 3 s, one connection, all machines together | metadata CC0; e-prints copyrighted | | candidate, metadata only | info.arxiv.org/help/api/tou.html |
| OpenAIRE | optional | 60/h anonymous, 7200/h authenticated | CC-BY | | candidate | graph.openaire.eu/docs/apis/terms/ |
| Zenodo | token for API (page wording); public records used keyless today | guest 60/min, 2000/h (from model summary of page) | metadata CC0; files per deposit | terms of use not read | already integrated; re-verify | developers.zenodo.org |
| Europeana | personal key | — | — | project keys need approval | unverified | europeana.atlassian.net |
| Wikidata | none | no number; honour 429 | CC0 | | candidate | wikidata.org/wiki/Wikidata:Data_access |
| Unpaywall | email parameter (search summary) | 100 000/day (search summary only) | — | official page returned no content | unverified, disabled | unpaywall.org/products/api |
| CORE, Europe PMC | | | | official page HTTP 403 | unverified, disabled | |
| BASE | | | | access-denied page | unverified, disabled | |
| Swisscovery, e-rara, e-manuscripta, OpenEdition, Persée, H-Soz-Kult | | | | not checked | unverified, disabled | |
| Scopus, Web of Science, Springer Nature | user's own | | licensed | institutional licence question | disabled | |

Note: "public records used keyless today" refers to `zenodo.py` and the registry entry, not to the fetched page.
Per-IP and per-app limits are shared by every user of one VM, so per-user quotas must sit under a shared limit.
