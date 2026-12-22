-- The bookkeeping tables are the server's alone.
--
-- 0001 turned row-level security on for every table with a user_id, which
-- missed the three without one: event_seq (the one global event counter),
-- min_retained_seq and schema_migrations. Supabase grants its anon and
-- authenticated roles everything on new tables in public and leaves the
-- keeping-out to RLS, so with the public anon key anybody could write them.
-- Setting event_seq to the largest bigint made the server's next
-- "value + 1" fail with "bigint out of range": no event saved, for anyone.
--
-- Nothing but the server reads or writes them. It connects as the database's
-- owner, which RLS doesn't hold, so there is no policy to add; the grants go
-- too, so a policy added by mistake later opens nothing.

alter table event_seq         enable row level security;
alter table min_retained_seq  enable row level security;
alter table schema_migrations enable row level security;

revoke all on event_seq, min_retained_seq, schema_migrations from anon, authenticated;
