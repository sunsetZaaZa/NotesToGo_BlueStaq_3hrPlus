# Notes Service | Technical Design

**Status:** design baseline for review, not implemented · **Revision:** 1.0 · **Date:** 2026-12-14

## 1. Purpose and completion boundary

Deliver a complete, independently runnable, self-hosted REST backend for people in several small teams to capture, organize, edit, search and share notes. A frontend is not a deliverable. Rauthy owns identity; Rust owns application endpoints; PostgreSQL owns application persistence. Single-server Docker Compose is the primary release deployment, including physical servers and cloud VMs. Native API execution on Windows, Ubuntu and macOS is required. One source repository, real Git history, reproducible builds and usable API documentation are mandatory.

### 1.1 Decision register

| ID | Decision | Status |
|---|---|---|
| D01 | Rust, Rauthy for registration/login/recovery and account management, PostgreSQL JSONB | Agreed baseline |
| D02 | Collections are folder-like; notes may be shared individually or in collections | Agreed |
| D03 | Sharer chooses permissions at creation, may edit permissions and recipient list later; recipient cannot reshare without permission from their grantor | Agreed |
| D04 | Plain text, Markdown, structured rich text per note | Agreed |
| D05 | REST and optimistic version-controlled shared editing first; no live editing | Agreed |
| D06 | Windows, Ubuntu, macOS; physical and AWS/Azure/GCP hosting; single-server Compose primary | Agreed |
| D07 | Real Git history, README top personal notes area, install and endpoint inputs and cURL/Postman/Bruno examples | Agreed |
| D08 | Axum/Tokio/SQLx; nested collections; one parent per resource; personal ownership and team membership separate | Proposed implementation default |
| D09 | Per-recipient grants, explicit share/delegate flags, inheritance, cascading revocation, audit, no automatic reactivation | Proposed security semantics implementing D03 |
| D10 | Revision restoration, tags, favorites, pins, archive/trash, full-text search, attachments (local) | Proposed initial feature baseline from prior planning |
| D11 | ProseMirror-compatible restricted JSON, CommonMark + selected GFM; no server conversion required in v1 | Proposed; conversion deferred rather than promising lossless transformations |
| D12 | Local filesystem primary; S3-compatible optional adapter after primary baseline, native Azure/GCS later | Proposed scope decision; cloud VM portability does not require cloud-specific blob adapters |
| D13 | Direct named-user shares, team directory/grouping, no implicit access through membership or team admin; team-wide grant deferred | Proposed; avoids silently broadening access |
| D14 | No separate share-approval request workflow; sharer edits grant directly; optional expiry deferred | Proposed |
| D15 | Unlimited revision retention by default; explicit trash purge by owner; retention automation deferred | Proposed |
| D16 | NGINX with HTTP/3/QUIC and native ACME | User preference, supersedes NOTE-01 proxy decision |
| D17 | Rauthy short-lived access tokens, optionally authenticated introspection if supported/tested; explicit revocation bounds | Proposed security baseline |

Changes to proposed defaults must update this document and the PR plan before implementation. Do not quietly expand the service into enterprise collaboration software. No WebSockets, CRDT, operational transformation, live cursors, microservices, external search engine, Redis, Kubernetes, multi-host HA or managed cloud orchestration in the initial release.

## 2. System context and stack

```mermaid
flowchart TD
    Client[Browser, mobile or API client] -->|OIDC PKCE or device flow| Proxy[HTTPS reverse proxy]
    Client -->|REST bearer access token| Proxy
    Proxy --> IAM[Rauthy]
    Proxy --> API[Notes API / Axum]
    API -->|Discovery, JWKS and optional introspection| IAM
    API --> DB[(notes database)]
    IAM --> IDB[(Rauthy database)]
    API --> Blob[(Persistent attachments)]
```

Single PostgreSQL server, separate databases and roles; no query or foreign key across Rauthy and Notes databases. Rauthy can alternatively use its own supported persistence if its pinned release dictates; preserve all required Rauthy state volumes and keys. API uses a non-owner runtime database role and separate migration role. Only reverse proxy publishes production ports. Developer Mailpit and loopback-only debug ports are not production services. API and Rauthy public URLs have separate hostnames; OIDC issuer must remain the exact canonical public URL, even for container traffic. Use internal DNS or supported endpoint overrides without disabling TLS or changing issuer validation.

| Layer | Proposed Rust dependencies / technology |
|---|---|
| Runtime / API | Rust edition 2024, axum, tokio, tower, tower-http |
| Persistence | sqlx (PostgreSQL, migration, UUID, JSON, time, rustls), PostgreSQL supported stable major (pin at NOTE-01) |
| Identity | rauthy-client (Axum integration if validation matches contract), reqwest/rustls; no custom cryptography |
| Models and validation | serde, serde_json, garde, uuid, chrono |
| Content | comrak, optional ammonia only if rendering HTML is added; typed rich-text validator |
| Error and config | thiserror, anyhow, config, dotenvy, secrecy |
| Observability | tracing, tracing-subscriber |
| API docs | utoipa, utoipa-swagger-ui (bundle assets for offline build or pin dependency) |
| Attachments | object_store local adapter, sha2, streaming multipart support; optional S3 later |
| Tests | cargo test, testcontainers where compatible, real Compose integration harness, property tests (proptest if useful) |
| Deployment | Docker multi-stage builds, Compose, TLS reverse proxy; Git and Cargo.lock |

Select mutually compatible versions, audit licenses and advisories, pin Rust toolchain, commit Cargo.lock and pin image versions/digests in NOTE-01/03. No claim of current compatibility until builds pass. Use SQLx checked queries with committed offline metadata if macros require a live DB; CI validates metadata against migrated PostgreSQL. Keep dependencies minimal and add each only when used.

### 2.1 Module boundaries

