#!/bin/sh
# PostgreSQL image runs this only for an empty data volume.
set -eu
export PHASE_MIGRATOR="$(cat /run/secrets/migration_db_password)"
export PHASE_RUNTIME="$(cat /run/secrets/runtime_db_password)"
psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null 2>&1 <<'SQL' || { echo 'Database role bootstrap failed' >&2; exit 1; }
\getenv migrator PHASE_MIGRATOR
\getenv runtime PHASE_RUNTIME
CREATE ROLE signal_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD :'migrator';
CREATE ROLE signal_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD :'runtime';
REVOKE ALL ON DATABASE signal FROM PUBLIC;
GRANT CONNECT ON DATABASE signal TO signal_migrator, signal_runtime;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
ALTER SCHEMA public OWNER TO signal_migrator;
GRANT USAGE ON SCHEMA public TO signal_runtime;
SQL
