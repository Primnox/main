-- For the people who run Primnox (the owner's wish of 2026-12-31, the day Primnox Web stopped answering and nobody could see why).

-- One row for each time the server started. It is touched every minute, so one that ended by itself, out of memory or crashed, is told
-- from one that was stopped for a deploy: that one says "stopped". Numbers only.
create table if not exists public.server_runs (
  id           bigint generated always as identity primary key,
  started_at   timestamptz not null default now(),
  last_seen_at timestamptz not null default now(),
  ended        text check (ended in ('stopped')),
  version      text,
  peak_mb      integer not null default 0,
  requests     bigint  not null default 0,
  failed       bigint  not null default 0
);

-- What every copy of Primnox asks for: a sentence to show, and which parts rest for now. One row.
create table if not exists public.app_controls (
  only_row   boolean primary key default true check (only_row),
  notice     jsonb,                          -- {"id", "text", "kind": "info" | "warning", "until"}
  off        text[] not null default '{}',   -- of 'sync', 'credits'
  changed_at timestamptz not null default now(),
  changed_by text
);

-- The server's own: nobody reads or writes them with the public key.
alter table public.server_runs enable row level security;
alter table public.app_controls enable row level security;
revoke all on public.server_runs, public.app_controls from anon, authenticated;
