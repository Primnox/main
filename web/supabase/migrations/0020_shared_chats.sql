-- Sharing a chat by a link (web/server/src/shares.ts, the owner's wish of 2026-12-31).
--
-- `body` is a copy of the chat, sealed in the app with a key of its own that is only in the link, after the "#", which a browser never
-- sends. So nobody can read it from here, Primnox included, until somebody who has the link reports it: that hands over `report_key`.
create table if not exists public.chat_shares (
  id              text primary key check (id ~ '^[A-Za-z0-9_-]{22}$'),
  user_id         uuid not null,
  conversation_id text not null check (length(conversation_id) <= 80),
  body            text not null check (length(body) <= 3000000),
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(), -- when what is in it was last changed
  expires_at      timestamptz,                       -- null: until it is stopped
  reports         integer not null default 0,
  reported_at     timestamptz,
  report_key      text check (report_key ~ '^[A-Za-z0-9_-]{43}$')
);
create index if not exists idx_chat_shares_user on public.chat_shares (user_id, created_at desc);
create index if not exists idx_chat_shares_reported on public.chat_shares (reported_at desc) where reports > 0;
create index if not exists idx_chat_shares_expires on public.chat_shares (expires_at) where expires_at is not null;

-- The server's own: nobody reads or writes it with the public key.
alter table public.chat_shares enable row level security;
revoke all on public.chat_shares from anon, authenticated;
