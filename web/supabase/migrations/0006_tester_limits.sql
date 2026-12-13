-- Beta testers' 5-hour and weekly spending windows (server: tester-limits.ts).
--
-- The server reads each tester key's running total from OpenRouter (a number,
-- never a message) and keeps it here as samples of the person's lifetime
-- spend. While a window is spent the key is paused at OpenRouter; paused_until
-- says when enough spend ages out. Monthly caps stay on the key itself.
--
-- No RLS policies: only the server (service role) reads or writes these.

alter table tester_model_keys
  add column if not exists usage_usd     numeric not null default 0,
  add column if not exists month_usd     numeric,
  add column if not exists checked_at    timestamptz,
  add column if not exists paused_until  timestamptz,
  add column if not exists paused_window text check (paused_window in ('five_hour', 'week'));

create table if not exists tester_usage_samples (
  user_id   uuid not null,
  at        timestamptz not null default now(),
  usage_usd numeric not null,
  primary key (user_id, at)
);

alter table tester_usage_samples enable row level security;
