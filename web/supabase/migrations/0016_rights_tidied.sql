-- What Supabase's own check of the database lists (2026-12-29). Nothing open today: both are the usual tidying up.

-- Supabase's helper that switches row-level security on for a new table runs as the database's owner, and the REST API
-- offered it to anybody. It can't do anything there (it only answers to the event trigger), and it needn't be offered.
-- An event trigger doesn't ask who may execute its function, so new tables are still covered.
do $$
begin
  if to_regprocedure('public.rls_auto_enable()') is not null then
    revoke execute on function public.rls_auto_enable() from public, anon, authenticated;
  end if;
end $$;

-- `user_id = auth.uid()` asks who is signed in again for every row; `(select auth.uid())` asks once. The rest of each
-- policy stays as it is written, so the same people see and write the same rows.
do $$
declare
  p record;
begin
  for p in
    select tablename, policyname, qual, with_check from pg_policies
     where schemaname = 'public' and concat(qual, with_check) like '%auth.uid()%' and concat(qual, with_check) not ilike '%select auth.uid()%'
  loop
    execute format('alter policy %I on public.%I', p.policyname, p.tablename)
      || coalesce(' using (' || replace(p.qual, 'auth.uid()', '(select auth.uid())') || ')', '')
      || coalesce(' with check (' || replace(p.with_check, 'auth.uid()', '(select auth.uid())') || ')', '');
  end loop;
end $$;