`main` wires config, telemetry, DB pool, OIDC verifier, storage, router and graceful shutdown. `lib` exposes router assembly for tests. `authn` validates tokens and resolves identity; `authz` is the only permission decision layer; `db` owns transactions and repository queries; `users`, `teams`, `collections`, `notes`, `shares`, `revisions`, `organization`, `search`, `attachments` implement use cases; `errors` defines stable problem responses; `health` checks readiness; `openapi` assembles API contracts. No raw unrestricted repository calls from handlers. No parallel implementation of identity, catalog or authorization.

## 3. Identity, teams and ownership

Rauthy handles direct-password registration, passwords, administrator-managed recovery, passkeys/MFA, account suspension, login/logout, session and refresh token handling. Do not collect passwords in Notes endpoints, create local session tables, store refresh tokens or expose Rauthy admin credentials. Production registration restricted by default; document how admins enable self-registration, invite accounts and configure SMTP. A team invitation is application membership only, not account provisioning.

Public browser/native clients use authorization code + PKCE S256, exact redirect URI and appropriate state/nonce validation. For interactive CLI, Rauthy device authorization is preferred if the pinned version and client configuration support the required audience. Otherwise use an interactive PKCE example. Never enable password grant as a workaround. Configure API-specific audience (or explicitly documented Rauthy client audience binding), issuer and allowed scopes/clients; test with actual issued tokens, not just synthetic JWTs. A valid token for another client/service is not sufficient. Rauthy versions and client capabilities are validated in NOTE-03. Postman/Bruno use a bearer environment variable or OAuth helper, not exported real secrets.

API accepts only access tokens: signature against trusted JWKS, expected issuer and audience, allowlisted signing algorithms, token type/claims per Rauthy version, time validity with small configured skew, required subject and scope. Reject ID/refresh tokens, machine-only subjects for user endpoints, missing/invalid claims, wrong audience/issuer, expired tokens, unsupported algorithms and unsigned tokens. Cache keys with bounded TTL, rate-limited unknown-kid refresh, fail closed on unverifiable tokens. Do not log tokens. Verify at most five-minute access lifetime as proposed operational default; document actual suspension/logout delay. Where Rauthy supports authenticated introspection, qualify an optional stricter mode (fail closed if unavailable). Local disable and share/membership revocation are checked live, not embedded in JWT. Never claim logout invalidates already-issued JWTs instantly without evidence.

Provision a local user transactionally on first valid request by unique `(issuer, subject)`; use an internal UUID. Email/display name are mutable attributes, not ownership keys. Local login identifiers use the reserved notes.invalid domain; no mailbox verification or email delivery is needed. Do not trust email claims for identity matching. A suspended local user receives 403; no automatic resurrection. Account deletion is an explicit administrative process, not triggered by temporary identity-provider outages. Keep historical author IDs after deactivation; no cascade deletion of owned documents on account disable.

Team records and membership roles owner/admin/member (resource editor/viewer rights are independent of team roles) govern team administration, not private resource access. Owner transfer must be atomic and there must always be one owner. Team admins cannot read private content solely by virtue of team role. Invite using application user UUID with hashed opaque token, expiry, single-use acceptance and matching identity; do not leak identity existence to unauthorized callers. A user may belong to many teams. Directory queries return only self, permitted co-members or an explicitly discoverable exact identity. Direct sharing by known user UUID is allowed across teams; no global browsing. Team removal removes directory membership, not independent direct shares; explicit resource revocation remains required. This is a proposed personal-ownership model: team-owned notebooks and implicit team-wide access are deferred. Team membership alone never means content sharing.

## 4. Resource model and lifecycle

Each note and collection has exactly one immutable owner and at most one parent collection (nullable for root/unorganized). Nesting depth default 32, enforced for entire moved subtree; reject cycles, cross-owner parenting, self-parent and invalid/trashed targets. Owners can create root resources; authorized recipients may create children within a shared collection under the collection owner's ownership with creator attribution, if specifically allowed. This choice is explicit: UI/API documents ownership before creation. No moving existing resources between owners; explicit duplication by an authorized user creates independent ownership only if duplication permission allows, and copies no grants. Ownership transfer of notes/collections is deferred. Team ownership transfer is distinct.

Use adjacency list and recursive CTEs; avoid closure-table complexity until measured. Hierarchy and authorization checks run in one transaction. A shared collection exposes current and future active descendants; sharing an individual note never exposes ancestors, siblings, parent title/path or counts unless separately authorized. Redact inaccessible parent references and breadcrumbs; direct shared resource can appear as a virtual root. Deleting a collection soft-deletes the subtree as an atomic logical batch; store deletion operation ID and distinguish previously trashed descendants. Restore only that batch, never independently deleted content; require valid parent and authorization and revalidate exposure. A trashed or archived ancestor affects normal listings; archive hides by default but does not revoke existing direct access. Trash is owner-only; delete permissions for recipients are limited to authorized collection child operations and never purge. Existing grants on trashed resources are dormant; restoration must not revive grants invalidated by revocation and must revalidate active audience; if uncertain, require owner action. Purge permanently removes content/revisions and queues object deletion, subject to retention/backup limitations. No automated irreversible purge by default.

## 5. Content contract and revision history

`contentFormat` enum `plain_text`, `markdown`, `rich_text`; `contentSchemaVersion` integer, initial 1. `content` always JSONB object. Examples:

```json
{"contentFormat":"plain_text","contentSchemaVersion":1,"content":{"text":"Line 1\nLine 2"}}
```
```json
{"contentFormat":"markdown","contentSchemaVersion":1,"content":{"text":"# Meeting\n- [ ] Review"}}
```
```json
{"contentFormat":"rich_text","contentSchemaVersion":1,"content":{"type":"doc","content":[{"type":"paragraph","content":[{"type":"text","text":"Hello","marks":[{"type":"bold"}]}]}]}}
```

