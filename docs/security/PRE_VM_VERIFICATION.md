# Pre-VM verification — 2026-12-04

Image-scan source baseline: `cb60b26` plus the local `feature/pre-vm-readiness` changes. The branch was then rebased onto `3112367` and its complete offline source suite re-run. Developer host, Python 3.14.7; Docker 29.9.0 with a Python 3.11 container. This is not a University of Bern VM, gateway, SWITCH or authorized penetration test.

| Check | Actual result | Limit |
|---|---|---|
| Pinned Python dependency audit | `pip-audit -r deploy/constraints.txt --no-deps --disable-pip -f cyclonedx-json`: 79 components, zero known vulnerabilities reported; CycloneDX 1.4 at `docs/sbom/python-dependencies.cdx.json` | Advisory snapshot at run time; no OS packages, model artifact or container scan. `--no-deps` trusts the pinned list. |
| Local image build | `docker build -t dhra:pre-vm-audit -f Dockerfile .`: exit 0; local image ID `sha256:a0f010194f71d9d3f25d768cefaa51513568346c0623f93ef1e65aa935bf678b`, size 1,564,038,403 bytes | Base-image and apt layers were cached. No reproducible-build claim. |
| Offline container start | Temporary container with `--network none`, synthetic session secret, auth required, demo seeding off: `/healthz` 200 `{"status":"ok"}`, `/login` 200; container stopped | No Compose, TLS, volume, SWITCH, GPU or sustained load. |
| VM configuration preflight | `tests/acceptance/test_vm_config.py`: 4 passed, including no-secret-output check | Checks a limited set of local settings; operator and institutional policy review remains necessary. |
| Full offline suite | `PYTHONPATH=src:. /home/kutlu/my-projects/dhra/.venv/bin/pytest -q` on branch rebased onto `3112367`: 657 passed, 1 skipped, 11 browser tests deselected | Developer host, not the VM or image. |
| Source and Git history secrets | Trivy source scan: 0 findings. Gitleaks: 182 commits, 0 findings, redaction enabled | Pattern-based; no guarantee that every secret format is detected. |
| Fresh image SBOM and vulnerability scan | Clean `--pull --no-cache` build succeeded; 301-component CycloneDX 1.7 SBOM at `docs/sbom/local-image.cdx.json`. OS findings remain and require restricted triage | Full raw vulnerability report is kept off the public branch; Gate B is **not passed**. |
| Local VM Compose rehearsal | Unique synthetic Compose project started; DHRA reported `healthy`, and Caddy served `/healthz` over its local test HTTPS endpoint. Idle snapshot: DHRA 147.8 MiB, Caddy 60.38 MiB. Test containers and volumes removed | Local host and self-signed test certificate; no real VM capacity, TLS chain, network restriction or data restore. |

The pinned-dependency SBOM and local-image SBOM describe different scopes. The constraints input SHA-256 was `d9bb2cbbdd1236a1590c90b1fca4f7fd0b4f8fb90d338355fa124896714699bd`. The fresh image ID was `sha256:3310f9f61259d6e21e32856591811a2ec05cd3810d749faa08ff3bb0f279e38f` (1,531,326,219 bytes). No secrets or real research data were used in these checks. The image was not pushed or deployed.

Before Gate B, triage the OS findings in the restricted security record, run an isolated staging smoke/restore/rollback rehearsal, then obtain the required institutional and independent security sign-offs. Repeat the scan on the exact release image if constraints or base layers change.

## Current-master follow-up — 2026-12-04

The earlier image scan above remains a historical baseline. A new Docker image was built with `--pull` from clean public `master` commit `ca77485` and scanned with a newly downloaded Trivy database. It reported the same 555 Debian OS findings (1 critical, 91 high, 189 medium, 257 low, 17 unknown) and three Python metadata findings. The Debian critical item still has no fixed version in the scanner result. The Python items are the previously identified pip-embedded SBOM metadata, not an installed vulnerable `setuptools` version. The raw reports stay in restricted local storage; Gate B remains **FAIL**. This image predates the source fixes described below and is not a release candidate.

The pinned Python constraint audit covered 79 packages and reported zero known vulnerabilities. Trivy source scanning found zero secrets and two Dockerfile configuration observations: the final image user is root for the volume ownership entrypoint, and the Dockerfile lacks a `HEALTHCHECK` (the VM Compose file supplies one). Bandit scanned `src/dhra` and reported 31 low and one medium heuristic item. The medium item was the `Markup` constructor in the translation function; translation templates are static, and the unknown-key fallback has now been changed to HTML-escape its input. Low items include subprocess imports and calls, XML imports despite `defusedxml` parsing, and UI text containing the word “password.” These are triage results, not proof that every code path is safe.

Local source fixes after this scan: the VM Gate B preflight now rejects external model, OCR, embedding, compliance and speech routing; the internal example disables online text-to-speech; browser pages use only the bundled font files; unknown translation keys are escaped. Repeat image and source scans on the exact approved release commit and digest before sign-off.
