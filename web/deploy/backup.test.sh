#!/usr/bin/env bash
# A copy that was never put back is not known to be one. This makes a database with the real migrations, copies it
# with backup.sh, puts it into an empty one with restore.sh, and holds the two against each other.
#
# Needs age and a Postgres it may make databases on:  PGHOST=… PGUSER=… backup.test.sh
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
one=pnx_backup_test_$$ two=pnx_restore_test_$$
trap 'for d in $one $two; do dropdb --if-exists "$d"; done; rm -rf "$work"' EXIT
sql() { psql -X -v ON_ERROR_STOP=1 -qAt "$@"; }

# What a new Supabase project has before any migration, as far as ours lean on it.
for role in anon authenticated service_role; do
  sql -d postgres -c "do \$\$ begin create role $role; exception when duplicate_object then null; end \$\$"
done
for db in $one $two; do
  createdb "$db"
  sql -d "$db" <<'SQL'
create schema extensions;
create schema auth;
create table auth.users (id uuid primary key, email text, encrypted_password text, email_confirmed_at timestamptz,
  last_sign_in_at timestamptz, created_at timestamptz default now(), raw_app_meta_data jsonb);
create table auth.identities (id uuid primary key, user_id uuid references auth.users (id) on delete cascade, provider text);
create table auth.sessions (id uuid primary key, user_id uuid references auth.users (id) on delete cascade);
create function auth.uid() returns uuid language sql stable as $$ select null::uuid $$;
create schema storage;
create table storage.buckets (id text primary key, name text, public boolean, file_size_limit bigint);
create table storage.objects (id uuid default gen_random_uuid() primary key, bucket_id text, name text, metadata jsonb);
alter table storage.objects enable row level security;
create function storage.foldername(name text) returns text[] language sql as $$ select string_to_array(name, '/') $$;
create publication supabase_realtime;
grant usage on schema public to anon, authenticated, service_role;
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public grant all on functions to anon, authenticated, service_role;
alter default privileges in schema public grant all on sequences to anon, authenticated, service_role;
SQL
done
for m in "$here"/../supabase/migrations/*.sql; do sql -d "$one" -f "$m" > /dev/null; done
sql -d "$one" <<'SQL'
insert into auth.users (id, email, encrypted_password) values ('11111111-1111-1111-1111-111111111111', 'ada@example.com', '$2a$x');
insert into auth.identities values ('22222222-2222-2222-2222-222222222222', '11111111-1111-1111-1111-111111111111', 'email');
insert into records (user_id, id, kind, conversation_id, seq, ts, deleted, body)
  select '11111111-1111-1111-1111-111111111111', 'conv_' || n, 'conv', 'conv_' || n, n, n, false, '2.sealed' || n from generate_series(1, 500) n;
insert into beta_passphrase_escrow (user_id, passphrase) values ('11111111-1111-1111-1111-111111111111', 'typed in the clear');
SQL

age-keygen -o "$work/key" 2> /dev/null
address() { echo "postgres:///$1"; }
name=$(BACKUP_DATABASE_URL=$(address "$one") BACKUP_AGE_RECIPIENT=$(age-keygen -y "$work/key") "$here/backup.sh" "$work/out")
[[ $(ls "$work/out" | wc -l) == 2 ]] || { echo 'expected two files'; exit 1; }
! grep -aq 'ada@example.com' "$work"/out/* || { echo 'an address can be read in the copy'; exit 1; }
RESTORE_DATABASE_URL=$(address "$two") BACKUP_AGE_KEY="$work/key" "$here/restore.sh" "$work/out/$name"

look() {
  sql -d "$1" <<'SQL'
select 'record', id, seq, body from records order by seq;
select 'account', id, email, encrypted_password from auth.users;
select 'identity', id, user_id, provider from auth.identities;
select 'table', relname, relrowsecurity from pg_class where relnamespace = 'public'::regnamespace and relkind = 'r' order by 2;
select 'rule', tablename, policyname, cmd, qual, with_check from pg_policies where schemaname = 'public' order by 2, 3;
select 'may', table_name, grantee, privilege_type from information_schema.role_table_grants
 where table_schema = 'public' and grantee in ('anon', 'authenticated', 'service_role') order by 2, 3, 4;
select 'may call', routine_schema, routine_name, grantee from information_schema.role_routine_grants
 where routine_schema in ('public', 'private') order by 2, 3, 4;
select 'trigger', tgname, tgrelid::regclass, pg_get_triggerdef(oid) from pg_trigger where not tgisinternal order by 2, 3;
select 'schema', nspname, nspacl from pg_namespace where nspname in ('public', 'private') order by 2;
select 'index', indexname, indexdef from pg_indexes where schemaname = 'public' order by 2;
SQL
}
look "$one" > "$work/one"; look "$two" > "$work/two"
diff "$work/one" "$work/two" || { echo 'what came back is not what went in'; exit 1; }
[[ $(grep -c '^record' "$work/two") == 500 && $(grep -c '^rule' "$work/two") -gt 10 ]]
[[ $(sql -d "$two" -c 'select count(*) from beta_passphrase_escrow') == 0 ]] || { echo 'a passphrase came along'; exit 1; }

if RESTORE_DATABASE_URL=$(address "$two") BACKUP_AGE_KEY="$work/key" "$here/restore.sh" "$work/out/$name" 2> /dev/null; then
  echo 'it was laid over data that was there'; exit 1
fi
echo 'ok: what went in came back, sealed on the way'
