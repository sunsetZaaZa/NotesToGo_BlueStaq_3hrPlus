# Rauthy identity integration (NOTE-03 candidate)

## Boundaries

Rauthy owns account creation, verification, login, recovery, MFA and account administration. Notes accepts bearer access tokens; it never stores passwords, Rauthy administrator credentials, client secrets or refresh tokens. The immutable actor is `(issuer, subject)`; NOTE-04 provisions application profiles on successful authenticated requests with a database. Do not use Rauthy roles as team permissions. No note or collection privileges are granted by NOTE-04.

## Local Compose and email-free registration

1. Run `python3 scripts/stand-up.py` (`python` on Windows). The script initializes secrets and checks real discovery and readiness. Never delete or change the Rauthy encryption or cluster secrets while retaining the identity database. Rauthy uses the separate PostgreSQL `rauthy` database and `rauthy_service` credentials.
2. The browser-facing issuer is `http://localhost:8081/auth/v1/`; the API uses only the fixed development mapping to `http://rauthy:8080/auth/v1/`. No system proxy, redirect or TLS bypass is accepted. Development HTTP is not production-safe.
3. First initialization: inspect `docker compose -p notes-dev logs rauthy` privately for the bootstrap administrator password. Open `http://localhost:8081/auth/v1/admin`, sign in as `admin@localhost`, change the initial password and enroll required MFA using Rauthy's first-start procedure. Do not share logs containing secrets. Production uses the configured `operator@notes.invalid` administrator label instead.
4. Verify `notes-cli` is a public enabled client with exact redirect `http://127.0.0.1:8765/callback`, authorization-code flow only, S256 PKCE, EdDSA access signing, 60-second code and 300-second access lifetime, `openid` scope, no client-credentials flow. Bootstrap JSON only configures fresh identity databases; inspect existing clients after upgrades. Dynamic and ephemeral clients are disabled.
5. Open the login page via `python3 scripts/oidc-login.py`; use its registration option to create an ordinary local account with a password and a reserved login identifier such as `alice@notes.invalid`. No real email address, inbox, delivery or confirmation link is required. Rauthy 0.38.3 uses `[user_registration] enable=true`, `domain_restriction=['notes.invalid']`, `danger_reg_acc_init_immediate=true`, `reject_plus_subaddressing=true`, `[user_values] self_service_email_change_deny=true`, and `[email] smtp_conn_mode='test'` (internal discard mode, not a service). This deliberately skips mailbox verification; no real email claims are trusted by Notes. Public registration is enabled for that reserved domain in both supplied targets. Restrict external access to signup as appropriate for a closed deployment. No Mailpit or SMTP server is included. If a password is forgotten, use Rauthy administrator-managed recovery, not a self-service email reset. The live signup/login/reset flows must still be qualified.
6. Run the PKCE helper with the new account and capture its access token in a shell variable (not a log or file). `GET /api/v1/identity` returns validated issuer and subject, and provisions/checks local access when DB configured. `/api/v1/users/me` returns the application UUID. Team invitations target that UUID, not email. The `verifiedEmail` compatibility field is always null. Missing/invalid tokens yield 401 with Bearer challenge; missing required scope yields 403; unavailable keys yield 503. HEAD returns status without body.

