# ADR-001: Foundation decisions

Status: implementation candidate; runtime verification pending.

- Rust 1.95.0, edition 2024, Axum 0.8.9 and Tokio 1.50.0 are selected starting pins. See Cargo.toml for exact direct dependencies. Cargo.lock is intentionally absent until Cargo resolves the dependency graph on a connected host. No invented lockfile. Docker and CI require the committed lock before qualification.
- PostgreSQL 17.12 is the proposed initial database image. The NOTE-01 database is a private bootstrap-only service; no application connection or Rauthy database exists yet. Runtime and migration roles and separate DBs are NOTE-02. Compose secret files are local protected files, not an encrypted secret manager.
- Select Caddy for the later TLS reverse proxy (D16): simple automatic HTTPS and separate API/identity hostnames. Do not enable an Internet-facing proxy while API and identity are unfinished. Select and qualify its exact image with the actual Rauthy deployment in NOTE-03. No reverse-proxy service is included in NOTE-01.
- No license was granted or chosen by the user. Keep package `publish = false`; do not insert an assumed open-source license. A project license decision is required before public distribution.
- This foundation is development-only. Production mode is rejected and readiness stays 503. Compose exposes only a loopback health server and no PostgreSQL port; the API has no DB secrets. A liveness healthcheck is deliberate and must not be interpreted as readiness.
- Keep the original 15-PR plan. A 10-PR consolidation was suggested but not expressly selected; NOTE-01 scope is identical. All future milestones retain the agreed functionality and qualification gates.
- Native config is read from process environment, not silently loaded from a dotenv file. Compose `.env` is used for host port interpolation only. Native and container execution use the same Rust source.
- Dependency and image choices are candidate pins, not audited or verified. Pin image digests after actual image manifest resolution, and check transitive dependencies/advisories after generating the lockfile.

Superseded for production proxy selection by NOTE-15-NGINX; see [production deployment](../PRODUCTION.md). Historical foundation record retained.