Text is UTF-8, preserves whitespace and Unicode; Markdown preserves original source, CommonMark plus GFM tables, task lists and strikethrough. No stored rendered HTML required. Treat raw HTML as inert/untrusted input and document safe rendering contract; do not fetch external links. Rich text is a documented restricted ProseMirror-compatible schema, not arbitrary ProseMirror extension data: doc, paragraph, headings, text, hardBreak, bullet/ordered lists, listItem, taskList/taskItem, blockquote, codeBlock, horizontalRule, table/row/header/cell, image/attachment reference; marks bold, italic, underline, strike, code, link, subscript/superscript, approved color/font/size/highlight and alignment attrs. Validate legal nesting, leaf types, marks, attr enum/ranges, table shape and merged cells; reject unknown types/attrs, invalid links (javascript/data/file), embedded executable HTML, foreign attachment IDs and oversized structures. Version schema explicitly; incompatible changes need migration or backwards support. No generic conversion endpoint in initial release; user can explicitly replace content and format in an ordinary versioned update; old content preserved in history. Conversion helper deferred.

Proposed configurable defaults: title 1–512 Unicode scalar values; note JSON encoded max 2 MiB; rich-text depth 32, nodes 20,000; list page 50/max 100; collection depth 32; attachment max 25 MiB; grant depth 16; share recipients 100 per configuration; per-user quota 1 GiB logical attachment bytes. Set request limits at proxy and API; stream attachment bodies; validate before DB writes. Reject duplicate JSON keys where security-sensitive; unknown fields rejected on mutations; do not treat missing as null. Never trust client-provided search text or owner/author.

Note version starts at 1; every accepted content/title change creates immutable complete snapshot in `note_revisions` in same transaction. Metadata changes (move/archive/delete/restore) increment resource version and audit; create snapshot for every version so revisions stay contiguous; snapshots include title/content/format/schema and author/time but historical collection placement is not restored. Revision restore creates new version with `restored_from_version`, never overwrites older snapshots or reinstates shares. Historical access is sensitive: proposed separate `readHistory` permission default false for recipients; owner has it; restore requires `edit` + `readHistory`, attachment references must still be valid and authorized. Compare via two authorized snapshots (structured old/new, no auto-merge). Revisions immutable to runtime application code; retention/purge explicitly documented. A stale write returns 409 only after checking current permissions; no current version leak to revoked readers.

## 6. Sharing and authorization specification

### 6.1 Capabilities and defaults

Owner has applicable rights; non-owner defaults read-only when granted, no further sharing, delegation, history, duplicate or export. `read` is mandatory for active grant; removing read means revoke/remove recipient. `edit`, `readHistory`, `share`, `delegateSharing`, `duplicate`, `export` apply to notes and collections as relevant; `createChildren`, `deleteChildren`, `moveChildren` apply to collections only. `delegateSharing` implies `share`; edit implies read. A collection edit permission can propagate content edit; child-management flags do not grant deletion of the collection itself. A grantor cannot grant any capability beyond the particular valid source grant, even if they have separate unrelated grants. No permission union to manufacture delegation. Independent grants may union for ordinary access, but each delegated recipient edge has one explicit source. No self-share, no sharing to owner, no delegation chain containing the same principal twice; independent direct grants from other grantors are allowed. Sharing is an explicit grant to a user, not a public link.

### 6.2 Model and grantor control

A `share` groups one resource and immutable grantor, with version and state. Each recipient grant has a stable grant ID, recipient UUID, capability mask/columns, optional source grant ID (null only for owner authority), status and timestamps. Grant IDs never reused. Record original source grant and resource scope; source may be a collection grant covering the target through current ancestry. Delegation from collection to note or nested collection requires `share` on applicable source; sharing a collection requires source scope covering the entire subtree, and may not expose resources outside authority. A delegated grant's flags must be subset of source; giving `share` requires source `delegateSharing`; giving `delegateSharing` requires source delegation. Owner root authority permits all applicable flags. Grantor may modify their own share while authorized; owner may inspect and revoke any grant rooted in owned resource but cannot impersonate its grantor. Recipient can remove their own incoming grant (leave), not edit its permissions. Only owner or authorized grantor can inspect full recipient config; ordinary recipient sees own effective capabilities and provenance necessary for use, not other recipient identities.

Creating share accepts one or more recipient entries with per-recipient permissions and optional `sourceGrantId` (required for non-owner). PATCH share uses full recipient replacement only when `recipients` supplied; omitted field leaves unchanged; individual POST/PATCH/DELETE supported. Validate entire update first; duplicates or invalid target fail whole transaction. Stable existing entries keep grant IDs; removed entries revoked; re-added entries new IDs. Expected share version required on every mutation except create; DELETE uses `?expectedVersion=N`; parent share version increases once per atomic update, including cascading changes to other share records. No implicit permission upgrades downstream.

### 6.3 Evaluation and revocation

For ordinary action: resolve active user and resource; owner shortcut subject to lifecycle; otherwise collect active direct and ancestor grants addressed to principal. A grant is valid only if its complete source chain is valid, each edge covers current resource by ancestry, each grantor matches parent recipient, parent permits sharing and delegation of flags, and all applicable states permit access. Traverse with bound and visited set, deny malformed/cyclic chains. Effective capabilities are union of independently valid paths; do not combine paths for delegation, moves that expose new audience or duplication of a subtree. Evaluate current policy for list/search/history/attachments and mutations. No stale permission cache.

When grantor removes recipient or sharing permission, revoke all downstream grants dependent on that authority (not unrelated grants). If reducing other flags, intersect descendant rights with new source flags and recursively revoke if read/required authority absent; increment affected shares and audit. If revoking delegation but retaining share, downstream grants may remain read/edit but must lose share/delegate flags and their downstream edges that depended on those rights. Do not auto-reactivate revoked edges or auto-increase rights after later upgrades. Re-add via explicit authorized share operation. Owner may revoke a downstream edge without removing other recipients; independent path retains access. Store materialized revocation/downgrade for durable semantics AND check live chain for defense in depth.

### 6.4 Inheritance and redistribution by moves

