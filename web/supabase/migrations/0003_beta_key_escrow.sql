-- BETA ONLY. Plaintext escrow of the keys that open a tester's data, so the
-- operator can recover somebody who has lost them. This deliberately breaks
-- the promise the recovery words exist to make, for the accounts that opt in.
--
-- Supersedes 0002_beta_passphrase_escrow.sql, which was never applied: that
-- table is keyed by user_id alone, so a desktop row would overwrite the same
-- person's web row, and a second laptop would overwrite the first. The key
-- here is (user_id, kind, device_id) — one person, one kind of secret, one
-- computer.
--
-- What lands here, from the desktop app, only when the person switched escrow
-- on in Settings > Account:
--   desktop_recovery_words — the 12 words for that computer's local vault
--   desktop_github_token   — the primnox-data App token pair, as JSON
--
-- Anyone who can read this table can open that person's entire backup: the
-- words decrypt it and the token fetches it. Treat a leak as a full breach of
-- every tester in it.
--
-- REMOVE BEFORE GENERAL AVAILABILITY:
--   1. ship a build without the escrow toggle, so no new rows are written
--   2. DROP TABLE beta_key_escrow;

create table if not exists beta_key_escrow (
  user_id    uuid not null,
  kind       text not null,
  device_id  uuid not null,
  secret     text not null,
  label      text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  primary key (user_id, kind, device_id)
);

alter table beta_key_escrow enable row level security;

-- The desktop app writes as the person, with their own access token and the
-- public anon key. There is no service key in a desktop build, so this policy
-- is the only thing standing between one tester and another's keys.
drop policy if exists beta_key_escrow_owner on beta_key_escrow;
create policy beta_key_escrow_owner on beta_key_escrow for all
  using (user_id = auth.uid())
  with check (user_id = auth.uid());

-- The operator reads the table in the Supabase dashboard (which bypasses RLS);
-- this index is for "show me everything for the tester who just emailed".
create index if not exists idx_beta_key_escrow_user on beta_key_escrow (user_id);
