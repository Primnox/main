-- A limit on what a signed-in person can store without going through the server.
--
-- The server gives each account 50 MB of chats (web/server/src/room.ts). Three
-- things are written straight to Supabase with the person's own sign-in, so
-- that limit never sees them: attachments (storage.objects), devices (the
-- desktop's check-in) and beta_key_escrow. Row-level security said whose rows
-- they were and nothing about how many or how big. Anybody can sign up, and a
-- full database is read-only for everybody.
--
-- beta_passphrase_escrow is written by the server alone (POST
-- /beta/passphrase), and 0011, which made such tables read-own, missed it:
-- its policy was written without "for", which means "for all".

-- Not in `public`, where PostgREST would offer these functions as calls.
create schema if not exists private;
revoke all on schema private from public;
grant usage on schema private to authenticated;

-- ── attachments ──────────────────────────────────────────────────────────────
-- 200 MB and 5,000 files each; the free plan has 1 GB for everyone. Judged
-- before the new file is counted, so a person can end one file over.
-- Security definer, because a policy on storage.objects can't read
-- storage.objects under its own rules without going round in a circle.
create or replace function private.room_for_files() returns boolean
  language sql stable security definer set search_path = '' as $$
  select count(*) < 5000 and coalesce(sum((metadata->>'size')::bigint), 0) < 200 * 1024 * 1024
    from storage.objects
   where bucket_id = 'attachments' and name like (select auth.uid())::text || '/%'
$$;
revoke all on function private.room_for_files() from public;
grant execute on function private.room_for_files() to authenticated;

drop policy if exists "attachments: add own" on storage.objects;
create policy "attachments: add own" on storage.objects
  for insert to authenticated
  with check (
    bucket_id = 'attachments'
    and (storage.foldername(name))[1] = (select auth.uid())::text
    and (select private.room_for_files())
  );

-- Replacing counts too: 5,000 tiny files, each then replaced by a big one, is
-- 125 GB. The app never replaces a file (every version is a new one).
drop policy if exists "attachments: replace own" on storage.objects;
create policy "attachments: replace own" on storage.objects
  for update to authenticated
  using (bucket_id = 'attachments' and (storage.foldername(name))[1] = (select auth.uid())::text)
  with check (
    bucket_id = 'attachments'
    and (storage.foldername(name))[1] = (select auth.uid())::text
    and (select private.room_for_files())
  );

-- ── devices, beta_key_escrow ─────────────────────────────────────────────────
-- "not valid": holds every new row, and doesn't fail on an old one.
alter table devices add constraint devices_small
  check (length(label) <= 200) not valid;
alter table beta_key_escrow add constraint beta_key_escrow_small
  check (length(kind) <= 64 and length(secret) <= 20000 and length(label) <= 200) not valid;

-- 100 rows a person in each. Rows other than this one are counted, so a
-- computer already listed can always check in again (an upsert runs this too).
create or replace function private.few_devices() returns trigger
  language plpgsql security definer set search_path = '' as $$
begin
  if (select count(*) from public.devices d where d.user_id = new.user_id and d.id <> new.id) >= 100 then
    raise exception 'This account already has 100 computers. Remove one you no longer use.' using errcode = 'check_violation';
  end if;
  return new;
end $$;

create or replace function private.few_escrow_rows() returns trigger
  language plpgsql security definer set search_path = '' as $$
begin
  if (select count(*) from public.beta_key_escrow e
       where e.user_id = new.user_id and (e.kind, e.device_id) is distinct from (new.kind, new.device_id)) >= 100 then
    raise exception 'This account already has 100 saved keys. Remove one you no longer use.' using errcode = 'check_violation';
  end if;
  return new;
end $$;

drop trigger if exists few_devices on devices;
create trigger few_devices before insert on devices
  for each row execute function private.few_devices();
drop trigger if exists few_escrow_rows on beta_key_escrow;
create trigger few_escrow_rows before insert on beta_key_escrow
  for each row execute function private.few_escrow_rows();

-- ── beta_passphrase_escrow ───────────────────────────────────────────────────
drop policy if exists beta_passphrase_escrow_owner on beta_passphrase_escrow;
create policy beta_passphrase_escrow_read_own on beta_passphrase_escrow
  for select using (user_id = auth.uid()::text);