Inheritance is dynamic: collection grants cover descendants, including new children; direct grants remain independent on move. Before moving any note/collection, validate move rights on source/destination, ownership, hierarchy and full resulting audience/capabilities. A non-owner move that newly exposes or increases anyone's capabilities requires a valid single source with explicit sharing authority for affected resources and capability ceiling; initial conservative implementation rejects any audience expansion by non-owner (owner can perform it after explicit `confirmExposure:true` bound to current version). This is intentionally stricter than merely having edit rights; revisiting controlled non-owner exposure requires explicit design update. Deactivate dependent grants whose source scope is lost, never reactivate just by moving back. Prevent moving out from under restrictions to broaden effective access. Creation within shared collection requires createChildren and explicit acceptance of inherited audience. Collection duplication requires duplicate on all included content and must not preserve grants, hidden descendants or unauthorized history; fail if incomplete, not silently copy. Attachment content follows note authorization; no public object URLs. Readable content can still be manually copied externally; API controls cannot prevent photography or transcription.

### 6.5 Transaction and RLS implementation

Prioritize correctness for small teams: PostgreSQL transaction-scoped global advisory lock for all application writes affecting ownership, hierarchy, user enablement, grants, notes, attachments and ACL-visible state; authorized read transactions take shared variant of same lock before resolving state. Use READ COMMITTED with lock acquisition as first statement and authz queries after acquisition, consistent lock order (global then resource IDs sorted), bounded lock timeout and retry policy. All paths, including workers, use same protocol. This serializes writes deliberately; measure contention before replacing with scoped locks. No lock while waiting for network, upload or slow external I/O; authorize before staging and reauthorize at publication/download opening. Already-authorized response bytes cannot be recalled; define linearization at authorization transaction, no new download after revoke commits. For streaming, revoke does not retract bytes already delivered. RLS defense-in-depth: non-owner/NOBYPASSRLS runtime, FORCE RLS for protected tables as applicable, transaction-local actor context only (SET LOCAL/set_config local), policy functions with fixed search_path and tightly scoped grants; no caller-controlled actor parameter in exposed functions, no unreviewed SECURITY DEFINER bypass. Design/test recursive policy evaluation without recursion into same RLS tables (minimal private ACL projection/helpers). If a policy helper is privileged, review its exact privileges and results; no general-purpose bypass. RLS is not substitute for Rust authorization; do not claim defense against arbitrary SQL injection with actor-GUC design. Migration/admin roles separate and never used by HTTP. Tests use runtime role, pooled connections and alternating actors; verify every protected query incl aggregates. No app credentials to identity DB.

### 6.6 Critical authorization scenarios

| Scenario | Expected |
|---|---|
| Alice grants Bob edit, no share | Bob can save, cannot share or delegate |
| Alice enables Bob share, not delegate | Bob may grant Charlie read/edit within source; Charlie cannot reshare |
| Alice removes Bob share | Charlie's dependent access revoked; Alice's independent Charlie grant survives |
| Alice removes Bob edit | Descendants cannot retain edit via Bob; independent edit survives |
| Alice removes Bob recipient then re-adds | New grant ID; downstream remains revoked |
| Bob has read via one grant and share+read via another | May share read via latter; cannot combine separate edit flag |
| Note shared directly, parent private | Read note only, no parent metadata |
| Collection shared then new child | Child inherits; direct share on child stays independent |
| Non-owner moves into more widely shared collection | Denied; no exposure side effect |
| Share changed concurrently with save | Lock ordering ensures save before revoke or denied after; no stale ACL |
| User guesses attachment/revision/search ID | No content or metadata without applicable rights |

## 7. Relational schema blueprint

UUID PKs, timestamptz UTC, bigint versions >0, explicit NOT NULL, bounded text, named CHECK/FK/UNIQUE. IDs are server-generated; no reliance on UUID unguessability. All mutable entities have timestamps; owner and creator immutable unless explicit supported admin operation. No hard-delete cascades that accidentally erase independent grants or audit history. Use FK composite keys for same-owner parent and source scope where possible; remaining graph invariants transactional. Migration design in NOTE-02:

| Table | Key fields / constraints |
|---|---|
| users | id, issuer, subject unique, display_name, enabled, preferences JSONB, version |
| teams | id, name, description, owner_id, version, timestamps |
| team_members | (team_id,user_id) PK, role; one owner consistent with teams |
| team_invitations | id, team_id, target user (legacy email column retained), token hash unique, role, expiry, used/revoked |
| resources | id, kind note/collection, owner_id, created_by, parent_collection_id, version, archive/delete state, deletion_batch_id, timestamps; UNIQUE(id,owner_id), same-owner parent FK; parent must be collection |
| collections | resource_id PK/FK, name, description; subtype integrity enforced |
| notes | resource_id PK/FK, title, content_format, content JSONB, content_schema_version, search_text, search_vector |
| note_revisions | (note_id,version) PK, snapshot JSONB or typed columns, author_id, timestamp, restored_from_version; immutable |
| shares | id, resource_id FK, grantor_id, version, revoked_at, timestamps |
| share_recipients | id, share_id, recipient_id, source_grant_id self FK, permissions columns/mask, status, timestamps; partial unique active (share_id,recipient_id); indexed source |
| audit_events | id, actor, action, resource/share identifiers, bounded structured metadata (no note body or secret), timestamp, correlation_id; append-only |
| tags | id, owner_id, label, normalized label unique per owner |
| note_tags | note_id, tag_id, same owner, PK pair |
| user_resource_preferences | user_id, resource_id, favorite, pinned; unique pair; no access grant |
| attachments | id, note_id, object_key unique, sanitized display name, bytes, sha256, content_type, uploader, state, timestamps |
| revision_attachments | note_id, version, attachment_id, referential integrity; protects historical references |
| storage_jobs | id, operation, object_key, attempt_count, next_attempt, status; idempotent retry |

