-- A key can now be paused for the person's calendar month too (tester-limits.ts):
-- OpenRouter's $1 cap is per key, and a fresh key starts its month at $0.
alter table tester_model_keys drop constraint if exists tester_model_keys_paused_window_check;
alter table tester_model_keys
  add constraint tester_model_keys_paused_window_check
  check (paused_window in ('five_hour', 'week', 'month'));
