# NOTE-15 release qualification and handoff

**Release decision: BLOCKED / NOT QUALIFIED.** All fifteen planned scopes have source candidates. This is not a verified release or assurance of working feature behavior. There are no further numbered feature PRs planned. Correct actual defects within NOTE-15 as evidence is collected. No release tag or license assigned; the project owner must decide the license, review third-party licensing and resolve outstanding security findings.

## Target matrix

| Target | Native API build/test | Compose deployment | Full live workflow |
|---|---|---|---|
| Ubuntu 24.04 amd64 | BLOCKED (toolchain absent) | BLOCKED (Docker absent) | NOT RUN |
| Ubuntu 24.04 arm64 | NOT RUN | NOT RUN | NOT RUN |
| Windows 11 x64 / MSVC | NOT RUN | NOT RUN | NOT RUN |
| macOS Intel | NOT RUN | NOT RUN | NOT RUN |
| macOS Apple Silicon | NOT RUN | NOT RUN | NOT RUN |
| AWS EC2 | NOT RUN | NOT RUN | NOT RUN |
| Azure VM | NOT RUN | NOT RUN | NOT RUN |
| GCE VM | NOT RUN | NOT RUN | NOT RUN |
| Physical Linux host | NOT RUN | NOT RUN | NOT RUN |

Actual implementation environment: Linux x86_64 container, Python 3.13.5; no Rustup/Rust/Cargo, Docker, psql or Trivy; the follow-up has local NGINX 1.26.3 but not the pinned image. Host tests do not establish Ubuntu native or Compose support. CI matrix for native Ubuntu/Windows/Intel/ARM macOS and database suites is prepared, not executed here. The separate manually dispatched image workflow builds/export OCI candidates for linux/amd64 and linux/arm64 and checksums them, not production releases. Runtime smoke tests on native architectures are mandatory even if a cross-build succeeds.

## Mandatory qualification gates

| Gate | Command / evidence | Status |
|---|---|---|
| Exact dependency resolution | `cargo generate-lockfile`; review graph and commit lock; record Cargo/Rust version | BLOCKED |
| Build/test/lint | `cargo fmt --all` then review/commit; `bash scripts/check.sh` or `scripts/check.ps1`; `python scripts/smoke-native.py` | BLOCKED |
| Fresh PostgreSQL/migrations | existing Compose and database-upgrade CI procedures; SQL role and RLS audit | NOT RUN |
| Dev identity | `python scripts/check-identity-deployment.py`; real account creation/login/reset/rotation, ID token rejection, scope/expiry/suspension | NOT RUN |
| Full functionality | `python scripts/api-workflow.py --disposable` with two real users; all ignored DB tests; verify all 127 API operation examples (including negative cases); real Postman/Bruno/Swagger | NOT RUN |
| Search performance | 10k notes/1k collections fixture, query plans and latency | NOT RUN |
| Attachments/crash recovery | integration tests, kill/restart interrupted publication, persistent restart and actual file checks | NOT RUN |
| Production profile | `python scripts/production-preflight.py --project notes-prod-staging`; `docker compose ... config`, `up`, external `check-production-https.py` | input host tests only; live BLOCKED |
| NGINX / HTTP/3 | `sh scripts/check-nginx-image.sh`; external `check-production-https.py --require-http3`; ACME issuance/renewal and persistence; no HTTP/2 fallback | native TLS stub tests passed; pinned image and live QUIC NOT RUN |
| TLS/local registration | valid public certs, redirects, internal OIDC canonical route, Rauthy direct-password signup without mail and trusted-proxy spoof tests | NOT RUN |
| Runtime isolation | inspect resolved Compose and host ports, no DB/API/Rauthy host ports; verify least privileges/network isolation | NOT RUN |
| Image architecture | manually dispatch `.github/workflows/candidate-images.yaml`; validate actual manifest/IDs, native start on AMD64 and ARM64 | NOT RUN |
| Recovery | cold backup, encrypted off-host copy, restore isolated, fresh login and recovery fixture | host archive tests only; live NOT RUN |
| Security and licensing | `scripts/qualify-security.sh`, actual scans/SBOM/licenses, fix unresolved high/critical findings and review security model; license decision | NOT RUN |
| Distribution | verify SHA256, clone bundle, patch and mailbox replay, unchanged notes and prior migrations; clean checkout full primary install | artifact verification only; live install NOT RUN |

Use the detailed [SECURITY_QUALIFICATION.md](SECURITY_QUALIFICATION.md), [PRODUCTION.md](PRODUCTION.md), [IDENTITY.md](IDENTITY.md), [API_CLIENTS.md](API_CLIENTS.md) and [BACKUP_RESTORE.md](BACKUP_RESTORE.md) procedures. Save evidence privately: OS, architecture, tool versions, exact Git tree, image IDs/digests, command, UTC timestamp, exit status, redacted outputs and test counts. Never include tokens, DB credentials, secret config or customer data. For tests that fail, retain actual errors and fix them with granular commits; no waiver by changing the expected result without technical justification. Do not tag v1.0.0 or publish a production image while any mandatory gate is blocked. The static source candidate cannot demonstrate security or real operation. Platform/cloud docs are compatibility intentions, not certification.