Single resource catalog avoids polymorphic share FK ambiguity. Subtypes require exactly one matching detail row; creation transactional and DB constraints/triggers qualified. Indices: parent/owner/state, membership user, grant recipient/source/share/resource, audit resource+timestamp, revision note/version, GIN search vector, attachment note/state, unique object key. Search vector derives from validated text extraction inside transaction; `simple` config default for multilingual notes, optional configured language strategy later. Use `websearch_to_tsquery` or parameterized plain queries; no raw dynamic SQL. Authorize before counting/ranking/snippets and paginate stable `(updated_at,id)` or `(rank,id)` with opaque bounded cursor; cursor never grants access. Search excludes archived/trash by default; explicit filters; no inaccessible counts or parent names. No mandatory external search engine.

## 8. REST contract (design, not running)

Base `/api/v1`; `/health/live`, `/health/ready`, `/openapi.json`, `/docs` service endpoints. JSON camelCase, UTC ISO 8601 dates, UUIDs, `expectedVersion` positive integer (limit to interoperable JS safe integer or use documented string before rollout). GET returns 200, POST create 201, mutations 200 or 204 consistently per route. Auth required except public health and intentionally configured docs; docs disabled/private in production by default. All list endpoints return `{items,nextCursor}` with bounded `limit` and `cursor`; unknown filters rejected. Errors `{error:{code,message,requestId,details?}}`; 400 malformed/invalid query, 401 invalid/missing bearer with WWW-Authenticate, 403 authenticated but prohibited action on visible resource, 404 nonexistent or not visible, 409 version/hierarchy/state conflict, 413 oversize, 415 unsupported type, 422 semantic validation, 429 rate limit, 503 dependency unavailable. No internal SQL/stack traces. Destructive versioned DELETE uses query `expectedVersion`; POST action bodies use `expectedVersion`. Read visibility before reporting conflicts. Define exact request/response schemas and examples with implementation, keep README and OpenAPI synchronized.

### 8.1 Route inventory and principal inputs

Each row is a planned contract; `{id}` UUID unless specified. `V` = expectedVersion. Owner or applicable capability always required in addition to bearer; no endpoint bypass.

| Method/path (prefix omitted) | Main request inputs | Authorization / success |
|---|---|---|
| GET /users/me | none | self; 200 |
| PATCH /users/me | V, displayName/preferences | self; 200 |
| GET /users/directory | exact query or permitted teamId, page | scoped directory; 200 |
| GET /teams | page | memberships; 200 |
| POST /teams | name, description | user; 201 |
| GET /teams/{id} | none | member; 200 |
| PATCH /teams/{id} | V, name/description | owner/admin; 200 |
| DELETE /teams/{id} | V | owner, no personal resource deletion; 204 |
| GET /teams/{id}/members | page | member; 200 |
| POST /teams/{id}/invitations | targetUserId, role | owner/admin; 201 |
| GET /teams/{id}/invitations | page | owner/admin; 200 |
| DELETE /teams/{id}/invitations/{inviteId} | none | owner/admin; 204 |
| POST /team-invitations/accept | token | matching identity; 200 |
| PATCH /teams/{id}/members/{userId} | V, role | owner/admin limited; 200 |
| DELETE /teams/{id}/members/{userId} | V | owner/admin limited or self; 204 |
| POST /teams/{id}/transfer-ownership | V, userId | owner; 200 |
| GET /collections | parentId (null/root), archived, page | visible; 200 |
| POST /collections | name, description, parentId?, acceptInheritedAccess? | owner root / createChildren; 201 |
| GET /collections/{id} | none | read; 200 |
| PATCH /collections/{id} | V, name/description | edit; 200 |
| DELETE /collections/{id} | V | owner/authorized child deletion; 204 |
| GET /collections/{id}/children | page | read; filtered collections; 200 |
| GET /collections/{id}/notes | page | read; filtered notes; 200 |
| POST /collections/{id}/move | V, parentId|null, confirmExposure | move + exposure check; 200 |
| POST /collections/{id}/duplicate | V, destinationParentId? | duplicate all; 201 |
| POST /collections/{id}/archive | V | owner/edit; 200 |
| POST /collections/{id}/unarchive | V | owner/edit; 200 |
| POST /collections/{id}/restore | V | owner; 200 |
| GET /notes | collectionId, archived, tagId, favorite, pinned, page | visible; 200 |
| POST /notes | collectionId?, title, format/schema/content, acceptInheritedAccess? | owner/createChildren; 201 |
| GET /notes/{id} | none | read; 200 |
| PATCH /notes/{id} | V, title and/or complete format/schema/content | edit; 200 |
| DELETE /notes/{id} | V | owner/authorized child deletion; 204 |
| POST /notes/{id}/move | V, collectionId|null, confirmExposure | move + exposure check; 200 |
| POST /notes/{id}/duplicate | V, destinationCollectionId? | duplicate; 201 |
| POST /notes/{id}/archive | V | owner/edit; 200 |
| POST /notes/{id}/unarchive | V | owner/edit; 200 |
| POST /notes/{id}/restore | V | owner; 200 |
| GET /notes/{id}/revisions | page | readHistory; 200 |
| GET /notes/{id}/revisions/{version} | positive version | readHistory; 200 |
| GET /notes/{id}/revisions/compare | fromVersion,toVersion | readHistory; 200 |
| POST /notes/{id}/revisions/{version}/restore | V | edit+readHistory; 200 |
| GET /notes/{id}/shares | page | owner or own outgoing configurations; 200 |
| POST /notes/{id}/shares | recipients[{userId,permissions,sourceGrantId?}] | owner or share; 201 |
| GET /collections/{id}/shares | page | owner or own outgoing configurations; 200 |
| POST /collections/{id}/shares | same recipient body | owner or share; 201 |
| GET /shares/{id} | none | grantor/owner; 200 |
| PATCH /shares/{id} | V, recipients complete replacement | grantor; 200 |
| DELETE /shares/{id} | V | grantor/owner; 204 |
| GET /shares/{id}/recipients | page | grantor/owner; 200 |
| POST /shares/{id}/recipients | V, recipients | grantor; 200 |
| PATCH /shares/{id}/recipients/{userId} | V, complete permissions | grantor; 200 |
| DELETE /shares/{id}/recipients/{userId} | V | grantor/owner; 204 |
| GET /shares/{id}/history | page | grantor/owner, scoped audit; 200 |
| GET /shared-with-me | type, page | current recipient; 200 |
| GET /shared-by-me | type, page | current grantor; 200 |
| DELETE /received-grants/{grantId} | V (share version) | recipient leave; 204 |
| GET /tags | page | owner tags or visible scoped note tags; 200 |
| POST /tags | label | owner; 201 |
| PATCH /tags/{id} | label | owner; 200 |
| DELETE /tags/{id} | none | owner; 204 |
| POST /notes/{id}/tags | V, tagId | owner/edit with same-owner tag; 200 |
| DELETE /notes/{id}/tags/{tagId} | V | owner/edit; 200 |
| PUT/DELETE /notes/{id}/favorite | none | read; 204 |
| PUT/DELETE /notes/{id}/pin | none | read; 204 |
| PUT/DELETE /collections/{id}/favorite | none | read; 204 |
| PUT/DELETE /collections/{id}/pin | none | read; 204 |
| GET /search | q, type, collectionId, archived, page | authorized results only; 200 |
| GET /trash | type, page | owner; 200 |
| DELETE /trash/{id} | V, confirm=true | owner permanent purge; 204 |
| POST /notes/{id}/attachments | multipart file, expectedVersion | edit; 201 |
| GET /notes/{id}/attachments | page | read; 200 |
| GET /attachments/{id} | none | read current or authorized history reference; 200 metadata |
| GET /attachments/{id}/content | optional range if implemented | same read; 200 bytes |
| DELETE /attachments/{id} | V (note version) | edit, reference constraints; 204 |
| GET /health/live | none | public minimal; 200 |
| GET /health/ready | none | public minimal; 200/503 |
| GET /openapi.json, /docs | none | configured; 200 |

