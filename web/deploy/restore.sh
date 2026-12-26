#!/usr/bin/env bash
# Puts a copy made by backup.sh into a new, empty database:  restore.sh <path>/primnox-web-2026-12-26T031700Z
#
# It stops when there are accounts or tables there already: a copy is never laid over somebody's data.
#
#   RESTORE_DATABASE_URL   the new database
#   BACKUP_AGE_KEY         the file with the private half of the key: AGE-SECRET-KEY-1…
set -euo pipefail
: "${RESTORE_DATABASE_URL:?set it to the address of the new database}"
: "${BACKUP_AGE_KEY:?set it to the file with the private key}"
from=${1:?say which copy, without .public.age}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

there=$(psql "$RESTORE_DATABASE_URL" -XAtc "select (select count(*) from pg_tables where schemaname = 'public') + (select count(*) from auth.users)")
[[ $there == 0 ]] || { echo 'That database is not empty. Make a new Supabase project and restore into that.' >&2; exit 1; }

for part in public auth; do age --decrypt --identity "$BACKUP_AGE_KEY" --output "$work/$part" "$from.$part.age"; done

# As migration 0001 begins: the ids of some tables are made with it, and an extension is in no copy of a schema.
psql "$RESTORE_DATABASE_URL" -Xqc 'create extension if not exists "uuid-ossp" with schema extensions'
into() { pg_restore --dbname="$RESTORE_DATABASE_URL" --no-owner --exit-on-error --single-transaction "$@"; }
pg_restore --list "$work/public" > "$work/list"

# Every project has the schema `public` already; what stands in it is what the copy brings.
grep -v -e ' SCHEMA - public ' -e ' ACL ' "$work/list" > "$work/things"
into --use-list="$work/things" "$work/public"

# Who may do what, by itself and last. A project gives the public keys everything on each table as it is made, and a
# copy can only say what is allowed, not what was taken away: what migration 0012 closed was open again (backup.test.sh).
psql "$RESTORE_DATABASE_URL" -Xq -v ON_ERROR_STOP=1 -c "
  revoke all on all tables    in schema public, private from anon, authenticated, service_role;
  revoke all on all sequences in schema public, private from anon, authenticated, service_role;
  revoke all on all functions in schema public, private from anon, authenticated, service_role;"
grep ' ACL ' "$work/list" | grep -v -e ' DEFAULT ACL ' -e ' SCHEMA public ' > "$work/rights"
into --use-list="$work/rights" "$work/public"

into --data-only "$work/auth"
psql "$RESTORE_DATABASE_URL" -XAtc "select (select count(*) from auth.users) || ' accounts, ' || (select count(*) from public.records) || ' records'"
