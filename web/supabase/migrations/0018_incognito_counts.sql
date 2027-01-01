-- How incognito chats go, as a day's totals and nothing else (the owner's decision of 2026-12-31). No account, no chat, no time of
-- day and no word: a row is "on this day, on a PC, this model answered 14 times", and one person's replies can't be told from another's.
-- Run it before the server that writes here is deployed; without it that server drops the counts.
create table if not exists public.incognito_days (
  day       date   not null default current_date,
  place     text   not null check (place in ('pc', 'web')),
  model     text   not null check (length(model) <= 100),   -- 'local' for one on the person's own PC, 'other' for an address of their own
  status    text   not null check (status in ('completed', 'failed', 'cancelled')),
  chats     bigint not null default 0,                      -- how many of these were the first reply of a chat
  replies   bigint not null default 0,
  first_ms  bigint not null default 0,                      -- added up, and of how many
  first_n   bigint not null default 0,
  total_ms  bigint not null default 0,
  primary key (day, place, model, status)
);

-- The server's own: nobody reads or writes it with the public key.
alter table public.incognito_days enable row level security;
revoke all on public.incognito_days from anon, authenticated;
