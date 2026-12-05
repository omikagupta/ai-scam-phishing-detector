# Phase 5 design

Add optional accounts through a separate Compose overlay. Keep anonymous analysis on its current rules-only API. Introduce account and history routes under API v1 and a small account panel in the existing React dashboard. The optional stack adds PostgreSQL on a database-only internal network. No account data enters the model pipeline.

| Table | Records |
|---|---|
| accounts | UUID, unique normalized username, salted password digest, creation time |
| sessions | SHA-256 of a random bearer token, owner, creation and expiry. CSRF tokens derive from the bearer through a purpose-specific HMAC. |
| assessment_history | Association to an account plus assessment UUID, input type, risk band, ruleset and timestamp |
| schema_migrations | Applied version, SHA-256 and timestamp |

- Use parameterized SQL, foreign keys with cascading account deletion, owner predicates in every history operation, and opaque sessions. Set a Secure, HttpOnly, host-only SameSite=Strict cookie with a fixed 12-hour expiry. Require exact configured Origin for mutations and a session-bound CSRF header for authenticated writes, including saving a result. Registration and login also require exact Origin and JSON. Logout invalidates the server-side token. Usernames are ASCII and do not require email or other personal identifiers.
- Hash passwords with scrypt, random salts, N=32768, r=8, p=3; keep at most two concurrent hash operations. Add bounded per-peer and per-account login limits plus existing gateway quotas. Use fixed audit event labels and existing request latency/status. Exclude credentials, IPs, usernames, identifiers, tokens and submitted content from audit records. [Password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- Saving is off by default and requires an explicit per-analysis action. Store only derived metadata. Support metadata search, kind/risk filters, individual and bulk deletion. Keep at most 200 rows per account for 30 days. Expired records are excluded from reads immediately and purged periodically. Account deletion requires password re-entry and removes sessions and history together.
- Apply checksum-tracked migrations transactionally under a PostgreSQL advisory lock before API startup. The local overlay uses the database owner for bootstrap. Before wider operation, split the runtime and migration roles and test TLS ingress, encrypted backups, credential rotation, lockout recovery and sustained traffic. Keep the database port unpublished and the gateway loopback-only.
- Back up with an encrypted PostgreSQL custom-format dump in access-controlled storage. Set a separate backup expiry of at most 30 days. Restore into an isolated empty database with `pg_restore --exit-on-error --single-transaction`, verify schema checksums and health, and invalidate all restored sessions before exposing it. Replay approved deletion records or restore only an appropriately redacted copy before reconnecting users. The local overlay has no managed backup service. [PostgreSQL backup documentation](https://www.postgresql.org/docs/17/app-pgdump.html)

## Run locally

From the repository root, with Python 3.12 and Docker running:

```sh
python -c "from pathlib import Path; import secrets; p=Path('data/db-password'); p.parent.mkdir(exist_ok=True); p.open('x').write(secrets.token_hex(32))"
docker compose -f compose.yaml -f compose.accounts.yaml up --build --wait
```

Open http://127.0.0.1:8080 and expand **Account and saved history**. The exclusive-create command preserves an existing secret. Keep the ignored file accessible to the containers and restrict host access to its parent directory or filesystem ACL. Never commit the secret. On a custom loopback port, set both `WEB_PORT` and `ACCOUNT_ORIGIN` (for example `http://127.0.0.1:8081`). Use the same host spelling in the browser as in that configuration. The account workflow requires a browser that accepts Secure cookies on loopback or a trusted HTTPS endpoint.

Run `docker compose -f compose.yaml -f compose.accounts.yaml down` to stop the stack while preserving its named data volume. To return to anonymous-only mode, start `docker compose up --build --wait` after stopping the overlay. Startup applies any pending migration, and a mismatched applied checksum fails startup. A failed migration rolls back automatically. Release rollback across schema changes requires restoring the matching backup or running a reviewed forward migration.

## Operational boundaries

Use `docker compose logs api web` for fixed audit event counters and per-route latency/status. The gateway keeps forwarding-header sanitization and earlier rate limits. Account operations add peer and login-name limits in the existing single API process. A restart resets these rate counters, and public operation would require shared rate limiting and verified ingress identity. Username availability is visible during registration. The demo has no email verification, password-reset process or managed backup/deletion reconciliation.

Publish metrics only from fixed event and route labels. Keep access logs disabled or similarly filtered at any upstream. Database retention runs at startup and hourly. Backups can contain records deleted after the snapshot, so reconcile deletions before any restoration becomes user-facing.