Pinned configuration references: [Rauthy v0.38.3 configuration](https://github.com/sebadob/rauthy/blob/v0.38.3/config.toml), [mailer implementation](https://github.com/sebadob/rauthy/blob/v0.38.3/src/data/src/email/mailer.rs). The local configuration is not proof of live runtime behavior.

## Repair an existing development deployment after exit 139

The initial email-free registration configuration omitted two safety settings required by Rauthy 0.38.3. The reported Intel macOS deployment compiled Notes and completed its database migrations, but Rauthy panicked on the missing settings. The updated development and production generators supply both settings. Login identifiers with plus subaddresses are rejected and users cannot change their email-shaped identifier through self-service. No mailbox or SMTP service is introduced.

Apply the source fix in the existing checkout, keeping `Cargo.lock`, all secrets and all volumes. From the project root:

```sh
docker compose -p notes-dev stop rauthy
docker compose -p notes-dev run --rm --no-deps rauthy-config
docker compose -p notes-dev run --rm --no-deps rauthy validate-config -p /config/config.toml
docker compose -p notes-dev up -d --no-deps --force-recreate rauthy
python3 scripts/stand-up.py
```

The one-off configuration job atomically replaces the generated config in the existing volume and refuses a changed encryption key. The validation command uses the pinned Rauthy executable, not just a TOML parser. Inspect diagnostics privately: they may contain credentials. Stop if validation fails; do not delete volumes or regenerate secrets. For production, use the corresponding production Compose file, environment and project name, and plan a maintenance window. The corrected Rauthy configuration passed the native validator and the development stack started successfully on the reported Intel macOS deployment; the 127 anonymous contract cases passed. Live account registration and login have not yet been verified.

## Automated disposable accounts

The optional `python scripts/api-tests.py --all --mode both --auto-auth` drives the pinned local Rauthy registration and authorization forms in headless Chromium, with fresh randomly named accounts, genuine PKCE code exchange, and automatic pre-expiry reauthentication. See [API_TESTING.md](API_TESTING.md) for installation, loopback restrictions, test selection, and limitations. No administrator API key, direct database writes, SMTP, or test-only authentication bypass is introduced. The live automated flow still requires verification.

## Native API and externally hosted Rauthy

Native Rust runs on Windows, Ubuntu or macOS. Configure DB per DATABASE.md. Set `NOTES_OIDC_ISSUER` to the exact external HTTPS issuer including trailing slash, `NOTES_OIDC_AUDIENCE`, `NOTES_OIDC_CLIENT`, and `NOTES_OIDC_SCOPE` to matching client settings. With the local provider, use `http://localhost:8081/auth/v1/` without `NOTES_OIDC_DEV_TRANSPORT` on the host. Use normal trusted root certificates; never disable TLS checks. This is still an explicitly development-only API. External HTTPS, production TLS, trusted proxy configuration and cross-host tests need actual deployment qualification. When deploying through a proxy, set Rauthy public URL, scheme, trusted proxy CIDRs and WebAuthn RP origin according to upstream docs; do not trust all proxy IPs. Do not expose the API through a public reverse proxy while in this development mode.

## Validation contract

JWT uses only EdDSA/Ed25519. Require `at+jwt` header, bounded `kid`, exact issuer, dedicated audience and authorized party, a user subject (not the client ID), bearer type, required scope, signed exp/iat/nbf and lifetime <=300 seconds. Reject ID and refresh tokens, other algorithms, DPoP-bound tokens and missing or duplicated Authorization headers. Server clocks need synchronization. Cached keys have a 60-second freshness limit, no stale fallback beyond TTL, a 5-second refresh cooldown, bounded discovery/JWKS response bytes and number of keys. A new kid triggers bounded refresh; callers can retry after cooldown. During a provider outage, known cached keys may validate until the cache expires; unknown keys cannot. Readiness is cached for up to 60 seconds and is not proof of login/recovery or every provider subsystem. JWT logout or account suspension may not invalidate already-issued tokens locally until expiration (at most 300 seconds). Online introspection not implemented. Notes resource grants will be checked live, not encoded in tokens.

## Real-provider qualification checklist (not performed)

- Pull images, generate and commit reviewed Cargo.lock, format, compile, run all Rust and SQL tests, start fresh Compose and run `python scripts/check-identity-deployment.py`. Verify real discovery and keys, persistent data on restart and no published database ports and no mail service. Inspect exact Rauthy client settings.
- Create ordinary test users with `@notes.invalid` login identifiers, confirm no verification mail is required, and log in, run the PKCE helper and check the probe response. Try missing/invalid tokens. Use Postman/Bruno OAuth code+PKCE or the helper to acquire tokens; confirm a real ID token is rejected, and a token from another public client is rejected. For scope rejection use a separately configured test scope/client configuration, not production. Confirm 300-second limit and expired token rejection.
- Exercise Rauthy administrator-managed account recovery; verify old password rejected and new one accepted without a mailbox. Verify account suspension and logout behavior before and after access token expiry; record actual outcomes. Do not store test tokens in evidence.
- Rotate Rauthy signing keys through admin UI, acquire fresh token, verify new key accepted after cooldown, and retired key rejected after refresh if the provider no longer advertises it. Test provider stop/restart and cache TTL. Confirm issuer access inside and outside container. Verify native API with external HTTPS using trusted certs, no bypass. Run on Windows, Ubuntu, Intel and ARM macOS as applicable; record explicit failures and untested platforms.
- Clean up disposable test users and clients. Use `docker compose down` to stop while preserving data; `down -v` only for intentional disposable data destruction. Back up both DBs, Rauthy data and encryption/config secrets together. No automatic backup qualification yet.

References checked: [Rauthy Docker](https://sebadob.github.io/rauthy/getting_started/docker.html), [configuration](https://sebadob.github.io/rauthy/config/config.html), [bootstrap](https://sebadob.github.io/rauthy/config/bootstrap.html), [release notes](https://github.com/sebadob/rauthy/releases), [JWT validation crate](https://docs.rs/jsonwebtoken/9.3.1/jsonwebtoken/).
