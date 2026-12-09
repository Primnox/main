-- Beta testers' model keys, paid from the operator's OpenRouter balance.
--
-- beta_testers: who may get one. The operator adds a row per tester in the
-- Supabase dashboard (email in lower case). Keep "Confirm email" on in
-- Supabase Auth, or anyone could sign up with a listed address.
--
-- tester_model_keys: one row per key the server created at OpenRouter. Only
-- OpenRouter's hash is kept, never the key itself; the tester holds the key
-- in their encrypted vault. The hash is what switches a key off.
--
-- Neither table has an RLS policy: only the server (service role) reads or
-- writes them.

create table if not exists beta_testers (
  email      text primary key,
  note       text,
  created_at timestamptz not null default now()
);

alter table beta_testers enable row level security;

create table if not exists tester_model_keys (
  id          uuid primary key default extensions.uuid_generate_v4(),
  user_id     uuid not null,
  key_hash    text not null,
  limit_usd   numeric not null,
  created_at  timestamptz not null default now(),
  disabled_at timestamptz
);

alter table tester_model_keys enable row level security;

-- At most one key able to spend per person, even if two requests race.
create unique index if not exists idx_tester_model_keys_active_unique
  on tester_model_keys (user_id) where disabled_at is null;

create index if not exists idx_tester_model_keys_user_created
  on tester_model_keys (user_id, created_at);
