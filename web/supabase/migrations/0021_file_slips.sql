-- Files that web chats had made on AWS Lambda (web/server/src/machine.ts, the owner's wish of 2027-01-01): who and when, for the most in a day.
-- Nothing of what was made, and a row goes after two days.
create table if not exists public.file_slips (
  id      bigint generated always as identity primary key,
  user_id uuid not null,
  at      timestamptz not null default now()
);
create index if not exists idx_file_slips_user on public.file_slips (user_id, at desc);
create index if not exists idx_file_slips_at on public.file_slips (at);

-- The server's own: nobody reads or writes it with the public key.
alter table public.file_slips enable row level security;
revoke all on public.file_slips from anon, authenticated;
