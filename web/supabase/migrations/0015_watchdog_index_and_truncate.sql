-- The watchdog asks, for every open turn, when its last event was. events had no index on turn_id, so each
-- answer read the whole table: 500 open turns over 140,000 events took 3.4 s, every 15 s. With this, 3 ms.
create index if not exists idx_events_turn on events (turn_id, ts);

-- Row-level security doesn't cover TRUNCATE, which Supabase grants with the rest. Its REST API has no way to
-- ask for one, so this closes nothing open today; it keeps a later SQL function from opening it.
revoke truncate on all tables in schema public from anon, authenticated;
alter default privileges in schema public revoke truncate on tables from anon, authenticated;
