-- Primnox Web engine v2: one sealed row per thing, not per event.
--
-- v1 stored a chat as an event log: every streamed token batch was a row,
-- kept forever (~12 KB per exchange), and every event from every user took the
-- same lock (event_seq id=1). v2 keeps the latest state of each chat, turn and
-- settings blob as one sealed row, replaced in place:
--
--   records      one row per chat ('conv'), turn ('turn') or settings ('set').
--                body is the client's sealed JSON ("1.<iv>.<ct>", base64);
--                the server never sees plaintext. A deleted chat leaves a
--                bodyless tombstone so other devices learn of it.
--   record_heads each person's own change counter. A write takes only that
--                person's row lock, so people never wait on each other.
--
-- Sync is "give me what changed after seq N": seq is per person, strictly
-- increasing, and assigned under that lock, so a reader can't skip a row that
-- commits late. Live streaming to other devices doesn't touch the database at
-- all (Supabase Realtime broadcast, sealed).

create table record_heads (
  user_id uuid primary key,
  head    bigint not null default 0
);

create table records (
  user_id         uuid   not null,
  id              text   not null,           -- conv_… / turn_… / set_…
  kind            text   not null check (kind in ('conv', 'turn', 'set')),
  conversation_id text,                      -- plaintext, as in v1: groups a chat's turns
  seq             bigint not null,           -- this person's change counter at the last write
  ts              bigint not null,           -- epoch ms, set by the client
  deleted         boolean not null default false,
  body            text,                      -- sealed; null once deleted
  primary key (user_id, id)
);

-- "What changed since N" for one person, in order.
create index idx_records_user_seq on records (user_id, seq);
-- Deleting a chat drops its turns.
create index idx_records_user_conv on records (user_id, conversation_id) where kind = 'turn';

-- Only the Render server (service role, which bypasses RLS) reads or writes
-- these. With RLS on and no policies, the anon and authenticated roles get
-- nothing, even with a valid sign-in.
alter table record_heads enable row level security;
alter table records enable row level security;