Export permission reserved for future bulk export; no dedicated export endpoint in initial baseline. Attachment download is read access, not export. No password endpoints in Notes. Teams are organizational, not sharing principals. Tag renames and membership mutations follow documented concurrency (team version for membership; tag writes serialized with last-write behavior unless version added); avoid pretending every trivial preference toggle has revision history.

### 8.2 Example interaction (future executable after implementation)

```bash
export BASE_URL=https://notes.example.test
export ACCESS_TOKEN='<Rauthy access token>'
curl -fsS "$BASE_URL/api/v1/users/me" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -fsS -X POST "$BASE_URL/api/v1/notes" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"title":"Planning","contentFormat":"markdown","contentSchemaVersion":1,"content":{"text":"# Planning"}}'
# Set NOTE_ID from response; save version 1 to create version 2.
curl -fsS -X PATCH "$BASE_URL/api/v1/notes/$NOTE_ID" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"expectedVersion":1,"contentFormat":"markdown","contentSchemaVersion":1,"content":{"text":"# Revised planning"}}'
# Set RECIPIENT_ID from an authorized directory response.
curl -fsS -X POST "$BASE_URL/api/v1/notes/$NOTE_ID/shares" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d "{\"recipients\":[{\"userId\":\"$RECIPIENT_ID\",\"permissions\":{\"read\":true,\"edit\":true,\"share\":false,\"delegateSharing\":false}}]}"
```

Unset secrets after use; examples use placeholders only. README must provide Windows PowerShell `curl.exe` and JSON-file variants to avoid shell escaping issues, token acquisition instructions, complete input and response fields and statuses for every implemented endpoint, Postman/Bruno environment and test collections. Example snippets here are not verified against a live service.

## 9. Attachment persistence and failure handling

Local filesystem on a dedicated persistent volume is primary. Store opaque generated object keys, never use submitted filenames as paths. Canonicalize configured root, prohibit symlink traversal and unsafe path segments, keep files outside served web root. Streaming upload validates size/quota and computes SHA-256; do not trust declared MIME. Reject unsupported or unsafe inline types; downloads use attachment disposition, safe filename encoding, no-sniff, and no execution. Malware scanning deployment hook may be documented but not falsely marked implemented. Do not fetch remote URLs. Notes reference attachment IDs only; a note cannot attach another owner's blob by ID. Historical snapshots retain referenced immutable blobs. Deletion from current note is allowed only once current content no longer references it; history can still read it with readHistory. Purging note removes historical references and schedules physical deletion.

Object storage and SQL transactions are separate durability domains. Stage upload under a unique key; DB pending row and quota reservation under lock; durable file publish (atomic same-volume rename and sync where supported); reauthorize actor/expected note version and finalize row as ready in DB transaction. Never expose pending rows or release reservation twice. A failed commit after publish leaves recoverable pending object; cleanup job reconciles stale pending/orphan files with durable records and leases, never deletes ready/live objects. Delete creates durable idempotent storage job after last reference is removed; worker retries with bounded backoff, records failures, and checks references again before removing object. No holding DB transaction across upload/network. Tests kill/restart between steps, verify no dangling ready records, no unauthorized publication after revoke, and no data loss on retry. Document filesystem durability guarantees per OS. Quiesced backup includes files, DB and Rauthy state together.

S3-compatible adapter is a secondary proposed enhancement, not required for primary single-server release. Define a narrow storage interface but implement only used methods; test local backend thoroughly before adding remote. Azure/GCS direct adapters and presigned downloads deferred. Object store crate supports these backends if added later; feature availability is not proof that Notes integrates them.

## 10. Security and operations

