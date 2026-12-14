-- The full admin dashboard (web/server/src/admin.ts).
--
-- roles: per-person credit settings. `paused` stops their beta credit until an
-- admin turns it back on; the *_usd columns override the default limits.
--
-- beta_notice: when a person was shown the beta condition ("the Primnox team
-- can read your chats during the beta"). Admins can open someone's chats only
-- after this, and never for an account with its own passphrase (the server
-- can't open those; the admin's browser tries the built-in key and fails).
--
-- turn_stats: how replies on beta credit went, with no text: model, tokens,
-- time to first word, total time, how it ended. Sent by the browser.
--
-- admin_log: who changed what for whom, and who opened whose chats.
--
-- No RLS policies: only the server (service role) reads or writes these.

alter table roles
  add column if not exists paused boolean not null default false,
  add column if not exists five_hour_usd numeric check (five_hour_usd is null or five_hour_usd >= 0),
  add column if not exists week_usd numeric check (week_usd is null or week_usd >= 0),
  add column if not exists month_usd numeric check (month_usd is null or month_usd >= 0);

alter table tester_model_keys drop constraint if exists tester_model_keys_paused_window_check;
alter table tester_model_keys
  add constraint tester_model_keys_paused_window_check
  check (paused_window in ('five_hour', 'week', 'month', 'manual'));

create table if not exists beta_notice (
  user_id uuid primary key,
  version int not null,
  seen_at timestamptz not null default now()
);
alter table beta_notice enable row level security;

create table if not exists turn_stats (
  id             bigserial primary key,
  user_id        uuid not null,
  at             timestamptz not null default now(),
  model          text not null check (length(model) <= 200),
  input_tokens   int check (input_tokens is null or input_tokens >= 0),
  output_tokens  int check (output_tokens is null or output_tokens >= 0),
  first_token_ms int check (first_token_ms is null or first_token_ms >= 0),
  total_ms       int check (total_ms is null or total_ms >= 0),
  status         text not null check (status in ('completed', 'failed', 'cancelled')),
  error_code     text check (error_code is null or length(error_code) <= 64),
  -- Jev (web/client/src/model/jev.ts): its tier, whether the free router
  -- couldn't take it and it switched, the model that actually answered, and why.
  tier           text check (tier is null or tier in ('free', 'low', 'medium')),
  rerouted       boolean not null default false,
  served_model   text check (served_model is null or length(served_model) <= 200),
  reason         text check (reason is null or length(reason) <= 80)
);
create index if not exists idx_turn_stats_user_at on turn_stats (user_id, at desc);
create index if not exists idx_turn_stats_at on turn_stats (at desc);
-- Free requests are counted per minute and per day across everyone (/jev/status).
create index if not exists idx_turn_stats_free on turn_stats (at desc) where tier = 'free' or rerouted;
alter table turn_stats enable row level security;

create table if not exists admin_log (
  id      bigserial primary key,
  at      timestamptz not null default now(),
  actor   text not null,
  action  text not null,
  target  text,
  detail  jsonb
);
create index if not exists idx_admin_log_at on admin_log (at desc);
alter table admin_log enable row level security;
