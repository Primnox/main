# Usage limits: 5-hour window and weekly cap

Every Jev request is checked against two rolling budgets per user, measured in
**US dollars of model cost**, not message count, so a long request counts more
than a short one.

| Budget | Window | Purpose |
|---|---|---|
| Session budget | Rolling 5 hours | Smooths heavy bursts; resets a few hours after use |
| Weekly budget | Rolling 7 days | Protects the bill. This is the real cap |

Defaults for the closed test (decision D2): **$0.25 per 5 hours, $1.00 per week**
per tester. Change them in the `plan_limits` table, no deploy needed.

## Table design

House rules apply (`.claude/rules/database`): no foreign keys, TEXT not
VARCHAR, soft delete, `uuid_generate_v4()`, TIMESTAMPTZ in UTC.

```sql
-- web/supabase/migrations/0002_usage_limits.sql (sketch; the spec phase finalises it)

create table plan_limits (
  id           uuid primary key default uuid_generate_v4(),
  plan         text not null,                 -- 'tester', later 'free', 'pro'
  window_5h_usd numeric(10,4) not null,
  weekly_usd    numeric(10,4) not null,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz,
  deleted_at   timestamptz
);
create unique index idx_plan_limits_plan_unique on plan_limits (plan) where deleted_at is null;
insert into plan_limits (plan, window_5h_usd, weekly_usd) values ('tester', 0.25, 1.00);

create table user_plans (
  id         uuid primary key default uuid_generate_v4(),
  user_id    uuid not null,                   -- = auth.uid(); no FK by house rule
  plan       text not null default 'tester',
  created_at timestamptz not null default now(),
  updated_at timestamptz,
  deleted_at timestamptz
);
create unique index idx_user_plans_user_unique on user_plans (user_id) where deleted_at is null;

-- One row per Jev request. Numbers only: never prompt or reply text.
create table usage_events (
  id                uuid primary key default uuid_generate_v4(),
  user_id           uuid not null,
  workspace_id      text,
  model_alias       text not null,
  status            text not null,          -- 'reserved' | 'settled' | 'released'
  reserved_usd      numeric(12,6) not null, -- estimate held while the request runs
  cost_usd          numeric(12,6),          -- actual, set on settle
  prompt_tokens     integer,
  completion_tokens integer,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz,
  deleted_at        timestamptz
);
create index idx_usage_events_user_time on usage_events (user_id, created_at) where deleted_at is null;
-- RLS: users may read their own rows (for a "usage" screen); only the server writes.
```

## Algorithm

For each `POST /v1/jev/chat`, in **one transaction** on `db.primary`:

1. Lock the user's row in `user_plans` (`select … for update`) so two parallel
   sessions cannot both pass the check with the same remaining budget.
2. `spent_5h` = sum over the last 5 hours of
   `coalesce(cost_usd, reserved_usd)` for rows with status `reserved` or `settled`.
   `spent_week` = the same over the last 7 days.
3. `estimate` = worst-case cost of this request: prompt tokens (counted on
   the server) × input price + `max_tokens` × output price, from the server's
   model price table.
4. If `spent_5h + estimate > window_5h_usd` → `429 LIMIT_5H`.
   If `spent_week + estimate > weekly_usd` → `429 LIMIT_WEEK`.
5. Otherwise insert a `reserved` row with `reserved_usd = estimate`. Commit.

When the stream ends:

6. Read the actual token counts and cost from OpenRouter's usage data on the
   response (check the current field names in OpenRouter's docs during the
   spec phase). Update the row: `status = 'settled'`, `cost_usd`, token counts.
7. If the request failed before any output: `status = 'released'`, cost 0.
8. A cleanup job releases `reserved` rows older than 10 minutes (crashed
   streams), so a crash never locks a user out.

## Reset time in the error

`resets_at` = the time the window frees enough budget for a minimal request:
walk the window's rows oldest first, subtracting each row's cost from the
spent total, until the remainder plus a small request fits; that row's
`created_at` plus the window length is the reset time. Return it in UTC
(ISO 8601 `Z`); the clients show it in local time.

```json
{ "error": { "code": "LIMIT_5H", "message": "Usage limit reached. Resets at 21:42.", "resets_at": "2026-12-09T16:12:00Z" } }
```

## Other limits that sit next to the money budgets

| Limit | Default | Why |
|---|---|---|
| Requests per minute per user | 30 | Stops loops in agents |
| Concurrent streams per user | 4 | Parallel sessions without a stampede |
| `max_tokens` per request | 4,096 | Bounds the reservation |
| Request body size | 256 KB | Bounds prompt cost |
| OpenRouter key credit limit | Total test budget + 20% | Last line of defence if the server's count fails |

## Admin view

One query for the test dashboard (service role only):

```sql
select user_id,
       sum(cost_usd) filter (where created_at > now() - interval '5 hours') as last_5h,
       sum(cost_usd) filter (where created_at > now() - interval '7 days')  as last_7d,
       count(*)      filter (where created_at > now() - interval '7 days')  as requests_7d
from usage_events
where deleted_at is null and status = 'settled'
group by user_id
order by last_7d desc nulls last;
```

## Tests

- Single request over the 5-hour budget → 429 with a correct `resets_at`.
- 20 parallel requests that together exceed the budget → total reserved never
  exceeds the budget by more than one request's estimate.
- Stream crashes mid-way → reservation released by cleanup, user not locked out.
- Weekly cap hit while the 5-hour window still has room → `LIMIT_WEEK`.
- Changing `plan_limits` takes effect on the next request without a deploy.
