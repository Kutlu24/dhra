# DHRA handoff — 2026-12-02

- The English/German brochure is a two-page A4 PDF, designed for duplex printing (flip on the long edge, 100% scale). Its editable source is `docs/DHRA_Brochure.html`; the served PDF is `src/dhra/web/static/dhra-brochure.pdf`.
- The brochure covers the platform's main feature groups and leaves final web/access addresses open until the university VM is installed. Replace the placeholders in both languages, regenerate the PDF, and verify the printed layout before distribution.
- The contact for platform feedback and bug reports is **kutluhan.yilmaz@faculty.unibe.ch**. This spelling is used in the brochure, web help, site footer, and README.
- The web interface and local `dhra` terminal remain the two user access channels. The local store and hosted store do not automatically sync.
- Latest contact correction: commit `0d9c95e` on `master`; 29 i18n/help tests passed, and the live help page and PDF were verified after deployment.
