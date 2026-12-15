# Changelog

## NOTE-15-NGINX candidate (unqualified)

- Replace Caddy with non-root single-worker NGINX, HTTP/3/QUIC on UDP 443, TCP fallback, native ACME, and streaming proxy rules.
- Preserve no-mail identity, API, database and development startup. Version production backup to format 4, qualify the exact edge image and require actual QUIC for the HTTP/3 gate.
- Local TLS/HTTP/1.1/2 proxy test passed; production image, ACME, live HTTP/3 and footprint benchmarks remain unverified.

## NOTE-15 candidate (unqualified)

- Add standalone production Compose, Caddy HTTPS, strict production configuration and TLS-authenticated SMTP.
- Extend cold backup to production TLS state and credentials, add production preflight/HTTPS smoke and multi-architecture image build workflow.
- Document platform and cloud deployment, recovery and mandatory release gates. No release tag, binary, image or runtime qualification.

## NOTE-14 candidate (unqualified)

- Correct stale protected-route smoke test and storage readiness/error contract.
- Add cold Compose backup, isolated restore, host-side archive checks and real-service recovery fixture.
- Add explicit PostgreSQL privilege audit, readiness tests and dependency/image scan evidence tooling. Live runtime, restore, scanning and production qualification remain blocked.

## NOTE-13 candidate (unqualified)

- Add opt-in same-origin Swagger UI with vendored assets and embedded OpenAPI.
- Generate complete operation reference, cURL payloads, Postman and Bruno collections from the contract.
- Add cross-platform cURL example runner, schema and transport checks, and real two-user acceptance workflow. Runtime and actual API-client execution remain pending.

## NOTE-12 candidate (unqualified)

- Add streaming multipart upload, verified download, metadata, removal and private persistent local storage.
- Add quota reservation, authorization recheck, immutable revision references, logical duplication and durable cleanup queue.
- Add attachment lifecycle regression tests and API documentation; live runtime and crash qualification remain pending.

## NOTE-11 candidate (unqualified)

- Add current-ACL PostgreSQL full-text search for all note formats and collection names; reuse GIN note vector and add collection expression index.
- Add tag, favorite, pin and archive filtering; name, updated, UUID and relevance sorting; actor/filter-scoped cursors while retaining existing UUID list pagination.
- Add regression tests and a rollback-only EXPLAIN fixture. Retain 128 KiB derived text prefix; runtime and performance qualification remain pending.

## NOTE-10 candidate (unqualified)

- Add same-owner tag management, scoped assignment, private favorites/pins and filtered lists.
- Add versioned note archive/unarchive, authorized independent note/collection duplication, and owner-only confirmed trash purge.
- Extend OpenAPI, examples, role checks and opt-in lifecycle integration tests; attachment-bearing duplication/purge remain blocked until NOTE-12.

## NOTE-09 candidate (unqualified)

- Add editable note and collection share configurations, per-recipient permissions, source-bound delegation, individual leave and share history.
- Persist transitive revocation and capability downgrades without altering independent paths or automatically reactivating old grants.
- Add authenticated sharing endpoints, OpenAPI contracts, cURL instructions, synthetic OIDC/PostgreSQL race and dormant-grant regression tests (not executed here).

## NOTE-08 candidate (unqualified)

- Add revision listing, detail, structured comparison and content-only restoration with separate history permission.
- Enforce deferred snapshot consistency and predecessor checks; return authorized current/expected versions on stale note and collection writes.
- Add distinct-user race, history revocation, restore and constraint tests; runtime qualification pending.

## NOTE-07 candidate (unqualified)

- Add note CRUD, same-owner collection placement and recoverable deletion with atomic versioned snapshots.
- Preserve plain text, CommonMark/GFM source and restricted v1 rich text; reject malformed content and duplicate keys.
- Add permission-filtered note metadata listings, server-derived search prefix, API contracts, and disposable database regression tests (not executed here).

## NOTE-06 candidate (unqualified)

- Add guarded collection CRUD, hierarchy, archive, atomic trash and restoration, and authorized note-summary listing.
- Check exposure, redact hidden parents, serialize moves, and permanently revoke invalidated grant chains.
- Preserve earlier deletion batches and valid dormant grants subject to current exposure confirmation; snapshot affected note revisions.
- Add endpoint contracts, cURL documentation, role checks and disposable PostgreSQL integration coverage (not run here).

## NOTE-05 candidate (unqualified)

- Add central bounded ACL evaluator, one-source delegation checks, parent redaction and typed Rust guards.
- Enable resource/content RLS, restrict raw hierarchy and sharing records, deny all content writes.
- Bind local actors transaction-locally after identity and lock checks; add real PostgreSQL RLS and pool isolation fixtures (not executed here).

## NOTE-04 candidate (unqualified)

- Provision local profiles by immutable Rauthy identity; add scoped directory and versioned preference updates.
- Add team CRUD, membership administration and atomic ownership transfer, with no implicit content access.
- Add single-use hashed invitations, verified-email or UUID binding, expiry, revocation and audit.
- Add migration 0009 for administration only; content remains denied.
- Add synthetic OIDC and disposable PostgreSQL lifecycle tests; execution remains pending.

## NOTE-03 candidate (unqualified)

- Introduce Rauthy development Compose integration with private PostgreSQL credentials and Mailpit.
- Verify user JWT access tokens with bounded discovery/JWKS cache; add identity probe and browser PKCE helper.
- Add signed-token regression tests and real-provider readiness/outage checks; runtime qualification blocked by missing Rust, Cargo, Docker and PostgreSQL.
- Preserve granular commit history and user-owned README notes.

## Unreleased | NOTE-02 database candidate

- Introduce eight SQLx migrations covering identities, teams, resource catalog, notes, revisions, sharing, audit, organization and attachments.
- Provision separate notes and Rauthy databases; separate runtime, migration and bootstrap credentials; default-deny runtime content access.
- Add bounded migration runner, schema checksum readiness and transaction-scoped advisory lock helper.
- Add real PostgreSQL constraint, privilege, upgrade and contention regression tests (not executed here).
- Preserve granular commits and README notes; qualification remains blocked without Rust, PostgreSQL, Docker and registry access.

## NOTE-01 foundation candidate

- Add Rust/Axum/Tokio development health service, configuration, redacted JSON logs, request IDs and signal shutdown.
- Add private PostgreSQL Compose skeleton, non-root API Dockerfile and local bootstrap-secret generator.
- Add native checks, health smoke tests, CI candidate matrix, route contract and cross-platform documentation.
- Qualification blocked: Cargo, Docker and network access unavailable in implementation environment. Cargo.lock and runtime results are not fabricated. No milestone tag yet.

## Design baseline

- Technical design and 15-PR plan established in actual Git commits.

## NOTE-15 user-directed follow-up (candidate)

- One-command development startup with lockfile bootstrap, safe secret initialization, migration startup and discovery/readiness checks; separate production startup uses reviewed lockfile.
- Remove Mailpit and SMTP configuration; enable direct-password registration at reserved login identifiers and UUID-only invitations. No mailbox confirmation or email reset. Production backup format 3.
- Selectable non-fail-fast HTTP API test runner across all 127 operation contracts with isolated authenticated fixtures and JSON result summaries.
- Add user-authorized Bluestaq challenge notes with spelling corrections only. Prior numbered PR history retained.
