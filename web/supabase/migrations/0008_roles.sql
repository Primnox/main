-- Roles for Primnox Web: admin, manager, beta_tester. One per person, keyed by
-- email (lower case) so a role can be given before the person signs up.
--
--   admin        sees everyone; gives or removes any role
--   manager      sees everyone; gives or removes beta_tester only
--   beta_tester  nothing extra
--
-- Every role gets beta credit (tester-keys.ts asks this table, not
-- beta_testers). The admin dashboard (web/server/src/admin.ts) writes it.
-- No RLS policy: only the server (service role) reads or writes it.

create table if not exists roles (
  email      text primary key check (email = lower(email) and position('@' in email) > 1),
  role       text not null check (role in ('admin', 'manager', 'beta_tester')),
  added_by   text,
  updated_at timestamptz not null default now()
);

alter table roles enable row level security;

-- Everyone already on the tester list keeps their place.
insert into roles (email, role, added_by)
select lower(email), 'beta_tester', 'beta_testers'
  from beta_testers
on conflict (email) do nothing;
