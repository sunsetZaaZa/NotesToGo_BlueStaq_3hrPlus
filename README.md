# Notes Service

## Personal Project Notes

<!-- BEGIN USER NOTES -->

Bluestaq challenge

design choice:

1. Docker enables the project to work on hardware running Windows, Linux, or Mac OS X. Hosting the project within a cloud environment is an added benefit once local hosting is no longer preferred. Using a mix of machines to host the entire project is now a possibility because of Docker. Otherwise each machine would need an environment setup process for the particular host. That would depend on that operating system having all the required tooling.

2. Uses Rust with Axum and Rauthy for their small memory footprint. This could enable reusing a Dell Precision desktop, or Mac mini, or a Frankenstein Linux box to host the entire project. By going with PostgreSQL allows for having a primary and backup design when the user base grows or when data retention becomes a higher priority. The project YugabyteDB uses PostgreSQL 15 as its core, then has its own codebase around it to scale horizontally as more servers are added. Moving from PostgreSQL to YugabyteDB is trivial when AI is used to create the SQL needed to stand up the database tables, operational commands and migration procedures.

3. Rauthy supports OIDC which provides support for the team to use their existing Okta, Microsoft Entra ID, Google Workspace, Keycloak, Auth0 and Authentik accounts. While providing a way to have accounts that are local to the project outside of an identity provider service.

Additions, Removals, and Edits to the Project

1. HAProxy would provide support for HTTP/3 and QUIC. This would make the application feel more responsive when transferring attachments while simultaneously working on notes. Having stability going from the office Wi-Fi to mobile data on a tablet or phone would be present when compared to HTTP/1.1 and HTTP/2. It could be implemented after the note taking project has been active for a while with little downtime to due low implementation complexity. The project not having multiple web API backends or Rauthy instances helps reduce the amount of time needed to integrate into the rest of the project.

2. PostgreSQL and YugabyteDB provide built-in full-text search combined with trigram indexing. Extending the codebase to support searching for notes by title, description, typo tolerance and partial-word substring matching would require enhancing SQL queries and the backend. The backend could use GET with parameters which would enable bookmarks or using JSON payloads to describe what is to searched for.

3. Sharing could have tiers about which role gets to see information within the note. The author could highlight the text, photo, PDF, Markdown and etc then select within a panel on the side of the website user interface or from a dropdown that appears close to the highlighted area. From the user interface a list of users can be assigned permission to see the content or to not see the content. The author can set up the note to not show information to shared users by default then they grant view access on a per user or role basis. Or the author could grant view access to the document then restrict on a per content basis.

4. A web user interface would help with hiding a note from users that have had the share permissions changed or revoked since last opening it. By using Rust and Axum using WebSockets would enable this feature without using user actions or polling techniques. The database used for notes could hold the WebSocket authentication tickets. At a later date a Valkey instance and/or another PostgreSQL database can be stood up to hold the authentication tickets. This is to take pressure off the database meant to hold notes.

<!-- END USER NOTES -->

---

## Quick start for reviewers

This is a REST backend, not a web note editor. Swagger UI and the supplied API clients allow the service to be evaluated without a separate frontend. The primary deployment target is a single-server Docker Compose stack on Windows, Linux (Ubuntu) or macOS (Intel/Apple Silicon).

**Qualification status:** locally verified development candidate, not a qualified production release. On December 15, 2026, the Intel macOS development deployment demonstrated Rust release compilation, all database migrations, corrected Rauthy startup, readiness, 127/127 live contract tests and 242/242 combined live tests (115 authenticated cases and 127 contract cases), including REST provisioning of three disposable accounts and genuine OIDC PKCE login. Windows, Linux, Apple Silicon, extended token renewal, live backup/restore and production HTTPS/HTTP/3 still require runtime qualification. The first startup resolves a missing `Cargo.lock`; review and commit the generated lockfile before release qualification. No SMTP service, mailbox, cloud account, local Rust or local PostgreSQL installation is needed for the development setup.

### Prerequisites

