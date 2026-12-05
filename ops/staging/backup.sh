#!/bin/sh
# Run under the restricted backup operator on an isolated staging host.
set -eu
umask 077
: "${COMPOSE_PROJECT_NAME:?}" "${BACKUP_KEY_FILE:?}" "${BACKUP_REMOTE:?}"
work=$(mktemp -d)
trap 'rm -f -- "$work/archive.enc"; rmdir -- "$work"' EXIT
stamp=$(date -u '+%Y%m%dT%H%M%SZ')
unique=${work##*.}
uv run --project backend --locked --group ops python -m ops.backup backup \
    --project "$COMPOSE_PROJECT_NAME" --archive "$work/archive.enc" --key "$BACKUP_KEY_FILE"
rclone copyto --immutable --quiet "$work/archive.enc" "$BACKUP_REMOTE/$stamp-$unique.enc"
printf '%s\n' 'signal_backup_upload_succeeded'
