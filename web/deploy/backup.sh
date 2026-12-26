#!/usr/bin/env bash
# One sealed copy of Primnox Web's database:  backup.sh <folder>
#
# Two files: public (the chats, already sealed by the browsers; roles; the rules in `private`) and auth (who has an
# account, without which the chats belong to nobody). Each is checked, then sealed with age for the one person who
# holds the other half of the key: what runs this can make a copy and never read one.
#
# The two escrow tables go without their rows. They hold words and keys as people typed them, and somebody who
# switches escrow off is told the copies are deleted.
#
#   BACKUP_DATABASE_URL    the database. For GitHub's machines the "Session pooler" address: they have no IPv6
#   BACKUP_AGE_RECIPIENT   the public half: age1…
set -euo pipefail
: "${BACKUP_DATABASE_URL:?set it to the address of the database}"
: "${BACKUP_AGE_RECIPIENT:?set it to the public half of the age key, age1…}"
to=${1:?say which folder to put it in}
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Held to Supabase's own authority, as the server does (web/server/src/db.ts); anything already set goes first.
if [[ -z ${PGSSLMODE:-} && $BACKUP_DATABASE_URL == *.supabase.co* ]]; then
  sed -n '/-----BEGIN/,/-----END/p' "$here/../server/src/supabase-ca.ts" | sed 's/^.*`//' > "$work/ca.crt"
  export PGSSLMODE=verify-full PGSSLROOTCERT="$work/ca.crt"
fi

pg_dump "$BACKUP_DATABASE_URL" --format=custom --no-owner --schema=public --schema=private \
  --exclude-table-data='public.beta_*escrow' --file="$work/public"
pg_dump "$BACKUP_DATABASE_URL" --format=custom --no-owner --data-only \
  --table=auth.users --table=auth.identities --file="$work/auth"

# A copy without the chats is not a copy: said here, not on the day it is needed.
pg_restore --list "$work/public" | grep -q 'TABLE DATA public records ' || { echo 'The chats are not in it. Nothing was kept.' >&2; exit 1; }
pg_restore --list "$work/auth" | grep -q 'TABLE DATA auth users ' || { echo 'The accounts are not in it. Nothing was kept.' >&2; exit 1; }

mkdir -p "$to"
at=$(date -u +%Y-%m-%dT%H%M%SZ)
for part in public auth; do
  age --encrypt --recipient "$BACKUP_AGE_RECIPIENT" --output "$work/$part.age" "$work/$part"
done
for part in public auth; do mv "$work/$part.age" "$to/primnox-web-$at.$part.age"; done
echo "primnox-web-$at"