| Requirement | Docker evaluation (recommended) | Optional native API development |
|---|---|---|
| Git | Required to clone; GitHub Desktop is optional | Required |
| Python | 3.10+ for basic scripts; 3.12 recommended for all tests | Same |
| cURL | Required for deployment/probe tooling and examples | Same |
| Docker | Local Linux-container engine and `docker compose` plugin (v2 or compatible newer release) | Optional if dependencies are provisioned separately |
| Playwright + Chromium | Only for `--auto-auth`; install from the pinned test requirements | Only for `--auto-auth` |
| Rust / Cargo / compiler | Not required on host; build runs in Rust 1.95.0 container | Required, see [native execution](#installation-and-native-execution) |
| PostgreSQL / Rauthy / NGINX | Supplied by Compose (NGINX in production only) | Provision PostgreSQL and Rauthy separately for database-backed/authenticated execution |

Use a supported 64-bit operating system and native CPU architecture. Allow enough free disk space for base images, build layers, database volumes and Chromium; as a planning starting point, allocate at least 4 GiB RAM to Docker Desktop (more if builds run out of memory) and 15 GiB free disk. These are suggestions, not measured minimums. Internet access is needed for the initial image pulls, Rust dependency resolution and optional browser installation. Local ports 8080 (API), 8081 (Rauthy) and 8765 (temporary OIDC callback) must be free. No SMTP, real email address, Node.js, cloud account or separate host database is needed for Compose evaluation.

## Local host environment setup

Choose **one** operating system below. Install the prerequisites on the host, not inside the Notes containers. Existing installations can be reused if the verification commands pass. The following steps target supported macOS releases, Ubuntu 24.04 LTS and Windows 11; see vendor requirements for other versions and architectures. Use a local Docker context, not a remote daemon or a tunnel to production.

### macOS (Mac OS X), Intel and Apple Silicon

1. Open Terminal and identify the CPU architecture:

   ```sh
   uname -m
   ```

   `x86_64` means Intel; `arm64` means Apple Silicon. Use the corresponding Docker Desktop download from the [official macOS installation page](https://docs.docker.com/desktop/setup/install/mac-install/). Check compatibility with your macOS version before installing. Open the downloaded DMG, copy Docker to Applications, launch Docker Desktop, complete its setup and wait for the engine to start. No separate Compose installation is necessary.

2. Install Git using Apple's Command Line Tools (also needed for optional native Rust builds):

   ```sh
   xcode-select --install
   ```

   Skip if already installed. Alternatively, use [Git's macOS installation instructions](https://git-scm.com/install/mac.html) or GitHub Desktop. macOS supplies cURL.

3. Install a supported Python 3 from [python.org for macOS](https://www.python.org/downloads/macos/), using a current compatible installer (3.13 is also suitable), or install Python through an existing Homebrew installation. Open a new Terminal and verify `python3` is the intended version, not an older system interpreter. If using an explicitly versioned Python executable, use that same executable wherever `python3` appears below.

4. Verify the host tools and Linux-container runtime:

   ```sh
   git --version
   python3 --version
   python3 -m pip --version
   curl --version
   docker version
   docker compose version
   docker info --format '{{.OSType}}/{{.Architecture}}'
   docker run --rm hello-world
   ```

   The engine OS should be `linux`. On Intel expect `x86_64`/`amd64`; on Apple Silicon expect `aarch64`/`arm64`. Use the native Docker installation rather than forcing cross-architecture emulation.

### Linux (Ubuntu 24.04 LTS, x86-64 or ARM64)

Use Docker Engine directly on Linux; Docker Desktop is not required. For Debian, Fedora or other distributions use the matching [Docker Engine installation guide](https://docs.docker.com/engine/install/) and your distribution's package manager instead of the Ubuntu-specific commands. The following is for a fresh Ubuntu host. If Docker is already installed, verify it first; do not uninstall a working engine or remove its data.

Install the host tools:

```sh
sudo apt update
sudo apt install -y git python3 python3-pip python3-venv curl ca-certificates
```

Install Docker Engine and the Compose plugin using [Docker's Ubuntu repository instructions](https://docs.docker.com/engine/install/ubuntu/). If conflicting Docker/containerd packages are installed, review that guide before changing them. For a fresh host, configure the signed repository and install:

```sh
sudo install -d -m 0755 /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF_DOCKER
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF_DOCKER
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
```

The startup script invokes `docker` without `sudo`. On a trusted personal development host using the standard Docker daemon, grant your account Docker access:

```sh
sudo usermod -aG docker "$USER"
```

Log out and back in before proceeding. **Docker group membership grants root-equivalent privileges.** On a managed or shared host, obtain approved access from the administrator instead. See [Docker's Linux post-installation guidance](https://docs.docker.com/engine/install/linux-postinstall/). Do not change the Docker socket to world-writable or run the entire Notes startup script as root.

```sh
git --version
python3 --version
python3 -m pip --version
curl --version
docker version
docker compose version
docker info --format '{{.OSType}}/{{.Architecture}}'
docker run --rm hello-world
```

The Docker server should report Linux and the correct native architecture. For headless Chromium, the optional test setup below installs its required system libraries on Ubuntu.

### Windows 11 (64-bit, PowerShell)

Use Docker Desktop with the WSL 2 backend and **Linux containers**. Run the project commands in Windows PowerShell; running the Python scripts inside WSL is not required. Confirm virtualization is enabled in the machine's firmware and your Windows version meets [Docker Desktop's Windows requirements](https://docs.docker.com/desktop/setup/install/windows-install/).

1. In an administrator PowerShell, enable WSL 2 if it is not already installed:

   ```powershell
   wsl --install
   ```

   Restart Windows if requested, finish WSL setup, then run:

   ```powershell
   wsl --update
   wsl --status
   wsl --version
   ```

   See [Microsoft's WSL setup guide](https://learn.microsoft.com/windows/wsl/install) for existing WSL installations or troubleshooting.

2. Install [Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/), selecting the installer matching your architecture. Launch it, select the WSL 2 backend and ensure it is running Linux containers. Compose is included. Review Docker Desktop licensing requirements for your organization; this project does not require a paid Docker service.

3. Install [Git for Windows](https://git-scm.com/download/win) (or GitHub Desktop) and a supported Python 3 from [python.org for Windows](https://www.python.org/downloads/windows/). For a traditional Python installer, enable the option to add Python to PATH; for the Python install manager, follow its runtime installation instructions and ensure `python` launches the selected runtime. Prefer a stable 3.12 or 3.13 interpreter. Modern Windows includes `curl.exe`.

   Optional Git installation with Windows Package Manager:

   ```powershell
   winget install --id Git.Git -e --source winget
   ```

4. Close and reopen a normal (non-administrator) PowerShell and verify:

   ```powershell
   git --version
   python --version
   python -m pip --version
   curl.exe --version
   docker version
   docker compose version
   docker info --format '{{.OSType}}/{{.Architecture}}'
   docker run --rm hello-world
   ```

   If `python` is unavailable but `py` works, select/install the intended Python runtime and fix PATH, or substitute `py -3` for the initial `python` commands. Use `curl.exe` rather than the PowerShell `curl` alias. If Docker reports Windows containers or cannot connect to the engine, open Docker Desktop and correct its backend before continuing.

### Clone and prepare the repository (all platforms)

Clone the actual GitHub repository using GitHub Desktop or the command below, replacing `REPOSITORY_URL` with its real clone URL (no repository URL is assumed here):

```sh
git clone REPOSITORY_URL
cd notes-service
```

If the clone has another directory name, `cd` into that directory instead. If the repository has already been cloned, use the existing checkout. Check that `main` is selected and that you are in the directory containing `README.md`, `compose.yaml` and `scripts/`:

```sh
git switch main
git status --short --branch
```

Do not reinitialize Git, replace `.git`, or overwrite any locally generated `Cargo.lock` or `secrets/`. A first development startup can generate the lockfile using Docker; subsequent starts reuse it. Review and commit the lockfile for reproducible reviewer builds. The distributed source snapshot does not contain the lockfile generated on the Intel Mac during testing.

For the full automated authenticated suite, follow the [test-only Python and browser installation](#authenticated-success-and-sharing-tests) below. You can run anonymous contract tests without installing Playwright or Chromium. On Linux keep the virtual environment in the checkout to avoid changing the distribution's Python packages. On Windows the examples use the virtual environment's `python.exe` directly, avoiding changes to PowerShell execution policy. Test reports belong in the ignored `test-results/` directory.

Proceed to the one-command startup and then the API tests. If Docker is unavailable, start Docker Desktop or the Linux daemon; if a port is occupied, stop the conflicting local service or follow the existing `NOTES_HOST_PORT` instructions. Automated authentication requires the default local API and Rauthy ports, and does not support a custom API origin. Never publish these HTTP-only development endpoints to the network.

## Docker Compose (primary deployment target): one command

Ubuntu and macOS:

```sh
python3 scripts/stand-up.py
```

Windows PowerShell:

```powershell
python scripts/stand-up.py
```

The script uses the `notes-dev` Compose project, resolves a missing `Cargo.lock` in a pinned Rust container, initializes secrets without replacing existing ones, builds the service, initializes both PostgreSQL databases, applies the 28 Notes migrations, starts Rauthy and the API, then probes OIDC discovery, signing keys, liveness, readiness and anonymous access denial. These steps have passed on the Intel macOS development deployment; other host platforms and production remain unqualified. It exits nonzero if a step fails and does not delete data volumes.

| Service | Local URL |
|---|---|
| REST API | http://127.0.0.1:8080 |
| Swagger UI | http://127.0.0.1:8080/docs |
| OpenAPI specification | http://127.0.0.1:8080/openapi.json |
| Liveness | http://127.0.0.1:8080/health/live |
| Readiness | http://127.0.0.1:8080/health/ready |
| Rauthy | http://localhost:8081 |
| Rauthy administration | http://localhost:8081/auth/v1/admin |

Swagger UI is enabled by default by the startup script; use `--no-docs` to disable it. If `NOTES_HOST_PORT` is customized, use the printed API URL and set `NOTES_BASE_URL` for the test runner. The identity port remains 8081.

Inspect the deployment or stop it without deleting data (same commands on every platform):

```sh
docker compose -p notes-dev ps
docker compose -p notes-dev logs --tail=100 api
docker compose -p notes-dev stop
```

Run the startup command again to restart. Inspect Rauthy bootstrap logs privately; they may contain administrator credentials. Keep the generated secrets and volumes together. Do not commit secrets, databases, logs, backups or test output. Do not use `down -v` unless intentionally destroying a disposable stack. For Rauthy exit 139 with an immediate-registration configuration panic, follow the [non-destructive configuration repair](docs/IDENTITY.md#repair-an-existing-development-deployment-after-exit-139). For other startup errors, see [IDENTITY.md](docs/IDENTITY.md), [DATABASE.md](docs/DATABASE.md) and the qualification notes below.

## Run web API tests

### Anonymous contract tests (no account required)

The test runner sends actual HTTP requests to the running service. `contract` is its default mode: public endpoints must succeed and protected endpoints must deny anonymous access. This mode does **not** test authenticated CRUD success.

Ubuntu/macOS:

```sh
# Show the authoritative operation IDs and collection names.
python3 scripts/api-tests.py --list
# Run one operation.
python3 scripts/api-tests.py --test getLiveness
# Run multiple selected operations.
python3 scripts/api-tests.py --test createNote --test getNote
# Run one collection or multiple series (aliases for collections).
python3 scripts/api-tests.py --collection Notes
python3 scripts/api-tests.py --series Sharing --series Revisions
# Run all 127 operation cases and save a new JSON report.
mkdir -p test-results
python3 scripts/api-tests.py --all --report test-results/contract-results.json
```

Windows PowerShell:

```powershell
python scripts/api-tests.py --list
python scripts/api-tests.py --test getLiveness
python scripts/api-tests.py --test createNote --test getNote
python scripts/api-tests.py --collection Notes
python scripts/api-tests.py --series Sharing --series Revisions
New-Item -ItemType Directory -Force test-results | Out-Null
python scripts/api-tests.py --all --report test-results/contract-results.json
```

Selectors can be repeated or combined; duplicate operations are executed once per mode. If you disabled Swagger UI, add `--docs-disabled`. Reports must use a **new** filename. Set `--timeout` (1–150 seconds) for individual HTTP requests if necessary.

**Failures do not stop the suite.** Every selected case reports PASS, FAIL or BLOCKED; prerequisite or request failures are isolated, and the runner continues with subsequent cases. Exit codes are 0 (all passed), 1 (one or more failed or blocked), and 2 (invalid arguments). Interrupting the process manually stops it. A report never implies that unexecuted cases passed.

### Local accounts: no email delivery or confirmation

Use the automated registration option below for disposable testing. Rauthy 0.38.3's manual registration UI has a reported rendering defect; browser registration remains unqualified. Local accounts use email-shaped identifiers, e.g. `alice@notes.invalid`, with a password, not real email addresses. The supplied configuration enables immediate password registration without mailbox verification. Neither SMTP nor Mailpit is required or deployed; self-service email recovery is unavailable. Rauthy administers account recovery. See [IDENTITY.md](docs/IDENTITY.md) for bootstrap administrator and client verification instructions. Existing databases retain their accounts; client bootstrap applies only to fresh databases.

### Authenticated success and sharing tests

**Automated option (recommended for evaluation).** The runner registers disposable users through Rauthy’s real local REST API, solves its server-issued proof of work, then uses a headless browser for password login and exchanges authorization codes with S256 PKCE to obtain genuine bearer tokens. It needs no administrator login, SMTP service, or manually copied token. Install the test-only browser prerequisites once in a Python virtual environment. Run the commands from the cloned repository root. On macOS:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r scripts/auto-auth-requirements.txt
python -m playwright install chromium
```

On Ubuntu (browser download plus system dependencies; the dependency installer may request sudo):

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r scripts/auto-auth-requirements.txt
python -m playwright install --with-deps chromium
```

On Windows PowerShell (no activation required):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r scripts/auto-auth-requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
```

See [Playwright browser installation](https://playwright.dev/python/docs/browsers) for supported hosts and troubleshooting. Playwright and Chromium are test-only; they are not part of the running Notes services. After the one-shot startup, use the same Python environment to run:

```sh
mkdir -p test-results
python scripts/api-tests.py --test getIdentity --mode success --auto-auth
python scripts/api-tests.py --test createNote --mode success --auto-auth
python scripts/api-tests.py --collection Sharing --mode success --auto-auth
python scripts/api-tests.py --series Sharing --series Revisions --mode both --auto-auth
python scripts/api-tests.py --all --mode both --auto-auth --report test-results/auto-results.json
```

On Windows PowerShell, the equivalent end-to-end commands are:

```powershell
New-Item -ItemType Directory -Force test-results | Out-Null
.\.venv\Scripts\python.exe scripts/api-tests.py --test getIdentity --mode success --auto-auth
.\.venv\Scripts\python.exe scripts/api-tests.py --all --mode both --auto-auth --report test-results/auto-results.json
```

Use `.\.venv\Scripts\python.exe` for any other selected test commands. The combined suite executes 242 cases (115 protected operations twice and 12 public operations once). `--auto-auth` implies `--disposable` and only accepts the default development API origin (`http://127.0.0.1:8080`) with the fixed local Rauthy issuer. It generates new unique ordinary accounts under `notes.invalid` on demand (A, B, C); reauthenticates before token expiry, and keeps credentials only for the current run. A failed setup blocks dependent cases without stopping independent cases. No existing accounts are overwritten; fixtures and generated accounts remain in the disposable deployment for inspection. Do not point loopback ports at real data. Live REST registration and browser PKCE login passed on the Intel macOS development deployment, along with all 242 combined cases. Extended token renewal remains unverified in live execution. Rauthy 0.38.3’s manual registration page can display a Svelte 500 error; automated registration no longer depends on that page.

**Manual alternative (for already provisioned accounts).** Use a **disposable local deployment**, not production or a tunnel to production. This method requires three existing ordinary test users (for example, `alice@notes.invalid`, `bob@notes.invalid`, `charlie@notes.invalid`) with known passwords. The pinned Rauthy release has a broken manual registration page; use the automated workflow for fresh reviewer deployments instead. The OIDC helper opens a browser for sign-in, then prints only the access token to stdout for shell capture. Use separate browser profiles or sign out between each login to obtain distinct users.

Ubuntu/macOS (run each token command separately and complete its browser login):

```sh
export NOTES_ACCESS_TOKEN_A="$(python3 scripts/oidc-login.py)"
export NOTES_ACCESS_TOKEN_B="$(python3 scripts/oidc-login.py)"
export NOTES_ACCESS_TOKEN_C="$(python3 scripts/oidc-login.py)"
python3 scripts/api-tests.py --test createNote --mode success --disposable
python3 scripts/api-tests.py --collection Notes --mode success --disposable
python3 scripts/api-tests.py --series Sharing --series Revisions --mode both --disposable
python3 scripts/api-tests.py --all --mode both --disposable --report test-results/full-results.json
unset NOTES_ACCESS_TOKEN_A NOTES_ACCESS_TOKEN_B NOTES_ACCESS_TOKEN_C
```

Windows PowerShell:

```powershell
$env:NOTES_ACCESS_TOKEN_A = python scripts/oidc-login.py
$env:NOTES_ACCESS_TOKEN_B = python scripts/oidc-login.py
$env:NOTES_ACCESS_TOKEN_C = python scripts/oidc-login.py
python scripts/api-tests.py --test createNote --mode success --disposable
python scripts/api-tests.py --collection Notes --mode success --disposable
python scripts/api-tests.py --series Sharing --series Revisions --mode both --disposable
python scripts/api-tests.py --all --mode both --disposable --report test-results/full-results.json
Remove-Item Env:NOTES_ACCESS_TOKEN_A, Env:NOTES_ACCESS_TOKEN_B, Env:NOTES_ACCESS_TOKEN_C
```

`success` executes authenticated fixture cases and public routes; `both` runs both modes, with public routes once. A is required for authenticated tests, B for additional-user cases, C for third-recipient cases. Test resources are independently created for each case and may remain after testing. The runner will not intentionally purge user-supplied resource IDs. Tokens expire within five minutes; renew them before each longer run or divide testing into collections and repeat with fresh tokens. Expired tokens cause failures, not false passes. The manual-token mode does not renew tokens; use `--auto-auth` for automatic PKCE reauthentication. Use [API_TESTING.md](docs/API_TESTING.md) for all flags, and [API_CLIENTS.md](docs/API_CLIENTS.md) for Postman and Bruno.

### Developer and qualification tests

These host-side tests do not need a running Notes backend. They include HTTP-stub tests for the non-fail-fast API runner and mocked startup commands. Install the test-only Python requirements first. On Windows substitute `python` for `python3`.

```sh
python3 -m pip install -r scripts/api-client-test-requirements.txt
python3 scripts/generate-api-clients.py --check
python3 scripts/test-api-clients.py
python3 scripts/test-api-tests.py
python3 scripts/test-stand-up.py
python3 scripts/test-backup-restore.py
python3 scripts/test-production-preflight.py
python3 scripts/test-nginx.py
python3 scripts/test-readme-guard.py
```

See [Testing and qualification](#testing-and-qualification) for native Rust, PostgreSQL integration, security and recovery tests. The GitHub Actions workflows are included, but they require the real committed lockfile and other runtime prerequisites. A green host-side suite is not proof that the service compiles or runs.

## Project status

**NOTE-15 final planned source candidate (release qualification blocked).** The basic note-taking REST service source is present: Rauthy/OIDC, users/teams, resource authorization, collections, note CRUD and all three content formats with atomic versioned snapshots. Revision listing, comparison and content restoration are present, together with note/collection sharing, editable recipients and permissions, explicit source-bound delegation and durable cascading revocation. Tags, private favorites/pins, note archiving, authorized duplication and owner-only trash/purge are also present. Authorized search, resource filtering and cursor sorting are present. Local attachment upload/download, revision references, logical duplication and durable cleanup are now implemented as candidates. OpenAPI, opt-in Swagger UI, generated cURL examples, Postman and Bruno collections now cover 127 operations. The shared note-taking milestone is implemented and the Intel macOS development run passed all 242 combined API test cases. The local Cargo.lock was generated successfully on that host; it is not included in this distributed snapshot and must be reviewed and committed from the working checkout. NOTE-14 adds cold backup/isolated restore tooling, recovery fixtures, privilege audit and security scan preparation, plus readiness and qualification corrections. No live restore or vulnerability scan has passed. NOTE-15 adds a standalone production Compose profile with NGINX HTTP/3 and native ACME (NOTE-15-NGINX), strict HTTPS OIDC, production backup format and platform/hosting qualification instructions. The profile is untested and is not a qualified production release.

## Design and roadmap

- [Technical design](docs/DESIGN.md)
- [Implementation plan](docs/PR_PLAN.md)
- [Foundation decisions](docs/implementation/ADR-001-foundation.md)
- [NOTE-01 report](docs/implementation/NOTE-01.md)
- [NOTE-02 report](docs/implementation/NOTE-02.md)
- [NOTE-03 report](docs/implementation/NOTE-03.md)
- [NOTE-04 report](docs/implementation/NOTE-04.md)
- [NOTE-05 report](docs/implementation/NOTE-05.md)
- [NOTE-06 report](docs/implementation/NOTE-06.md)
- [NOTE-07 report](docs/implementation/NOTE-07.md)
- [NOTE-08 report](docs/implementation/NOTE-08.md)
- [NOTE-15 report](docs/implementation/NOTE-15.md)
- [Production deployment and cloud/physical hosting](docs/PRODUCTION.md)
- [Release qualification matrix](docs/RELEASE_QUALIFICATION.md)
- [NOTE-14 report](docs/implementation/NOTE-14.md)
- [Security qualification](docs/SECURITY_QUALIFICATION.md)
- [Cold backup and isolated recovery](docs/BACKUP_RESTORE.md)
- [NOTE-13 report](docs/implementation/NOTE-13.md)
- [Complete REST API reference](docs/API_REFERENCE.md)
- [API clients and Swagger UI setup](docs/API_CLIENTS.md)
- [NOTE-12 report](docs/implementation/NOTE-12.md)
- [Attachment API and durable storage](docs/ATTACHMENTS.md)
- [NOTE-11 report](docs/implementation/NOTE-11.md)
- [Search and pagination API](docs/SEARCH.md)
- [NOTE-10 report](docs/implementation/NOTE-10.md)
- [Organization and resource lifecycle API](docs/ORGANIZATION.md)
- [NOTE-09 report](docs/implementation/NOTE-09.md)
- [Sharing API contracts and examples](docs/SHARING.md)
- [Revision API contracts and examples](docs/REVISIONS.md)
- [Notes API, content schema and examples](docs/NOTES.md)
- [Collections API contracts and cURL examples](docs/COLLECTIONS.md)
- [Resource authorization and RLS](docs/AUTHORIZATION.md)
- [Profiles, teams and invitations: complete API contracts and examples](docs/ACCOUNTS.md)
- [Rauthy setup and identity tests](docs/IDENTITY.md)
- [Database setup and schema](docs/DATABASE.md)

## Libraries and tools

Exact direct dependency pins are in `Cargo.toml`; full transitive versions require a generated `Cargo.lock`.

| Library | Version | Use |
|---|---|---|
| utoipa-swagger-ui | 9.0.2 | Embedded vendored Swagger UI assets; opt-in docs |
| sha2 | 0.10.9 | SHA-256 attachment integrity |
| tokio-util | 0.7.18 | Streaming download file reader |
| fs2 | 0.4.3 | Exclusive local storage lock |
| pulldown-cmark | 0.13.4 | CommonMark/GFM text extraction and link validation; no HTML rendering |
| Axum | 0.8.9 | HTTP routes, middleware and JSON responses |
| Tokio | 1.50.0 | Async runtime, sockets and shutdown signals |
| Serde | 1.0.228 | Typed JSON responses |
| Tracing | 0.1.44 | Structured events |
| Tracing Subscriber | 0.3.23 | JSON logging |
| UUID | 1.20.0 | Server-generated request IDs |
| Serde JSON | 1.0.149 | JSON payload parsing and assertions |
| Tower (test) | 0.5.3 | In-process router tests |
| SQLx | 0.8.6 | Async PostgreSQL pool, typed dynamic queries, embedded migrations and Rustls TLS |
| base64 | 0.22.1 | Strict JOSE header decoding |
| jsonwebtoken | 9.3.1 | Ed25519 JWT signature and claims verification |
| reqwest | 0.12.28 | OIDC discovery and JWKS requests using Rustls |

Rust 1.95.0 (edition 2024); Python 3.10+ for basic developer scripts (3.12 recommended for all qualification tests); Git; Docker Engine/Desktop with Compose v2 for containers. PostgreSQL 17.12 is the development container pin. Development images: Rauthy 0.38.3. Image pulls and dependency resolution passed on the Intel macOS development host; other architectures require verification.

## Installation and native execution

For native development (optional), use the same repository cloned from GitHub or opened in GitHub Desktop, with `main` checked out. The Docker quick start above is the recommended evaluation path.

Install [Rustup](https://rustup.rs/) and Git on each platform:

- **Windows 11 x64:** install Visual Studio Build Tools (Desktop development with C++, including Windows SDK), Rustup with the MSVC toolchain, Python and Git. Use PowerShell, no WSL needed for the native API. Docker Desktop is optional for native mode.
- **Ubuntu 24.04 x64/ARM64:** `sudo apt update && sudo apt install -y build-essential curl git python3` then install Rustup. Install Docker Engine and Compose v2 from Docker's Ubuntu instructions if using Compose.
- **macOS Intel/Apple Silicon:** `xcode-select --install`, install Rustup, Git and Python 3. Use the native architecture toolchain. Docker Desktop must support the installed macOS release and architecture.

The checked-in `rust-toolchain.toml` selects Rust 1.95.0, rustfmt and Clippy. From the repository root on all platforms:

```sh
rustc --version
cargo --version
# Only if Cargo.lock is missing: cargo generate-lockfile
# Review and commit the generated lockfile; do not regenerate an existing lockfile for evaluation.
cargo fmt --all --check
cargo tree --locked
cargo build --release --locked
```

This one-time bootstrap is needed only if the reviewed lockfile is not already committed; it is not normal release installation. Subsequent builds use the committed lockfile. Run with the explicit development mode. With no database URL, liveness is available but database readiness fails closed. For actual DB integration on native Windows, Ubuntu or macOS, provision the separate database roles using [DATABASE.md](docs/DATABASE.md), set the runtime URL or URL file, then run the migration command using the separate migration credential.

Bash (Ubuntu/macOS):

```sh
export NOTES_ENV=development
cargo run --release --locked
```

PowerShell (Windows):

```powershell
$env:NOTES_ENV = 'development'
cargo run --release --locked
```

The default address is `127.0.0.1:8080`. Stop with Ctrl+C. On Unix, SIGTERM also requests graceful shutdown; on Windows Ctrl+Break is supported. Native app does not load `.env` files implicitly.

## Production Compose (unqualified candidate)

Use a separate checkout and project. Configure real DNS names in `.env.production` from `.env.production.example`, review and commit `Cargo.lock`, then run `python3 scripts/stand-up.py --production --project notes-prod-staging`. Only NGINX publishes TCP 80/443 and UDP 443; enable UDP 443 on the host firewall and any cloud firewall. No SMTP provider or account mailbox is required. See [PRODUCTION.md](docs/PRODUCTION.md) for HTTPS prerequisites, security and cloud/physical host instructions. The development startup command can create a missing lockfile, but production refuses to generate or approve one automatically. The development target has passed the Intel macOS live suite; the production target remains unqualified. For production edge verification, run `sh scripts/check-nginx-image.sh` and `python3 scripts/check-production-https.py --api-host YOUR_API_HOST --identity-host YOUR_IDENTITY_HOST --require-http3` with an HTTP/3-capable curl. The development one-command startup and API test runner remain unchanged.

## Configuration

| Name | Default | Meaning |
|---|---|---|
| `NOTES_DOCS_ENABLED` | false | Explicit true enables `/docs` and `/openapi.json`; trusted development only |
| `NOTES_ENV` | none | Explicit `development` or `production`; production requires HTTPS identity, database, absolute storage root, and disabled docs |
| `NOTES_BIND` | `127.0.0.1:8080` | IP socket address, nonzero port; IPv6 uses brackets |
| `NOTES_ALLOW_NON_LOOPBACK` | `false` | Must be explicitly `true` for non-loopback private-network bind; Compose sets this internally |
| `NOTES_HOST_PORT` | `8080` | Compose host port, loopback only |
| `NOTES_DATABASE_URL` or `NOTES_DATABASE_URL_FILE` | unset | Runtime PostgreSQL URL or file; exactly one, role `notes_runtime` |
| `NOTES_MIGRATION_DATABASE_URL` or `NOTES_MIGRATION_DATABASE_URL_FILE` | unset | Migration-only URL or file, role `notes_migrator`; do not pass to API |
| `NOTES_DB_MAX_CONNECTIONS` | `10` | Runtime pool limit 1–50 |
| `NOTES_OIDC_ISSUER` | unset | Canonical issuer including `/auth/v1/`; HTTPS or loopback development HTTP |
| `NOTES_OIDC_DEV_TRANSPORT` | unset | Only the bundled private development Compose transport is permitted; forbidden in production |
| `NOTES_OIDC_AUDIENCE` | `notes-cli` | Expected access-token audience |
| `NOTES_OIDC_CLIENT` | `notes-cli` | Expected authorized party (`azp`) |
| `NOTES_OIDC_SCOPE` | `openid` | Required scope |

For external PostgreSQL, use TLS with `sslmode=verify-full` and a trusted CA. The Compose URL uses `sslmode=disable` on its isolated single-host private network only. Native setup, secret files and `--migrate` instructions are in [DATABASE.md](docs/DATABASE.md).

## REST API reference (implemented candidate)

**Complete endpoint reference:** [API_REFERENCE.md](docs/API_REFERENCE.md) covers every method, path and parameter, success/error status, JSON request examples, response schemas and executable cURL wrapper commands. Module API documents below explain the detailed permission semantics. Import [Postman collection](api-clients/postman/Notes-Service.postman_collection.json) and [empty Local environment](api-clients/postman/Local.postman_environment.json), or open `api-clients/bruno/` as a Bruno collection. [API_CLIENTS.md](docs/API_CLIENTS.md) contains Windows/macOS/Ubuntu setup and the two-user acceptance workflow. For development, set `NOTES_DOCS_ENABLED=true` before starting the API/Compose, then open `/docs` or retrieve `/openapi.json`. These endpoints are disabled by default and return 404 when disabled. No account credentials are included. Do not bulk-run mutation examples.

| Method | Documentation route | Inputs / result |
|---|---|---|
| GET / HEAD | `/openapi.json` | none; 200 JSON spec, 404 disabled |
| GET / HEAD | `/docs` or `/docs/` | none; 200 Swagger HTML, 404 disabled |
| GET / HEAD | `/docs/{asset}` | `init.js`, `swagger-ui.css` or `swagger-ui-bundle.js`; 200 asset, 404 unknown/disabled, 503 unavailable |


Base URL: `http://127.0.0.1:8080`. The health routes do not require authentication. No path, query or body parameters are defined for them. GET is the primary method; HEAD returns the same status and headers without a response body. The authenticated identity probe, profiles and team administration are implemented candidates. Collections and notes are implemented candidates; revision history and restoration are implemented candidates; share mutations and organization/lifecycle endpoints are implemented candidates. OpenAPI: [docs/openapi.json](docs/openapi.json) (static contract and opt-in hosted Swagger UI).

| Method | Route | Inputs | Success / error |
|---|---|---|---|
| GET / HEAD | `/health/live` | none | 200; GET body `{"status":"live"}` |
| GET / HEAD | `/health/ready` | none | 200 `{"status":"ready"}`; 503 `DATABASE_NOT_READY`, `IDENTITY_NOT_READY` or `STORAGE_NOT_READY` |
| GET / HEAD | `/api/v1/identity` | `Authorization: Bearer <access-token>`; no path/query/body parameters | 200 `{"issuer":"...","subject":"..."}`; 401 invalid/missing token; 403 missing scope or local disable; 503 identity/database unavailable |

All application routes below require a bearer access token. Path identifiers are UUIDs. `expectedVersion` is mandatory for versioned changes. JSON body inputs, query parameters, response examples, all cURL requests, role restrictions, and Postman/Bruno setup are specified in [ACCOUNTS.md](docs/ACCOUNTS.md).

| Method | Route | Inputs | Success |
|---|---|---|---|
| GET | `/api/v1/users/me` | none | 200 profile |
| PATCH | `/api/v1/users/me` | expectedVersion, displayName/preferences | 200 profile |
| GET | `/api/v1/users/directory` | teamId and/or exact, after, limit | 200 page |
| GET | `/api/v1/teams` | after, limit | 200 page |
| POST | `/api/v1/teams` | name, description optional | 201 team |
| GET | `/api/v1/teams/{id}` | id | 200 team |
| PATCH | `/api/v1/teams/{id}` | expectedVersion, name/description | 200 team |
| DELETE | `/api/v1/teams/{id}` | expectedVersion | 204 |
| GET | `/api/v1/teams/{id}/members` | after, limit | 200 page |
| PATCH | `/api/v1/teams/{id}/members/{userId}` | expectedVersion, role | 200 team |
| DELETE | `/api/v1/teams/{id}/members/{userId}` | expectedVersion | 204 |
| POST | `/api/v1/teams/{id}/transfer-ownership` | expectedVersion, userId | 200 team |
| GET | `/api/v1/teams/{id}/invitations` | after, limit | 200 page |
| POST | `/api/v1/teams/{id}/invitations` | targetUserId, role, expiresInSeconds optional | 201 invitation + token |
| DELETE | `/api/v1/teams/{id}/invitations/{inviteId}` | none | 204 |
| POST | `/api/v1/team-invitations/accept` | token | 200 team |

### Collection API

See [COLLECTIONS.md](docs/COLLECTIONS.md) for full permissions, parameters, responses and cURL examples for every operation. All paths require bearer authentication.

| Method | Route | Inputs | Success |
|---|---|---|---|
| GET | `/api/v1/collections` | parentId?, after?, limit?, archived? | 200 page |
| POST | `/api/v1/collections` | name, description?, parentId?, acceptInheritedAccess? | 201 collection |
| GET | `/api/v1/collections/{id}` | id | 200 collection |
| PATCH | `/api/v1/collections/{id}` | expectedVersion, name/description | 200 collection |
| DELETE | `/api/v1/collections/{id}` | expectedVersion query | 204 |
| GET | `/api/v1/collections/{id}/children` | after?, limit?, archived? | 200 page |
| GET | `/api/v1/collections/{id}/notes` | after?, limit?, archived? | 200 note metadata page |
| POST | `/api/v1/collections/{id}/move` | expectedVersion, parentId (UUID/null), confirmExposure? | 200 collection |
| POST | `/api/v1/collections/{id}/archive` | expectedVersion | 200 collection |
| POST | `/api/v1/collections/{id}/unarchive` | expectedVersion | 200 collection |
| POST | `/api/v1/collections/{id}/restore` | expectedVersion, confirmExposure? | 200 collection |
| GET | `/api/v1/notes` | collectionId?, rootOnly?, archived?, after?, limit? | 200 metadata page |
| GET | `/api/v1/notes/{id}` | id | 200 full note |
| POST | `/api/v1/notes` | title, contentFormat, contentSchemaVersion, content, collectionId?, acceptInheritedAccess? | 201 full note |
| PATCH | `/api/v1/notes/{id}` | expectedVersion, title and/or complete format/schema/content triple | 200 full note |
| DELETE | `/api/v1/notes/{id}` | expectedVersion query | 204 |
| POST | `/api/v1/notes/{id}/move` | expectedVersion, collectionId (UUID/null), confirmExposure? | 200 full note |
| POST | `/api/v1/notes/{id}/restore` | expectedVersion, confirmExposure? | 200 full note |
| GET | `/api/v1/notes/{id}/revisions` | after? (version), limit? (1–100) | 200 revision metadata page |
| GET | `/api/v1/notes/{id}/revisions/{version}` | version (positive integer) | 200 historical snapshot |
| GET | `/api/v1/notes/{id}/revisions/compare` | fromVersion, toVersion | 200 two snapshots and changed fields |
| POST | `/api/v1/notes/{id}/revisions/{version}/restore` | expectedVersion | 200 full note (new version) |
| GET | `/api/v1/notes/{id}/shares` | after?, limit? | 200 share page |
| POST | `/api/v1/notes/{id}/shares` | recipients | 201 share detail |
| GET | `/api/v1/collections/{id}/shares` | after?, limit? | 200 share page |
| POST | `/api/v1/collections/{id}/shares` | recipients | 201 share detail |
| GET | `/api/v1/shares/{id}` | share ID | 200 share detail |
| PATCH | `/api/v1/shares/{id}` | expectedVersion, recipients (complete replacement) | 200 share detail |
| DELETE | `/api/v1/shares/{id}` | expectedVersion query | 204 |
| GET | `/api/v1/shares/{id}/recipients` | share ID | 200 version and recipients |
| POST | `/api/v1/shares/{id}/recipients` | expectedVersion, recipients | 200 share detail |
| PATCH | `/api/v1/shares/{id}/recipients/{userId}` | expectedVersion, permissions (full replacement) | 200 share detail |
| DELETE | `/api/v1/shares/{id}/recipients/{userId}` | expectedVersion query | 204 |
| DELETE | `/api/v1/shares/{id}/grants/{grantId}/leave` | expectedVersion query | 204 |
| GET | `/api/v1/shares/{id}/history` | after?, limit? | 200 audit page |
| GET | `/api/v1/shared-with-me` | after?, limit? | 200 own incoming grant page |
| GET | `/api/v1/shared-by-me` | after?, limit? | 200 outgoing share page |

Sharing defaults to read only. An owner may grant any applicable flags; non-owners must name a specific valid `sourceGrantId`. Read/edit do not imply share, and share does not imply delegation. Each mutation except creation needs the current share version; each affected downstream configuration gets a new version. Revocation and downgrade are permanent until an explicit authorized change, not revived by unrelated upgrades. See [SHARING.md](docs/SHARING.md) for every permission, request/response schema, cURL examples for all endpoints and Postman/Bruno/PowerShell instructions. No team-wide access by default. API access controls cannot prevent external copying of readable content.

```bash
# USER_ID is the recipient's application UUID. Example: owner grants edit but not share.
curl -fsS -X POST "$BASE_URL/api/v1/notes/$NOTE_ID/shares" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d "{\"recipients\":[{\"userId\":\"$USER_ID\",\"permissions\":{\"edit\":true}}]}"
# SHARE_ID and version from the create response. Explicitly enable sharing.
curl -fsS -X PATCH "$BASE_URL/api/v1/shares/$SHARE_ID/recipients/$USER_ID" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"expectedVersion":1,"permissions":{"edit":true,"share":true}}'
curl -fsS "$BASE_URL/api/v1/shared-with-me" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS "$BASE_URL/api/v1/shared-by-me" -H "Authorization: Bearer $ACCESS_TOKEN"
```

Revision reads require read + readHistory; historical content restoration also requires edit. Restoring creates a new version, never changes shares or placement. Authorized stale note and collection mutations return current and expected versions in the 409 error. See [REVISIONS.md](docs/REVISIONS.md) for complete response properties, errors and cURL/PowerShell/Postman/Bruno usage.

```bash
curl -fsS "$BASE_URL/api/v1/notes/$NOTE_ID/revisions?limit=10" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS "$BASE_URL/api/v1/notes/$NOTE_ID/revisions/1" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS "$BASE_URL/api/v1/notes/$NOTE_ID/revisions/compare?fromVersion=1&toVersion=2" -H "Authorization: Bearer $ACCESS_TOKEN"
# Replace expectedVersion with the actual current version.
curl -fsS -X POST "$BASE_URL/api/v1/notes/$NOTE_ID/revisions/1/restore" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"expectedVersion":2}'
```

Note writes require read/edit or appropriate collection/owner authority; every accepted mutation creates an atomic revision. Read-only recipients cannot edit; edit does not imply sharing. Stale versions return 409. Notes support `plain_text`, `markdown` and `rich_text` (schema 1); body max 3 MiB, compact content max 2 MiB, rich depth 32 and 20,000 nodes; duplicate document keys rejected. Search extraction prefix limited to 128 KiB; full content preserved. List/GET use RLS. Explicit inherited exposure acceptance required for shared destinations. See [NOTES.md](docs/NOTES.md) for complete rich-text vocabulary, permission rules and errors (including 413 and 422).

```bash
BASE_URL=http://127.0.0.1:8080
curl -fsS -X POST "$BASE_URL/api/v1/notes" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"title":"Plain","contentFormat":"plain_text","contentSchemaVersion":1,"content":{"text":"A note"}}'
curl -fsS -X POST "$BASE_URL/api/v1/notes" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"title":"Markdown","contentFormat":"markdown","contentSchemaVersion":1,"content":{"text":"# Meeting\n- [ ] Review"}}'
curl -fsS -X POST "$BASE_URL/api/v1/notes" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"title":"Rich","contentFormat":"rich_text","contentSchemaVersion":1,"content":{"type":"doc","content":[{"type":"paragraph","content":[{"type":"text","text":"Hello","marks":[{"type":"bold"}]}]}]}}'
# Set NOTE_ID and COLLECTION_ID using previous create responses.
curl -fsS "$BASE_URL/api/v1/notes?limit=50" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS "$BASE_URL/api/v1/notes/$NOTE_ID" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS -X PATCH "$BASE_URL/api/v1/notes/$NOTE_ID" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"expectedVersion":1,"title":"Updated"}'
curl -fsS -X POST "$BASE_URL/api/v1/notes/$NOTE_ID/move" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d "{\"expectedVersion\":2,\"collectionId\":\"$COLLECTION_ID\"}"
curl -fsS -X DELETE "$BASE_URL/api/v1/notes/$NOTE_ID?expectedVersion=3" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS -X POST "$BASE_URL/api/v1/notes/$NOTE_ID/restore" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"expectedVersion":4}'
```
For PowerShell use `curl.exe` with JSON files (`--data-binary '@payload.json'`); Postman and Bruno can use Bearer Auth and the JSON above or import [OpenAPI](docs/openapi.json). The automated API suite passed on Intel macOS; the manual client workflows and other platforms require separate verification.


Collection-specific errors: 412 `EXPOSURE_CONFIRMATION_REQUIRED`, 422 `INVALID_HIERARCHY`; regular errors and security rules apply. Collection and note duplication, owner trash listing/purge and note archive operations are deferred to their planned PRs.

For example, with a short-lived access token:

```sh
curl -fsS -H "Authorization: Bearer $ACCESS_TOKEN" http://127.0.0.1:8080/api/v1/users/me
curl -fsS -X POST -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"name":"Engineering"}' http://127.0.0.1:8080/api/v1/teams
curl -fsS -X POST -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"name":"Engineering"}' http://127.0.0.1:8080/api/v1/collections
```

Invitations require the recipient’s application UUID (from `/api/v1/users/me`). Email-targeted invitations are rejected; legacy email-targeted tokens cannot be accepted. Deliver the single-use token privately. Team membership does not confer access to private notes. Pagination is bounded; local disable is checked live. 400 invalid input; 401 invalid/missing token; 403 permission/local-disabled; 404 missing/inaccessible resource or invalid invitation; 409 stale version; 503 dependency unavailable. Full examples and security semantics are in [ACCOUNTS.md](docs/ACCOUNTS.md).

Unknown routes return 404 (`NOT_FOUND`); unsupported methods on known routes return 405 (`METHOD_NOT_ALLOWED`). JSON errors use `{"error":{"code":"IDENTITY_NOT_READY","message":"Identity provider is unavailable.","requestId":"<server-generated UUID>"}}`. Each routed response has `X-Request-Id`, `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`. Do not log bearer tokens or note contents.

Bash:

```sh
curl -i http://127.0.0.1:8080/health/live
curl -i http://127.0.0.1:8080/health/ready
curl -i -X POST http://127.0.0.1:8080/health/live
bash api-clients/curl/health.sh
```

PowerShell:

```powershell
curl.exe -i http://127.0.0.1:8080/health/live
curl.exe -i http://127.0.0.1:8080/health/ready
.\api-clients\curl\health.ps1
```

For Postman or Bruno, create a GET request to either health URL, choose No Auth, no body, and send. Expected statuses: live 200 and ready 200 when both dependencies are ready (503 otherwise). Full generated Postman and Bruno collections are now included; see [API_CLIENTS.md](docs/API_CLIENTS.md).

### Organization and lifecycle REST contract

| Method | Path | Input (besides path UUID) | Success / permissions |
|---|---|---|---|
| GET | `/tags` | `after?`, `limit?` | 200 `{items:[{id,label}],nextAfter}`; caller-owned tags only |
| POST | `/tags` | `{label}` (1–128 characters, trimmed) | 201 `{id,label}`; owner-created tag |
| PATCH | `/tags/{id}` | `{label}` | 200 tag; owner only; last serialized write wins |
| DELETE | `/tags/{id}` | none | 204; owner; removes all assignments and versions affected notes |
| GET | `/notes/{id}/tags` | `after?`, `limit?` | 200 tag page; read permission on note |
| POST | `/notes/{id}/tags` | `{tagId,expectedVersion}` | 200 current note; owner or authorized editor, same-owner visible tag |
| DELETE | `/notes/{id}/tags/{tagId}` | `expectedVersion` query | 200 current note; same assignment authority |
| PUT / DELETE | `/notes/{id}/favorite` | none | 204; caller-specific flag; read |
| PUT / DELETE | `/notes/{id}/pin` | none | 204; caller-specific flag; read |
| PUT / DELETE | `/collections/{id}/favorite` | none | 204; caller-specific flag; read |
| PUT / DELETE | `/collections/{id}/pin` | none | 204; caller-specific flag; read |
| GET | `/favorites` | `after?`, `limit?` | 200 `{items:[{id,kind,name,favorite,pinned,version}],nextAfter}` |
| GET | `/pins` | `after?`, `limit?` | 200 same page format |
| POST | `/notes/{id}/archive` | `{expectedVersion}` | 200 current note; edit |
| POST | `/notes/{id}/unarchive` | `{expectedVersion}` | 200 current note; edit |
| POST | `/notes/{id}/duplicate` | `{expectedVersion,destinationCollectionId?,confirmExposure?}` | 201 independent note; read and duplicate |
| POST | `/collections/{id}/duplicate` | `{expectedVersion,destinationParentId?,confirmExposure?}` | 201 independent collection; read and duplicate for all included resources |
| GET | `/trash` | `type?` (`note` or `collection`), `after?`, `limit?` | 200 `{items:[{id,kind,name,parentId,version,deletedAt,deletionBatchId}],nextAfter}`; owner |
| DELETE | `/trash/{id}` | `expectedVersion`, `confirm=true` query | 204 permanent purge; owner only |

Archive and unarchive collections and restore deleted collections/notes using the existing endpoints in [COLLECTIONS.md](docs/COLLECTIONS.md) and [NOTES.md](docs/NOTES.md). All new request objects reject unknown fields. Errors use the existing error envelope: 400 invalid input/confirmation, 401 invalid/missing token, 403 disabled user/permission denied, 404 hidden/missing object or tag, 409 version conflict or `TAG_EXISTS`, 412 exposure confirmation, 422 invalid hierarchy or `ATTACHMENTS_UNSUPPORTED`, 503 unavailable. The machine-readable specification identifies parameters and response schemas.

### Organization semantics and safety

- Tags are case-normalized with PostgreSQL `lower(btrim(label))` using the database collation, not universal Unicode case folding. Tag ownership is immutable. An editor can use a same-owner tag only if already visible on a readable note; arbitrary tag UUID guesses cannot reveal the private tag directory. The owner alone creates/renames/deletes tags. Assignment/removal changes the note version and writes a content snapshot; history restoration does not restore tags. Label rename changes tag metadata without rewriting note history. Tag deletion removes links and versions all affected notes (including trash). No assignment change means no new version.
- Favorites and pins are independent per-user flags, not sharing grants. PUT and DELETE are idempotent settings, with no note version change. Listings filter current ACL and effective archive state; trash or revoked access hides entries. Unsetting both flags removes the preference row; purge removes all preferences. A later independent legitimate access grant may reveal an old preference. No private names are included for inaccessible resources. Integrated list/search filters are available; see SEARCH.md.
- Archive hides normal listings, not direct read access; a collection's archive state applies to descendants. Trash hides the content from all normal access. Restore is owner-only with valid parent and exposure revalidation; earlier deletion batches remain trashed. Note archive/unarchive snapshots maintain revision integrity.
- Duplication requires read+duplicate on every included live resource, copies current referenced attachments with new IDs, and is atomic under the shared ACL lock. The new tree belongs to the caller, starts at version 1, preserves current title/content/description and own archive flags, and excludes deleted subtrees, tags, favorites, pins, prior revisions and source shares. Internal note links are not rewritten or permissions; managed attachment IDs are rewritten in duplicated content. Root source version is checked; the entire subtree is read consistently during the transaction, not pinned to an earlier client-side descendant snapshot. Maximum 10,000 resources and existing depth limits. Destination must belong to caller and be active/unarchived. A non-owner cannot duplicate directly into a shared destination; an owner must explicitly confirm inherited exposure. Granting duplicate authorizes a separate caller-owned copy that can later be shared by that copy's owner; it does not grant resharing of the original. Do not enable duplicate if that distribution is unwanted.
- Purge is irreversible within the service. It requires current version, explicit `confirm=true`, owner and a wholly deleted subtree; it permanently deletes every descendant, including older deletion batches, unlike restore. Remove only the intended subtree; select a child if a smaller purge is wanted. Independent surviving grants are unaffected; dependent revoked lineage edges are removed with audit events to avoid dangling foreign keys. Audit IDs and metadata survive purge; backups may still contain content. No scheduled purge. Attachment purge enqueues cleanup of unreferenced immutable files; retained independent copies remain valid.

### Organization cURL examples (Bash)

```bash
# Create a tag; copy the returned id into TAG_ID.
curl -fsS -X POST "$BASE_URL/api/v1/tags" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"label":"Work"}'
curl -fsS "$BASE_URL/api/v1/tags?limit=20" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS -X PATCH "$BASE_URL/api/v1/tags/$TAG_ID" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"label":"Projects"}'
curl -fsS -X POST "$BASE_URL/api/v1/notes/$NOTE_ID/tags" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d "{\"tagId\":\"$TAG_ID\",\"expectedVersion\":$V}"
curl -fsS "$BASE_URL/api/v1/notes/$NOTE_ID/tags" -H "Authorization: Bearer $ACCESS_TOKEN"
# Refresh V from the last successful response before removing.
curl -fsS -X DELETE "$BASE_URL/api/v1/notes/$NOTE_ID/tags/$TAG_ID?expectedVersion=$V" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS -X DELETE "$BASE_URL/api/v1/tags/$TAG_ID" -H "Authorization: Bearer $ACCESS_TOKEN"
for resource in "notes/$NOTE_ID" "collections/$COLLECTION_ID"; do
  for flag in favorite pin; do
    curl -fsS -X PUT "$BASE_URL/api/v1/$resource/$flag" -H "Authorization: Bearer $ACCESS_TOKEN"
    curl -fsS -X DELETE "$BASE_URL/api/v1/$resource/$flag" -H "Authorization: Bearer $ACCESS_TOKEN"
  done
done
curl -fsS "$BASE_URL/api/v1/favorites" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS "$BASE_URL/api/v1/pins" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS -X POST "$BASE_URL/api/v1/notes/$NOTE_ID/archive" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d "{\"expectedVersion\":$V}"
# Refresh V.
curl -fsS -X POST "$BASE_URL/api/v1/notes/$NOTE_ID/unarchive" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d "{\"expectedVersion\":$V}"
curl -fsS -X POST "$BASE_URL/api/v1/notes/$NOTE_ID/duplicate" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d "{\"expectedVersion\":$V}"
# CV is the collection version, not the note version.
curl -fsS -X POST "$BASE_URL/api/v1/collections/$COLLECTION_ID/duplicate" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d "{\"expectedVersion\":$CV}"
curl -fsS "$BASE_URL/api/v1/trash?type=note" -H "Authorization: Bearer $ACCESS_TOKEN"
# DELETED_ID and DV from trash response; intentionally destructive. Review descendants before use.
curl -fsS -X DELETE "$BASE_URL/api/v1/trash/$DELETED_ID?expectedVersion=$DV&confirm=true" -H "Authorization: Bearer $ACCESS_TOKEN"
```

These are separate operation examples, not an automatically executed script. In PowerShell use `curl.exe` and save a JSON payload to a UTF-8 file (e.g. `@{expectedVersion=1} | ConvertTo-Json | Set-Content -Encoding utf8NoBOM body.json` in PowerShell 7); use `--data-binary '@body.json'`. In Postman or Bruno select the method/path above, Bearer token, query parameters and raw JSON where applicable. Import `docs/openapi.json` for request shapes; curated client collections are included in `api-clients/`. Examples are not live-verified.


## Rauthy account setup and API authentication

Follow [Local accounts: no email delivery or confirmation](#local-accounts-no-email-delivery-or-confirmation) and [IDENTITY.md](docs/IDENTITY.md) for registration and first administrator setup. The public `notes-cli` client uses authorization code with S256 PKCE and no client secret. Local users can register through Rauthy’s REST API with an `@notes.invalid` identifier and a password; the manual registration page has a known rendering defect in the pinned release. There is no verification email or email password-reset service.

Bash:

```sh
ACCESS_TOKEN=$(python3 scripts/oidc-login.py)
curl -i -H "Authorization: Bearer $ACCESS_TOKEN" http://127.0.0.1:8080/api/v1/identity
unset ACCESS_TOKEN
```

PowerShell:

```powershell
$ACCESS_TOKEN = python scripts/oidc-login.py
curl.exe -i -H "Authorization: Bearer $ACCESS_TOKEN" http://127.0.0.1:8080/api/v1/identity
Remove-Variable ACCESS_TOKEN
```

Postman/Bruno: configure `GET http://127.0.0.1:8080/api/v1/identity`, choose Bearer Token and paste the short-lived token into a local secret variable. No body, path or query parameters. Do not sync or commit tokens. Missing credentials return 401. Tokens are accepted only for the configured audience/client, algorithm, type, scope and valid time interval. Local JWT validation does not instantly observe provider logout or suspension; the token's maximum lifetime is 300 seconds. Use disposable identities in this HTTP-only development setup; production HTTPS is a separate unqualified candidate profile.

## Testing and qualification

Bash: `bash scripts/check.sh`; PowerShell: `.\scripts\check.ps1`. These require Cargo.lock and run formatting, Clippy, tests and locked release build. Then `python scripts/smoke-native.py` runs actual HTTP and shutdown tests against the compiled binary. `python scripts/test-readme-guard.py` verifies marker parsing; `python scripts/check-readme-notes.py <pre-edit-commit>` verifies the exact user-owned block against the committed pre-edit version. Do not use the original `design-baseline` tag for current notes; the user intentionally updated that block. CI defines native and Ubuntu Compose jobs; these are not test results.

If ready is 503, inspect its error code; `DATABASE_NOT_READY` is expected only without the configured, migrated database. Run `docker compose -p notes-dev run --rm --no-deps migrate` and `docker compose -p notes-dev run --rm --no-deps --entrypoint bash db-bootstrap /tests/check.sh` against a disposable development stack for migration replay and real PostgreSQL constraint/role tests. See DATABASE.md for the opt-in upgrade and advisory-lock test. If bind fails, check for another process using port 8080 or set `NOTES_BIND` / `NOTES_HOST_PORT` as appropriate. For invalid configuration, inspect the mode and required environment variables; production rejects missing required services and development-only settings. See the implementation report for checks actually run and remaining blockers.

## Git history

`main` contains the entire design and implementation commit history, including the NOTE-15 one-shot follow-up and reviewer documentation. It is a locally tested review branch, not a qualified production release. `git log --graph --decorate --oneline main` shows the actual history. The original design baseline tag and prior commit identities are preserved. See [GitHub Desktop handoff](docs/GITHUB_HANDOFF.md) for publishing a private repository without reinitializing Git. Your Personal Project Notes block above is reserved for you; automated edits must preserve it byte-for-byte.

## License

Not selected. Package publishing disabled; no open-source license assumed.

## Search and filtered resource discovery (NOTE-11)

`GET /api/v1/search` (HEAD also supported) requires `q` (1–256 characters, at least one lexeme); optional `type=all|note|collection`, `collectionId`, `tagId`, `favorite`, `pinned`, `archived`, `sort=id|name|updated|relevance`, `limit` (1–100) and `cursor`. All require the current bearer token. Search returns authorized metadata plus kind and score, no total count or snippets. `GET /notes`, `/collections`, `/collections/{id}/children` and `/collections/{id}/notes` under `/api/v1` now accept optional q, favorite, pinned, sort and cursor; note lists additionally accept tagId. Existing scope and UUID after options remain. `nextCursor` continues the same request; `nextAfter` is only for id-order lists. See [SEARCH.md](docs/SEARCH.md) for every parameter, response and error, archive semantics, query examples and performance fixture.

```bash
curl -fsS -G "$BASE_URL/api/v1/search" -H "Authorization: Bearer $ACCESS_TOKEN" --data-urlencode 'q=database requirements' --data-urlencode 'type=note'
curl -fsS -G "$BASE_URL/api/v1/notes" -H "Authorization: Bearer $ACCESS_TOKEN" --data-urlencode 'favorite=true' --data-urlencode 'sort=updated'
```

For PowerShell use `curl.exe` with the same arguments. For Postman/Bruno use GET, bearer access token and query parameters; import `docs/openapi.json`. Search uses the existing 128 KiB extracted-text prefix, plus note titles and collection names; text beyond the prefix may not match. No runtime or performance results have been established.

## Attachments and durable local storage (NOTE-12)

Set `NOTES_STORAGE_ROOT` to a dedicated private local directory (native default `data/attachments`); the Compose API uses the persistent `attachment_data` volume. File max 25 MiB; owner logical quota 1 GiB including retained historical references and staged reservations. Files are immutable and opaque; uploads require a current note version and editing authority, and downloads require current access. See [ATTACHMENTS.md](docs/ATTACHMENTS.md) for each endpoint, input/response schema, recovery behavior, Markdown/rich-text reference syntax, security constraints and additional cURL, PowerShell, Postman and Bruno instructions.

```bash
curl -fsS -X POST "$BASE_URL/api/v1/notes/$NOTE_ID/attachments?expectedVersion=$V" -H "Authorization: Bearer $ACCESS_TOKEN" -F 'file=@sample.txt'
curl -fsS "$BASE_URL/api/v1/notes/$NOTE_ID/attachments" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS "$BASE_URL/api/v1/attachments/$ATTACHMENT_ID" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS "$BASE_URL/api/v1/attachments/$ATTACHMENT_ID/content" -H "Authorization: Bearer $ACCESS_TOKEN" -o downloaded.txt
curl -fsS -X DELETE "$BASE_URL/api/v1/attachments/$ATTACHMENT_ID?expectedVersion=$V" -H "Authorization: Bearer $ACCESS_TOKEN"
```

Refresh the note version after upload/removal; remove current content references before deleting an attachment. Do not expose the storage volume or treat file MIME as trusted. Back up DB, Rauthy and attachment volumes together. The live API suite passed on Intel macOS, including attachment operations. Durability, recovery and cross-platform qualification remain pending; do not use this development deployment with sensitive production data.

## Backup and security qualification

See [BACKUP_RESTORE.md](docs/BACKUP_RESTORE.md) for the quiesced single-server backup and isolated restore drill, including fresh Rauthy login and note/revision/grant/attachment verification. Backups contain plaintext confidential data and secrets; protect and encrypt them independently. [SECURITY_QUALIFICATION.md](docs/SECURITY_QUALIFICATION.md) describes the actual release gates, test commands and outstanding runtime evidence. Do not deploy this development candidate publicly.
