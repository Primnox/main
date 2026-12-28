-- Asking Primnox for AI credits, and using them in the desktop app too (web/server/src/credits.ts).
--
-- Run this BEFORE the server that needs it goes out: it writes tester_model_keys.place with every new key.
--
-- credit_requests: somebody asked. `kind` is "first" for a person with none, "more" for one whose credits are used up
-- for now. One open request per person, held by the index, however often the button is pressed.
--
-- tester_model_keys.place: a person has at most one key that can spend in each place. The web keeps its key in the
-- person's encrypted vault, which the desktop app can't open, so the desktop has one of its own; before this, one asking
-- for a key switched the other's off. What both spend counts against the same person's limits (tester-limits-db.ts).
--
-- No RLS policies: only the server (service role) reads or writes these.

create table if not exists credit_requests (
  id         uuid primary key default extensions.uuid_generate_v4(),
  user_id    uuid not null,
  kind       text not null check (kind in ('first', 'more')),
  note       text check (note is null or length(note) <= 500),
  state      text not null default 'pending' check (state in ('pending', 'approved', 'declined')),
  created_at timestamptz not null default now(),
  decided_at timestamptz,
  decided_by text
);
alter table credit_requests enable row level security;

create unique index if not exists idx_credit_requests_one_open on credit_requests (user_id) where state = 'pending';
create index if not exists idx_credit_requests_user on credit_requests (user_id, created_at desc);
create index if not exists idx_credit_requests_open on credit_requests (created_at) where state = 'pending';

alter table tester_model_keys
  add column if not exists place text not null default 'web' check (place in ('web', 'desktop'));

create unique index if not exists idx_tester_model_keys_active_place on tester_model_keys (user_id, place) where disabled_at is null;
drop index if exists idx_tester_model_keys_active_unique;
