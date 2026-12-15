# NOTE-15-NGINX: Lightweight production edge candidate

Baseline: GitHub-ready `main` at `1002021` (184 commits). This follow-up replaces the production Caddy edge with official `nginx:1.30.9-alpine`, native ACME and HTTP/3/QUIC; it does not add application functionality. The new version tag is not an immutable digest. Upstream sources: https://hub.docker.com/_/nginx/ ; https://nginx.org/en/docs/http/ngx_http_acme_module.html ; https://nginx.org/en/docs/quic.html .

## Implementation

- Non-root, single-worker NGINX, read-only root, private persistent ACME state and networkless initialization; TCP 80/443 and UDP 443 only. TLS 1.2/1.3, HTTP/1.1, HTTP/2, HTTP/3 configuration, QUIC retry, early data off; trusted proxy IP and canonical OIDC alias unchanged.
- Native ACME HTTP-01, automatic certificate management without a sidecar or mailbox. API requests 26 MiB maximum, identity 4 MiB, API 30 requests/second per source IP with burst 60 and 32 simultaneous requests/connections; fixed defaults are adjustable after measurement. No upstream retries/cache, streaming proxy settings, sanitized forwarding headers, upgrade support. No new WebSocket application feature.
- Production backup format 4 includes NGINX certificate state, seven secrets, and seven volumes. Format 1 remains unchanged; use the original checkout to verify/restore older formats. Retain legacy Caddy volume backups when upgrading. No real migration was performed.
- Pinned-image configuration CI gate and optional strict HTTP/3-only smoke, with actual protocol verification and no fallback. Development one-shot startup and selectable non-fail-fast API tests unchanged.

## Evidence

Actual Linux host: installed NGINX 1.26.3 with HTTP/3 module, OpenSSL 3.5.5 runtime, curl 8.10.1 with HTTP2 but without HTTP3. Python host suites: API contract/transport 8, selectable runner 4, startup 5, backup 10, production input 8, README guard 2 (37 total). Four new tests passed with `python scripts/test-nginx.py --native`: static config assertions, unsupported/fallback HTTP3 guard tests, and live local TLS proxy integration using temporary certificates, loopback ports, separate mock backends. The native config substitutes static certs, removes the ACME module and newer certificate-cache directive, and uses local upstream addresses. It passed nginx -t and real HTTP/1.1 and HTTP/2 requests, redirect, upstream routing, HSTS, Alt-Svc, header sanitization, Upgrade header forwarding, payload round-trip, host mismatch and body-size rejection. It is not a real WebSocket tunnel test, live service or ACME/QUIC test. The actual selected container has not been pulled or started. All 127 client operations regenerate identically, YAML parses, sole edge ports/identity network/seven volumes statically verified, README protected bytes match baseline, application source/migrations/development Compose/Rauthy config/OpenAPI unchanged. No measured footprint comparison.

## Remaining gates

Docker, Rust/Cargo, PostgreSQL are not available here; Cargo.lock absent. Exact NGINX image syntax/ACME module loading, actual certificate issuance and renewal, public UDP 443, negotiated HTTP/3, network trust and real Rauthy/API behavior, upgrade/rollback, backup restoration, benchmarks, security scans and cross-platform deployment remain unqualified. Run `sh scripts/check-nginx-image.sh`, then staging one-shot and `scripts/check-production-https.py --require-http3` with real hosts and HTTP3-capable curl. See PRODUCTION.md and RELEASE_QUALIFICATION.md. No release tag or publication.