Threats: unauthenticated traffic, malicious authenticated user, cross-team leakage, recipient redistribution, concurrent updates/revocations, unsafe content/links/uploads, leaked secrets, malicious client-supplied identifiers, database outage and partial writes. Trust boundary is server, not UI. TLS required in production, loopback development exception explicitly configured. Strict CORS allowlist; no wildcard credentialed origins; bearer API not cookie authenticated; Rauthy handles its own CSRF/session settings. Restrict forwarded headers to trusted reverse proxy. Rate limit by IP/identity with bounded memory and request/body/time limits; no reliance on rate limits for access control. Protect login rate limits in Rauthy. Validate configuration fail closed (non-dev HTTP, invalid issuer, public DB ports, default passwords, invalid secret files). Least-privilege container users, read-only root filesystem where compatible, no Docker socket, no privilege escalation, minimal capabilities, private network. Keep host/database access and backups restricted; encryption at rest via host volume/cloud disk and encrypted backups, not end-to-end encryption. Authorized server can read notes for search. Do not claim HIPAA or other compliance certification.

Log request ID, endpoint template, status, duration, sanitized actor ID and operational errors; never body, bearer, invite token, query containing search text, passwords or file content. Audit resource and sharing changes atomically with data mutation; store previous/new capability sets and recipient IDs, not note content; owner/grantor-scoped access. A failed auth may log security event separately with rate bounds. Health live = process alive, ready = DB reachable/schema current and required storage usable, issuer bootstrap verified; document runtime JWKS outage behavior (cached valid keys bounded). No secret/internal error detail in public responses. Graceful SIGTERM/Ctrl+C with shutdown timeout; stop accepting requests, finish in-flight work, close pool, recover pending jobs on startup. Document operational metrics (latency, errors, pool saturation, lock wait, storage jobs, disk usage, backup age); no mandatory external telemetry system.

## 11. Deployment and reproducibility

### 11.1 Primary single-host Compose topology

`compose.yaml` defines postgres, migration one-shot, api, rauthy, proxy; development target publishes loopback ports only. PostgreSQL init creates separate database roles/databases; credentials injected from protected files, not committed. Rauthy configuration and bootstrap pinned to its release docs; production SMTP and issuer/domain configured explicitly, initial admin secret rotated and bootstrap keys removed. Compose ordering includes DB health, successful migration, Rauthy readiness and API readiness; migration errors fail startup. DB data, attachment data, Rauthy state and TLS certificate data persist across `down`/`up`; warn that `down -v` destroys data. Restart policies appropriate for long-running services, not failed migrations. Compose secrets are mounted files, not a full encrypted secret manager; set host ACLs and avoid environment leakage. External database/issuer can be configured by explicit profile/override; no assumptions about cross-host storage. Pin official multi-arch base and Rauthy/PostgreSQL images at tested versions; produce AMD64 and ARM64 API images; verify actual image manifests, not just build claims.

Production proxy NGINX with HTTP/3 and native ACME selected by NOTE-15-NGINX (superseding the earlier Caddy decision); HTTPS for separate identity/API hostnames, trusted DNS and certificates, strict body/time limits; no raw Postgres or attachment volume exposed. Local dev uses explicit loopback domains/ports and dev-only credentials. For proxy issuer reachability on host and inside containers, test real discovery, JWKS and browser redirects from each environment. Do not bypass cert checks. No need for cloud provider credentials to deploy Compose on a VM.

### 11.2 Target matrix and acceptance distinctions

| Target | Native API | Full Compose | Evidence required |
|---|---|---|---|
| Windows 11 x64 | required, no WSL for native API | Linux containers via supported Docker Desktop | native release/test + Compose smoke including login |
| Ubuntu 24.04 LTS x64 | required | primary production | clean install and full end-to-end, backup/restore |
| Ubuntu 24.04 LTS ARM64 | target | primary architecture | build and actual ARM64 runtime test |
| macOS Intel | required | compatible Docker Linux VM | native release/test + Compose smoke |
| macOS Apple Silicon | required | compatible Docker Linux VM | native release/test + Compose smoke |
| physical Ubuntu host | required compatibility | primary | host install/restore record |
| AWS EC2, Azure VM, Google Compute Engine | Linux binary works in principle | primary cloud VM approach | provider-specific firewall/DNS/disk/HTTPS guide, real VM smoke when available |

Native API means local Rust process connecting to Rauthy/PostgreSQL (which may run in Docker or remote), not an unsupported promise that every dependency ships native binaries for every platform. Use PathBuf, portable shutdown, no shell from runtime, UTF-8 and opaque names, platform-native scripts (PowerShell and Bash), appropriate compiler/linker prerequisites and Rustls where compatible. Git LF rules for scripts. Avoid Linux-specific runtime code except explicit gated deployment features. Hosted CI may lack Docker on Windows/macOS; use native services or remote isolated fixtures for tests and self-hosted/physical runner evidence for actual Compose. Track each as PASS/FAIL/NOT RUN/BLOCKED with command, OS/arch, versions and log; no platform qualification by inference. Cloud VM guides are not proof of actual cloud deployment. Kubernetes, ECS/Cloud Run/Container Apps, distributed DB and HA are not primary deliverables.

### 11.3 Backup, recovery and upgrade

Single host is a failure domain; no HA guarantee. Document initial backup RPO/RTO goals (daily backup, restore time measured, not promised). Primary procedure quiesces API writes/storage worker and identity changes, snapshots/exports both databases with PostgreSQL tools and copies persistent attachment/Rauthy configuration/key data; use encrypted off-host backups with manifest/checksums and access restriction. Capture exact image/toolchain/migration versions. Test restore into isolated Compose project on clean volume; verify Rauthy login, note/revision/grant state, attachment hashes and denied access. Backups retain purged data until retention expires; document. Upgrade: backup first, pin next versions, run migrations once with SQLx lock, check schema compatibility, restart and smoke; rollback binary only if schema compatible, otherwise restore coordinated snapshot (warn about post-backup writes). Never silently apply destructive migrations on API boot. Provide disk-space and restore failure troubleshooting.

## 12. Verification strategy and release contract

