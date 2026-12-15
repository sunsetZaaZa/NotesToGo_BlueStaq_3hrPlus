# Security and runtime qualification (NOTE-14)

## Current decision: NOT QUALIFIED

Source and configuration review found and corrected a stale native smoke test (existing protected notes route must return 401), a readiness check that accepted missing storage, and a readiness contract missing STORAGE_NOT_READY. Local storage readiness rejects symlinked root/lock entries, but is not a disk-capacity or all-object integrity check. The cURL client bypasses proxies for loopback. Qualification workflows reject disabled Python assertions, and route inventory tolerates multiline rustfmt formatting. No new application features or migration changes. No compiled binary, running PostgreSQL/Rauthy/Docker stack, or security scanner was available in the implementation environment. Cargo.lock is absent. Do not claim the project is runnable, safe for production, or free of critical/high issues until the following gates have actual evidence.

## Required gates and procedure

Use disposable Ubuntu Docker Engine and Compose v2, with a local trusted daemon. Keep a private evidence directory. Record UTC, host OS/architecture/CPU/RAM, exact Git tree and image IDs, Rust/Cargo/Compose versions, and command exit status. Do not retain bearer tokens, passwords, raw production requests, or confidential data in evidence. Treat failure or missing evidence as BLOCKED/FAIL, not PASS.

| Gate | Required evidence | Current status |
|---|---|---|
| Dependency resolution | Generate/review/commit Cargo.lock; exact versions resolve; rustfmt, clippy, all tests and locked release build pass | Blocked |
| PostgreSQL upgrade | Fresh database, actual prefix upgrade, checksum drift, concurrent migration locking; rollback on malformed history | Tests prepared, not run |
| Database least privilege | `tests/postgres/check.sh` including explicit 38-function allowlist, SECURITY DEFINER search paths/owners, RLS and denied raw access | Prepared, not run |
| Rauthy | Enrollment, actual login and recovery, signing rotation, account suspension and token lifetime, actual client compatibility | Not run |
| API flows | Live two-user workflow and ignored real-DB integration tests, not the cURL stub | Not run |
| Race and recovery | Actual competing saves, sharing edits/revoke, upload/publish, purge/restore, process interruption | Prepared, not run |
| Search performance | Existing 10k notes / 1k collections EXPLAIN ANALYZE and buffers, elapsed timings and host configuration | No measurements |
| Security advisories | Fresh RustSec scan and actual image scan, resolve high/critical and manual findings | Not run |
| Licensing | Full transitive dependency license inventory + manual review including vendored UI; project license unresolved | Not run |
| Cold backup | Both DBs, all volumes and keys, authenticated manifest/off-host copy, restore with original accounts | Host verification tests only |
| Primary deployment | Clean build, startup, restart, persisted data, TLS/CORS/proxy validation and restore, recovery; NOTE-15 production profile | Not qualified |

### Build and integration

On a connected machine, from a clean checkout, run `cargo generate-lockfile`, review and commit it (do not silently accept all transitive versions), then `cargo fmt --all`, review and commit formatting separately. Current Rust files have not been rustfmt-qualified; format checks may fail until this is done. Run `bash scripts/check.sh` (or `scripts/check.ps1`) and `python scripts/smoke-native.py`. CI remains fail-closed if Cargo.lock is missing. No package/version workaround should be added without validating its effect.

Use the existing `database-upgrade` CI job as the disposable PostgreSQL fixture procedure: it runs every explicitly named ignored database-backed test, including new storage readiness. `compose` CI checks clean startup, private port isolation, migration replay, role and constraint checks, database failure and recovery, signing-key cache expiration and identity outage. The runtime role catalog audit enforces the explicit allowlist of 38 public-schema routines and expected RLS settings, and does not auto-approve added functions. Run the full `tests/postgres/check.sh` on the dedicated migrated stack; its workload fixture rolls back, and output is real evidence only after execution. No production database should be used for these tests.

Run `python scripts/test-api-clients.py`, `python scripts/test-backup-restore.py`, `python scripts/test-readme-guard.py`, and `python scripts/generate-api-clients.py --check`. These host checks alone are insufficient for runtime qualification. Actual Postman/Bruno execution and Swagger browser behavior also remain required.

### Security scanning

Install trusted, reviewed versions of cargo-audit and Trivy per their upstream instructions on the connected Ubuntu qualification host. Record versions and advisory database update timestamps; stale/offline scan databases are not sufficient. With a reviewed committed lockfile and the disposable running Compose project, run:

```sh
bash scripts/qualify-security.sh notes-drill-source backups/security-evidence
```

The command records cargo metadata, license inventory, RustSec results and Trivy vulnerability scans plus CycloneDX SBOMs for the exact API, PostgreSQL, Rauthy image IDs (and NGINX in production). Scanner failure and high/critical image findings fail the command. Manual review must resolve or explicitly document every advisory, unsupported/abandoned dependency, license obligation and deployment configuration concern. A successful command is not a security certification. Do not add broad allowlists or suppress advisories just to pass.

## Threat model and remaining decisions

- Authentication verifies a narrow Ed25519 user access token policy; actual provider claims and recovery must be exercised. With local JWT validation, logout/account suspension does not necessarily invalidate a previously issued token immediately. The configured maximum lifetime is 300 seconds, and signing keys are cached for up to 60 seconds; verify actual provider behavior. Application local disable and resource grant changes are separately checked in transactions. Already delivered bytes cannot be recalled.
- RLS and fixed definer functions defend against accidental unfiltered content access, not an arbitrary SQL injection or compromised runtime database credential. The runtime sets its own transaction-local actor context. Protect database credentials and review SQL binds; team administration and background storage worker have explicitly broader database authority. The current single-host worker can mark cleanup results and must remain internal to the API process.
- Public ports bind loopback in development, PostgreSQL uses internal networking, and development DB transport is unencrypted inside the private network. Do not expose the development deployment publicly. Production HTTPS, proxy trust, email-free registration, CORS policy, secure secrets, restart, resource limits and platform verification remain gates. No cross-origin browser access has been enabled.
- Local files are immutable under the service's storage lock; the host storage directory and Docker administrator remain trusted. Upload content is not malware-scanned, and downloading content is an authenticated operation. A download authorized before revocation can finish. Windows ACLs/durability and power-loss behavior are unverified.
- Backup tooling is a cold physical backup of the local development or production Compose stack (explicit format 4 for production) with the exact same image/source and architecture, not live or portable logical export. Encrypt/protect it independently. See [BACKUP_RESTORE.md](BACKUP_RESTORE.md).
- No source-only audit can demonstrate no security defects. The authorization, sharing, revision and attachment behavior must pass real tests. No critical/high clearance or release tag is issued here.

NOTE-15 introduces a separate candidate HTTPS deployment; use [RELEASE_QUALIFICATION.md](RELEASE_QUALIFICATION.md) and [PRODUCTION.md](PRODUCTION.md) for the production gates. No earlier outstanding security gate is waived.
