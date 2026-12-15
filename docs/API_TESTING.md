# Selectable web API tests

Start the disposable local deployment with `python3 scripts/stand-up.py`. Python 3.10+ and cURL are required; use `python` on Windows. No Postman or Bruno installation is necessary. The checked-in API inventory covers all 127 Notes operations, including HEAD. Rauthy's own endpoints are not Notes API operations.

## Select and run tests

```sh
python3 scripts/api-tests.py --list
python3 scripts/api-tests.py --test getLiveness
python3 scripts/api-tests.py --test createNote --test getNote
python3 scripts/api-tests.py --collection Notes
python3 scripts/api-tests.py --series Sharing --series Revisions
python3 scripts/api-tests.py --all --report contract-results.json
```

Collection and series are aliases for the same named group in Postman. Selectors can be combined and repeated; duplicate operations execute once per selected mode. Unknown selectors are usage errors before execution. The default origin is `http://127.0.0.1:8080`; use `NOTES_BASE_URL` to override. `--timeout` sets a 1–150 second timeout for each HTTP request. Add `--docs-disabled` when documentation routes are disabled, so their expected status is 404.

| Mode | Behavior | Needs credentials |
|---|---|---|
| `contract` (default) | Public routes and anonymous denial for every authenticated operation | No |
| `success` | Public routes and authenticated success cases with independent fixtures | Yes for protected routes |
| `both` | Both modes, public routes once | Yes for protected success cases |

All operations are actually requested over HTTP. Anonymous checks use syntactically valid placeholder IDs, no token; success cases create independent disposable data, assert expected status, request ID, response shape and selected semantic checks (note round-trip, search, binary download). This is operation-level coverage, not exhaustive adversarial or schema coverage. Use the SQL/Rust security regressions and two-user `api-workflow.py` separately for deeper behavioral checks.

## Automatic authenticated test setup

Use only the disposable development deployment with `http://127.0.0.1:8080` and `http://localhost:8081/auth/v1/`. Install the optional test dependencies once using the same Python environment that will execute the runner:

```sh
python -m pip install -r scripts/auto-auth-requirements.txt
python -m playwright install chromium
```

On Ubuntu, `python -m playwright install --with-deps chromium` installs missing system dependencies (may require sudo). See the README for virtual environments and Windows instructions. After `python3 scripts/stand-up.py`, run:

```sh
python scripts/api-tests.py --test createNote --mode success --auto-auth
python scripts/api-tests.py --collection Sharing --mode success --auto-auth
python scripts/api-tests.py --series Sharing --series Revisions --mode both --auto-auth
python scripts/api-tests.py --all --mode both --auto-auth --report auto-results.json
```

There are 127 operations: 115 protected and 12 public. `both` executes 242 cases, not 254, because the public routes run once. The flag implies explicit disposable-data consent, rejects custom API origins and contract-only mode, and ignores manually supplied tokens. It provisions unique non-admin `api-test-<random>-a/b/c@notes.invalid` accounts as needed using Rauthy’s public JSON registration API. It checks `GET /auth/v1/tos/latest` (requires 204; never accepts terms automatically), obtains a fresh signed challenge from `POST /auth/v1/pow`, computes the SPOW 0.7 SHA-256 work, and submits `POST /auth/v1/users/register`. Rauthy still enforces its own password policy and verifies the proof. Registration needs no rendered web page; an isolated headless Chromium context is used only for each login. No administrative API key, alternate OAuth grant, email verification, or backend authentication bypass is needed. The authorization-code flow uses S256 PKCE and a random state; the registered callback is intercepted in the browser. Discovery endpoints are fixed to the local issuer. The Notes identity and profile probes must accept the bearer token and identify distinct users; reauthentication must preserve the original actor. Tokens are cached only in memory and renewed via a fresh PKCE login when 60 seconds or less remain. The runner never retries a mutation after a failed response.

Registration/login failures are reported as BLOCKED for dependent tests; unrelated anonymous cases continue. Fix the service or browser prerequisite, then run again with a new report filename. Do not enable Playwright debug or trace logging. Credentials and tokens are not written to reports or persistent browser profiles. The test run intentionally retains its newly created users and fixtures, including failed-case data, for inspection; no administrator privileges or automatic deletion of any accounts is introduced. Dispose of the isolated deployment deliberately when no longer needed. Do not use this on an existing real-data deployment or a loopback tunnel to production.

### Diagnose automated registration without rerunning the full suite

The Intel macOS run passed 127 contract cases and blocked 115 success cases after registration timed out. Ordinary and isolated Chromium reproduced Svelte `props_invalid_value` on the Rauthy 0.38.3 registration page despite valid immediate-registration settings. The REST registration flow avoids that page entirely. It rejects malformed or expired challenges, limits work to 45 seconds or the server expiry (whichever is earlier), at most 2^24 attempts, and difficulty 10–24; it never lowers the server difficulty. Registration errors identify the terms check, challenge request, work, or submission stage. Login errors retain fixed stage names, HTTP statuses, and script/network/console error counts. No raw browser exception, response body, page content, URL query, password, or token is included.

