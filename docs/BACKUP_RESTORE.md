# Cold Compose backup, isolated recovery and rollback (NOTE-14)

**Candidate tooling, not a verified restore.** This procedure is limited to the default single-server development Compose stack with its dedicated local volumes. It deliberately does not support a live filesystem copy, external PostgreSQL, custom storage drivers, managed databases or a production cluster. All operations require a trusted Docker daemon and exclusive operator control: prohibit concurrent Compose starts, upgrades, direct database sessions and volume access during the entire backup/restore. The script checks stopped containers before each copy but cannot prevent another administrator from racing it.

## Backup scope and protection

The six volume archives preserve the complete cold PostgreSQL cluster (both databases, roles and migration history), Rauthy data and generated configuration, immutable attachment files and both generated database credential volumes. Seven host secret files preserve the original database credentials and identity encryption/cluster/API keys. Do not regenerate identity keys. The manifest records SHA-256, byte sizes, source Git tree, Compose hash, source project and exact PostgreSQL and Rauthy image IDs. The backup is physical: restore with the same PostgreSQL and Rauthy images/architecture and exact committed source. It is not a cross-major PostgreSQL or cross-architecture migration mechanism.

Backups contain **plaintext confidential user data and credentials**. Store on an encrypted, private filesystem or encrypted backup system; restrict OS permissions (Windows ACLs require manual configuration), transfer over authenticated encrypted channels, and authenticate the manifest using your trusted backup system. SHA-256 detects corruption, not a malicious replacement of both manifest and data. Never put the directory, fixture, image exports or secrets in Git or share them as development artifacts. Keep an off-host copy and securely manage retention, including deleted data still present in older backups.

## Rehearsal (disposable default development stack)

Use a clean committed checkout, a dedicated local Docker context and explicit project names `notes-drill-source` and `notes-drill-restore`. Do not use these commands against a production system. Preserve exact Git source and images (for offline disaster recovery, use `docker image save` for the original PostgreSQL and Rauthy images and protect those archives; verify image IDs after loading). Ensure adequate free space for the full database, attachment bytes, archives and restored copies. Use the default ports, issuer and client configuration. Two separate ordinary Rauthy accounts must exist; no mailbox is required.

1. Build and launch the source stack (requires reviewed, committed `Cargo.lock`):

   ```sh
   python3 scripts/init-dev-secret.py
   docker compose -p notes-drill-source up --build -d --wait --wait-timeout 180
   python3 scripts/check-identity-deployment.py
   ```

2. Log in as two distinct users with `scripts/oidc-login.py` (use separate browser profiles or sign out between accounts). Set `NOTES_ACCESS_TOKEN_A` and `NOTES_ACCESS_TOKEN_B` to the two access tokens, without placing them in history, files or logs. Run the actual two-user workflow and seed a persistent disposable recovery fixture. Tokens expire after five minutes; obtain fresh ones as needed.

   ```sh
   python3 scripts/api-workflow.py --disposable
   mkdir -p backups
   chmod 700 backups
   python3 scripts/backup-fixture.py seed --disposable --fixture backups/fixture.json
   ```

   The fixture file stores test resource identifiers and expected content/byte hashes, not tokens. Protect it. It intentionally leaves only its newly created disposable resources in the source database.

3. Quiesce the stack. Block new requests, stop API and identity first, then stop database and mail. Check that PostgreSQL exited cleanly and all project containers are stopped. Do not use `down --volumes` or force-kill PostgreSQL.

   ```sh
   docker compose -p notes-drill-source stop -t 150 api rauthy
   docker compose -p notes-drill-source stop -t 90
   docker compose -p notes-drill-source ps -a
   python3 scripts/backup-restore.py backup --project notes-drill-source --directory backups/cold-001
   python3 scripts/backup-restore.py verify --directory backups/cold-001
   ```

   The backup script checks `pg_controldata` for a clean shutdown. It refuses non-local or unexpected volumes, active containers, existing backup directories, unsafe archive member types, and missing secret files. It never starts/stops services itself. Failure leaves partial output; it is not a backup until the manifest verifies. A backup may contain unused `.part` bytes; the service's restart reconciliation handles these, subject to actual qualification.