Unit: typed content, rich text legal nesting, URL policy, permission lattice, grant chain evaluation, pagination encoding, config, error redaction. Database integration: constraints, migrations from empty and previous release, RLS runtime role, pooled connection reset, graph cycles, subtype integrity, same-owner hierarchy, owner transfer. Auth: real Rauthy tokens from two users and different clients, expiry, audience, wrong issuer, ID token, disabled account, key rotation, registration/recovery via SMTP, no password grant. API: every route happy path and at least one relevant negative case; compare OpenAPI/README/collections with router inventory. Security: test direct/indirect grant creation, editable recipient set, revocation cascade, independent path, history restriction, all list/search/tag/attachment routes, guessed IDs, moving and duplicating collections, concurrent save and revoke, concurrent recipient edits, no stale permissions; property tests generate acyclic grants and compare expected evaluator. Concurrency: barrier-controlled two writers same expected version (one success, one 409), transaction failure no partial snapshot, subtree operations atomic. Files: streamed limits, traversal names, foreign references, partial write and crash recovery, quota race, backup hash. System: clean Compose, restart, upgrade, backup/restore, no exposed DB, HTTPS and correct issuer, graceful stop. Run fmt, clippy, test, build --locked, dependency/advisory/license checks, secret scan and container scan with recorded exceptions. Performance: proposed smoke 30 active simulated users, 10,000 notes/1,000 collections and moderate grant fanout, report p50/p95, error and lock rates; initial target p95 <500ms for CRUD/list on documented 4-core/8GB host excluding uploads/login; tune only measured bottlenecks, not redesign without cause.

Release acceptance requires no known critical/high access-control defects, all initial-scope endpoints implemented/documented and full primary end-to-end run, verified persistence and restore, native target evidence and transparent platform/cloud gaps, real Git history. Any blocking missing runtime evidence stays BLOCKED/NOT QUALIFIED; never convert a design into a completion claim. No features added solely to create new PRs.

## 13. Repository and user-owned documentation

```
notes-service/
  README.md  CHANGELOG.md  CONTRIBUTING.md  LICENSE
  Cargo.toml  Cargo.lock  rust-toolchain.toml
  .gitignore  .gitattributes  .env.example  Dockerfile  compose.yaml
  src/  migrations/  tests/  scripts/  infrastructure/
  docs/DESIGN.md  docs/PR_PLAN.md  docs/openapi.yaml
  docs/deployment/  docs/BACKUP_RESTORE.md  docs/SECURITY.md
  api-clients/curl/  api-clients/postman/  api-clients/bruno/
  .github/workflows/ (or portable CI equivalents)
```

README begins with title then `## Personal Project Notes` and `<!-- BEGIN USER NOTES -->` / `<!-- END USER NOTES -->`. Bytes between markers belong to user, preserve exactly on every update including whitespace/line endings; fail documentation generation if markers missing/duplicated or content differs from input baseline. Do not restore template over user edits. Test with arbitrary Unicode, Markdown and whitespace; Git line-ending policy for README is LF but tooling must not normalize the protected block on edit. Document allowed manual edits. README includes dependency list and actual locked versions, Windows/Ubuntu/macOS and Compose installation, env table, Rauthy bootstrapping and token acquisition, endpoint inventory with methods/paths/headers/path/query/body inputs/constraints/statuses/responses/permissions, executable cURL Bash and PowerShell examples, Bruno/Postman import and environment setup, tests, backup, security, troubleshooting, release and Git instructions. Long reference may be generated from OpenAPI but must remain present in README as requested. No real credentials in examples. Docs current per PR; final qualification tests examples against actual service.

Git initialized before implementation; commit design changes honestly, then each logical code/test/doc change. Use `chore(NOTE-01): ...` etc, feature branches and non-fast-forward merge after gates (or documented direct baseline commits), annotated `note-01` etc only after complete; version tag `v1.0.0` only after release gate. Do not fabricate previous commits or remote PRs. Preserve `.git` in repository ZIP and full refs in `git bundle create ... --all`, verify by cloning and `git fsck`; provide patch against prior milestone (`git diff --binary old new`), PR report and changelog. User changes from newer source must be incorporated before next PR, never restart history. No secrets or build output in Git. Release executable archives per verified platform, checksums and image digests. License not selected by user; record decision before public release rather than assume a license.

## 14. References and implementation checks

Consult pinned-release documentation rather than copying moving `latest` configuration. These sources informed the design (accessed 2026-12-14); they do not certify implementation:

- Rauthy project: https://github.com/sebadob/rauthy ; docs: https://sebadob.github.io/rauthy/ ; bootstrap: https://sebadob.github.io/rauthy/config/bootstrap.html ; config: https://sebadob.github.io/rauthy/config/config.html ; releases: https://github.com/sebadob/rauthy/releases
- Rauthy Rust client: https://docs.rs/rauthy-client/latest/rauthy_client/ (Axum/device-code support; verify audience and token type against pinned release).
- PostgreSQL JSONB: https://www.postgresql.org/docs/18/datatype-json.html ; RLS: https://www.postgresql.org/docs/18/ddl-rowsecurity.html ; recursive CTEs: https://www.postgresql.org/docs/17/queries-with.html ; full-text search: https://www.postgresql.org/docs/current/functions-textsearch.html
- Rust object store: https://docs.rs/object_store/latest/object_store/ ; local durability: https://docs.rs/object_store/latest/object_store/local/struct.LocalFileSystem.html
- OIDC discovery: https://openid.net/specs/openid-connect-discovery-1_0.html ; PKCE RFC 7636: https://www.rfc-editor.org/rfc/rfc7636 ; device authorization RFC 8628: https://www.rfc-editor.org/rfc/rfc8628
- Docker Compose: https://docs.docker.com/compose/ ; Conventional Commits: https://www.conventionalcommits.org/

## 15. Remaining review points

Defaults D08–D17 are explicitly proposed, not user-confirmed. Most important: whether teams should own shared resources or only group users; whether to ship optional object-store adapters now; whether recipient history should default off; whether nested collection/child ownership semantics match desired workflow. No separate approval workflow or conversion API in baseline. Confirm or amend these before implementing affected PRs; NOTE-01 can establish foundation without resolving optional enhancements. See PR_PLAN.md for gated sequence.