Run only the identity probe first, using the same virtual environment:

```sh
python scripts/api-tests.py --test getIdentity --mode success --auto-auth
```

If blocked, the diagnostic distinguishes registration REST stages from browser login and callback stages. Inspect Rauthy logs privately. The manual registration UI is not repaired by this change. Do not disable registration security settings or delete volumes. For login-stage failures, verify the `notes-cli` public client as described in IDENTITY.md. Once the probe passes, rerun the full suite with a new report filename, e.g. `auto-results-retry.json` (existing reports are never overwritten).

Host checks: `python scripts/test-auto-auth.py` checks the upstream SPOW vector, real local HTTP registration against a synthetic provider whose registration page deliberately fails, rejection of duplicate/weak-password submissions in that fixture, redirect refusal, terms refusal, token lifecycle, identity invariants and failure handling without Playwright. With the optional dependencies installed, `python scripts/test-auto-auth.py --browser` additionally drives real Chromium against a synthetic local identity provider; this is not a live Rauthy test. The CI Compose job also runs the full suite against the real services. Live qualification is still required.

Pinned protocol references: [SPOW 0.7](https://github.com/sebadob/spow/blob/v0.7.0/src/pow.rs), [registration request type](https://github.com/sebadob/rauthy/blob/v0.38.3/frontend/src/api/types/register.ts), [proof endpoint](https://github.com/sebadob/rauthy/blob/v0.38.3/frontend/src/utils/pow.ts). Pinned UI references: [registration](https://github.com/sebadob/rauthy/blob/v0.38.3/frontend/src/routes/users/register/%2Bpage.svelte), [authorization](https://github.com/sebadob/rauthy/blob/v0.38.3/frontend/src/routes/oidc/authorize/%2Bpage.svelte).

## Manual authenticated test setup

Use three existing, separate ordinary disposable accounts, e.g. `alice@notes.invalid`, `bob@notes.invalid`, `charlie@notes.invalid`. No email confirmation is required in the supplied configuration. If the manual registration page displays the known Svelte error, use the automated option instead. Obtain each access token through the PKCE helper. Use separate browser profiles or sign out between logins; the helper does not override Rauthy's active browser session. In Bash:

```sh
export NOTES_ACCESS_TOKEN_A="$(python3 scripts/oidc-login.py)"
export NOTES_ACCESS_TOKEN_B="$(python3 scripts/oidc-login.py)"
export NOTES_ACCESS_TOKEN_C="$(python3 scripts/oidc-login.py)"
python3 scripts/api-tests.py --test createNote --mode success --disposable
python3 scripts/api-tests.py --collection Notes --mode both --disposable
python3 scripts/api-tests.py --all --mode both --disposable --report full-results.json
```

PowerShell:

```powershell
$env:NOTES_ACCESS_TOKEN_A = python scripts/oidc-login.py
$env:NOTES_ACCESS_TOKEN_B = python scripts/oidc-login.py
$env:NOTES_ACCESS_TOKEN_C = python scripts/oidc-login.py
python scripts/api-tests.py --all --mode both --disposable --report full-results.json
```

The runner verifies distinct application user UUIDs when additional actors are needed. A is required for authenticated tests, B for team/share cases, C for adding a new recipient to an existing share. A can also be supplied as `NOTES_ACCESS_TOKEN`. Tokens last at most 300 seconds; reacquire before long runs or rerun groups with fresh tokens. Expired tokens are failures, not passes. Manual mode does not renew credentials or persist tokens; the optional auto-auth mode performs a fresh password login before token expiry. Unset the environment variables after testing.

Authenticated fixtures are restricted to a loopback origin and require explicit `--disposable`. They create uniquely named resources and may update the test profile, change team roles, delete/purge test resources or upload test attachments. Never use real accounts or important data. Successful or failed fixtures are left for diagnosis, except those deleted by their own tests; stop and deliberately reset the disposable deployment if needed. No user-supplied note or collection IDs are purged by this runner. Do not run it against a loopback tunnel to production.

## Results and non-fail-fast behavior

Each selected case produces PASS, FAIL or BLOCKED with duration; missing prerequisites are BLOCKED. Failures, including unexpected request/fixture exceptions, are isolated and the next case still runs. The summary and optional **new** JSON report record all case results without tokens or full response bodies. Exit status is 0 only if every selected case passes; 1 for any failure/block; 2 for invalid CLI usage. Manually interrupting the process stops execution. An unavailable database or expired token can cause multiple failures but does not stop the suite. Reports do not establish a production release gate by themselves.

`python3 scripts/test-api-tests.py` runs the host-side regression tests against a local HTTP stub, including a deliberate failure followed by the remaining cases. This is not proof of a working Rust API. The actual service and authenticated fixture flows require runtime qualification.
