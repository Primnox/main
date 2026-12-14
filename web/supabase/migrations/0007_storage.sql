-- File storage for Primnox Web, in Supabase Storage (S3-compatible; can move
-- to Cloudflare R2 later without changing what's stored).
--
-- attachments: private. What people attach to chats, sealed in their browser
-- before upload (frontend/src/web/files.ts), so it holds ciphertext only.
-- Each object lives at <user id>/<file id>; the policies below let a signed-in
-- person read, write and delete inside their own folder and nowhere else.
-- 25 MB per object: the app caps files at 20 MB, plus the seal's overhead.
--
-- public: public. Things meant for anyone with the link (images for the site,
-- downloads). Readable by anyone; no policy lets the site's users write to it,
-- so files go in through the Supabase dashboard or the service role only.

insert into storage.buckets (id, name, public, file_size_limit)
values ('attachments', 'attachments', false, 26214400)
on conflict (id) do update set public = excluded.public, file_size_limit = excluded.file_size_limit;

insert into storage.buckets (id, name, public, file_size_limit)
values ('public', 'public', true, 52428800)
on conflict (id) do update set public = excluded.public, file_size_limit = excluded.file_size_limit;

drop policy if exists "attachments: read own" on storage.objects;
create policy "attachments: read own" on storage.objects
  for select to authenticated
  using (bucket_id = 'attachments' and (storage.foldername(name))[1] = (select auth.uid())::text);

drop policy if exists "attachments: add own" on storage.objects;
create policy "attachments: add own" on storage.objects
  for insert to authenticated
  with check (bucket_id = 'attachments' and (storage.foldername(name))[1] = (select auth.uid())::text);

drop policy if exists "attachments: replace own" on storage.objects;
create policy "attachments: replace own" on storage.objects
  for update to authenticated
  using (bucket_id = 'attachments' and (storage.foldername(name))[1] = (select auth.uid())::text)
  with check (bucket_id = 'attachments' and (storage.foldername(name))[1] = (select auth.uid())::text);

drop policy if exists "attachments: delete own" on storage.objects;
create policy "attachments: delete own" on storage.objects
  for delete to authenticated
  using (bucket_id = 'attachments' and (storage.foldername(name))[1] = (select auth.uid())::text);
