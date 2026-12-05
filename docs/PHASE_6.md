# Phase 6 private operations profile

The base and accounts Compose files remain development configurations. The private profile layers `compose.private.yaml` on top, terminates HTTPS in the existing Nginx gateway, keeps the host port on loopback, separates PostgreSQL credentials by role and supports two API replicas. Keep the gateway as the single trusted ingress. Access through a separately authorized private tunnel or network still requires target-host verification. Public rollout is outside this profile.

## Deploy and rehearse

1. Set up a fresh Docker project and data volume. Do not attach the development database volume. Provide distinct, independently generated admin, migration and runtime password files and a gateway TLS certificate/key through secrets. Keep secrets outside Git with a restricted parent directory and permissions that allow the container users to read just their mounted secrets. Set `DB_PASSWORD_FILE` to the admin password file and `PRIVATE_SECRET_DIR` to the directory containing the other files. Match `PRIVATE_ORIGIN` exactly to the HTTPS browser origin.
2. For a **disposable** localhost rehearsal, use `uv run --project backend --locked --group ops python ops/rehearse.py prepare` to generate a self-signed certificate and ignored secrets under `data/private`. Use a trusted certificate on the actual target host. Set `DB_PASSWORD_FILE=./data/private/admin-password` for the rehearsal.
3. Start `docker compose -p signal-private -f compose.yaml -f compose.accounts.yaml -f compose.private.yaml up --build --scale api=2 --wait`. If another Signal Check stack is running, use nonoverlapping detector, edge and storage subnets and keep its gateway address within the detector subnet and outside the dynamic allocation range. The private gateway uses port 8443 by default. Run `uv run --project backend --locked --group ops python ops/rehearse.py verify` for the disposable stack. This shuts down and restarts its database during verification and creates an isolated restored database.
4. Verify the certificate chain and hostname, confirm there is no route around the gateway to an API or database port, and validate identity accounting from separate known clients on the target host. Keep raw request and SQL parameter logging disabled. The container-local web health probe skips verification for its own health query. The external rehearsal validates the pinned certificate and IP SAN.

The bootstrap administrator provisions a schema owner for migrations and a distinct runtime role. The one-shot migration service applies checksum-tracked changes transactionally. Runtime verifies the installed schema and receives only table permissions needed for its application operations. The migration and admin secrets are absent from the running API. Do not promote an older API against a schema it rejects. Roll back by pairing a compatible database and image or using a reviewed forward migration. Preserve the previous image digests and encrypted backup.

## Reliability and telemetry

Nginx overwrites forwarded identity and applies shared per-client gateway limits, including a separate eight-per-minute rate for registration, login and account deletion with a seven-request burst allowance. Uvicorn accepts forwarded identity only from the gateway address. The private profile assumes a direct, single HTTPS gateway. A second proxy requires an explicitly configured and verified trust boundary. Multiple gateways require shared or independently coordinated admission controls.

Sessions and the bounded login budget are PostgreSQL-backed across replicas. The login budget uses keyed buckets and a single atomic write. Rare bucket collisions share a budget. Anonymous screening can continue during a database interruption. Persistence and account endpoints fail closed. Feedback IDs remain in the analyzer process; the gateway uses consistent client hashing to keep analyses and feedback together during steady operation. A replica restart or route change can invalidate recent feedback IDs. This profile does not guarantee feedback availability during failover.

Scrape local `/internal/metrics` from each API container using a loopback collector. The gateway never proxies this endpoint. The JSON contains counts by fixed route and status, cumulative latency buckets, and latest readiness probe result for PostgreSQL. Counters reset on restart. It carries no request contents, account identifiers, or client addresses. Aggregate across replicas and derive rates from counter deltas. Gateway failure events complement the app counters with pre-upstream failures.

Suggested starting alerts, subject to target-host validation:

| Trigger | Operator action |
|---|---|
| Database readiness fails three consecutive polls | Check PostgreSQL health, recent migrations, connectivity and slot exhaustion. Preserve anonymous screening. |
| Five-minute API 5xx fraction exceeds 2% with at least 100 requests | Check gateway failures, database readiness, container restarts and saturation. |
| Login 401 or 429 counts grow above the established host baseline | Verify gateway identity and rate controls, inspect fixed-label counters, and restrict abusive ingress. |
| Certificate expiry within 14 days or latest backup misses its scheduled interval | Rotate the certificate or repair the backup job and rehearse restore. |

These are alert configuration starting points. Phase 6 adds no workload benchmark. Earlier local measurements remain documented separately. [Previous benchmark](PERFORMANCE.md)

## Data protection and incident response

Use the operator-only backup helper with `--project signal-private --key <restricted-hex-key-file> --archive <private-encrypted-path>`. The `backup` action encrypts a bounded PostgreSQL archive with AES-256-GCM before writing a file. It does not overwrite existing backups and caps plaintext at 64 MiB. Keep the key separately, restrict archive access, rotate and expire backups within 30 days, and use a monitored backup solution for larger databases.

For a restore, quiesce source writes and keep the candidate isolated. Use `restore` with `--target signal_restore_<suffix> --confirm-writes-frozen`. It authenticates the archive before database operations, requires the current authoritative live database to reconcile known deletions, applies history retention, and clears all restored sessions and transient budgets. It never replaces the application database. If the authoritative source is lost, this helper cannot guarantee reconciliation; keep the restore isolated until a separately maintained deletion ledger can be applied. Review the restored schema, ownership, grants, deletion decisions and health before any manual cutover. A failed candidate remains isolated for investigation.

For suspected credential exposure, restrict ingress, revoke affected sessions, rotate secrets and certificates, and compare fixed-label telemetry with the deployment timeline. Never include request bodies, raw URLs, login identifiers, password hashes, or tokens in incident exports. Review access to backups and reconcile data deletion before recovery. Public readiness still requires verification of the real ingress, monitoring and alert delivery, multi-host failure handling, backup scheduling and a disaster-recovery deletion ledger.