4. Copy the complete backup directory and fixture to protected off-host storage, retrieve into a new private location and verify again. Do not treat the original same-disk copy as a disaster-recovery test.

5. Restore in a **separate clean checkout at the same Git tree**, with no `secrets/` directory, no target project containers or volumes, and no active source services on the same host. The restore helper checks exact image IDs, creates stopped target containers/volumes, refuses a nonempty volume, restores numeric ownership and file modes and checks PostgreSQL's clean shutdown state again. It does not start services or automatically delete a partial target. If the original image is unavailable or the target fails its checks, stop and investigate; do not substitute a different image or force an overwrite. Docker daemon may prepopulate an image volume; the empty-volume guard intentionally fails if that happens.

   ```sh
   python3 scripts/backup-restore.py restore --project notes-drill-restore \
     --directory /private/restored-copy/cold-001 --confirm-isolated
   docker compose -p notes-drill-restore up -d --wait --wait-timeout 180
   python3 scripts/check-identity-deployment.py
   ```

6. Obtain **fresh tokens** by signing in as the original accounts to the restored Rauthy service (not using tokens issued before backup). Run the restore fixture with the new tokens:

   ```sh
   python3 scripts/backup-fixture.py verify --disposable --fixture /private/restored-copy/fixture.json
   ```

   Verify exact user UUIDs, note content and versions, original revision, active read-only grant, revoked note denial, edit denial and identical attachment digest. Test administrator-managed account recovery separately; confirm password recovery changes can be used to log in. Record real results and any errors, without retaining tokens. Repeat after a stop/start of the restored deployment. Recovery is not qualified just because the archive validates or a database starts.

## Upgrade and rollback

Before upgrading, record Git commit, reviewed lockfile, image IDs, runtime configuration, and a validated cold backup. Restore it to isolated volumes and prove login/content/revision/grant/file integrity; test migration upgrade on that isolated copy first. Never edit applied migrations; apply only new migrations with the migration role. Run the real migration integrity, constraints, RLS, search and identity tests. The service requires matching migration checksums and the previous binary is not guaranteed compatible with newer schema.

To roll back, stop the failing upgraded deployment and preserve its data separately for diagnosis. Restore the pre-upgrade cold backup into a fresh isolated project using the original committed source, images, secrets and volume set. Verify it before switching traffic; writes since backup will not be present. Do not point the old binary at the upgraded database or restore only the attachment volume/database independently. No point-in-time recovery, incremental backup, automatic scheduling or in-place destructive rollback is claimed. For production, NOTE-15 must adapt and qualify these procedures against the final HTTPS deployment and its actual configuration.

## Production profile addendum (NOTE-15, unqualified)

The default backup format (1) remains supported for development. The explicit `--production` flag requires a `notes-prod-*` project and selects `compose.production.yaml`, `.env.production` and format 4. It includes the existing six volumes plus `nginx_state`, the seven secret files, and the literal production environment. The checksums include all these files and the exact PostgreSQL, Rauthy and NGINX image IDs. Production restore refuses development backups or existing target projects and does not start containers. Use a separate isolated host (retain issuer/domain, prevent real DNS and outbound ACME contact during rehearsal). NGINX ACME state contains private certificate keys. Encrypt and authenticate the off-host backup independently.

```sh
docker compose --env-file .env.production -f compose.production.yaml -p notes-prod-staging stop
python3 scripts/backup-restore.py backup --production --project notes-prod-staging --directory backups/production-cold-001
python3 scripts/backup-restore.py verify --directory backups/production-cold-001
# On isolated host with exact clean checkout and matching images only:
python3 scripts/backup-restore.py restore --production --project notes-prod-restored --directory /private/production-cold-001 --confirm-isolated
```

Legacy format 2 (SMTP) and format 3 (Caddy) production backups must be verified and restored with their exact original checkout and images, not this tool. Format 4 deliberately rejects them rather than misinterpreting their certificate state. Development format 1 is unchanged. No production live backup/restore has been run. Fixed proxy subnet requires a separate isolated Docker host for restore if the original network exists. Review [PRODUCTION.md](PRODUCTION.md) and rehearse with disposable staging domains before relying on this.
