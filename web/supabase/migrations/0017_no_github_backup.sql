-- The copy the server could keep in somebody's own GitHub is gone (the owner's decision of 2026-12-30: everything is kept
-- on Primnox's own server). Nobody ever had one: both tables were empty that day. Run this after the server that no longer
-- knows them is deployed. It stops, and changes nothing, if there is a row after all: its owner has to be told first.
do $$
declare n bigint;
begin
  if to_regclass('public.github_connection') is not null then
    execute 'select count(*) from public.github_connection' into n;
    if n > 0 then raise exception 'github_connection has % row(s): tell those people that their copy is no longer updated, then delete the rows', n; end if;
  end if;
end $$;

drop table if exists public.github_connection;
drop table if exists public.sync_state;
