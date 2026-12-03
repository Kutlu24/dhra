# DHRA handoff — 2026-12-03

## Security review (phases A–D, 2026-12-03)

- A full penetration test was run against the local store (active scanning, code review of `security.py`/`session.py`/`auth_routes.py`/`oidc.py`/`import_routes.py`/`ocr_routes.py`/`connections.py`, adversarial auth-flow probes, report). Two deficiencies were found and fixed: NUL bytes in the search query made FTS5 raise and `/evidence` answer 500 (`52f0a12`, test `14ecde1`), and auth pages were cacheable without a session cookie — the reset form's URL carries a live token (`4123686`, tests `6ca0d0e`).
- Regression tests live in `tests/acceptance/test_pentest_regressions.py` (35 tests: NUL queries, reset links, mail limits, `next` on login, header line breaks, caching). Verification at the end: 524 pytest + 11 axe passed, hostile-input fuzzing returned zero 5xx, live headers checked.
- Accepted as-is (documented, not defects): CSP allows `'unsafe-inline'` for scripts (a nonce refactor is the large future job), `HEAD` answers 405, and the `dhra_lang` cookie is not HttpOnly (its value is an allowlisted language code).
- Everything else held up: OIDC token verification (alg allowlist, nonce, azp), SSRF guards (`check_endpoint`, IIIF, HTTPS-only outbound), in-memory ZIP import, list-argument subprocess calls, open-redirect guards on the language switch, rate limits (login/signup/mail/IP), and e-mail links built from `DHRA_PUBLIC_URL` rather than the request Host.

# DHRA handoff — 2026-12-02

- The English/German brochure is a two-page A4 PDF, designed for duplex printing (flip on the long edge, 100% scale). Its editable source is `docs/DHRA_Brochure.html`; the served PDF is `src/dhra/web/static/dhra-brochure.pdf`.
- The brochure covers the platform's main feature groups and leaves final web/access addresses open until the university VM is installed. Replace the placeholders in both languages, regenerate the PDF, and verify the printed layout before distribution.
- The contact for platform feedback and bug reports is **kutluhan.yilmaz@faculty.unibe.ch**. This spelling is used in the brochure, web help, site footer, and README.
- The web interface and local `dhra` terminal remain the two user access channels. The local store and hosted store do not automatically sync.
- Latest contact correction: commit `0d9c95e` on `master`; 29 i18n/help tests passed, and the live help page and PDF were verified after deployment.
