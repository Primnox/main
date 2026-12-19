-- Owners read their rows; only the server writes them.
--
-- 0001 gave every user-keyed table one policy, "for all": a signed-in person
-- could insert and update their own rows straight through Supabase's REST API
-- with the public anon key, not only through the Render server. Most of that
-- was harmless (a row of your own), but not github_connection: its
-- installation_id names the GitHub App installation the sync job writes to,
-- and installation ids are small sequential numbers. Pointing your row at
-- someone else's installation made the server (which holds the App key)
-- commit your events and vault/ files into their primnox-data repository,
-- over their backup's key wraps.
--
-- Nothing in the browser writes these tables (it goes through the server,
-- which connects as the database owner and so isn't held by RLS), so each
-- becomes read-own. Two stay writable because the desktop app writes them as
-- the signed-in person: devices (the beta check-in, account/checkin.py) and
-- beta_key_escrow (account/escrow.py, its own policy in 0003).

do $$
declare t text;
begin
  foreach t in array array[
    'profiles','sessions','vault','folders','conversations','turns',
    'messages','jobs','events','assets','workspaces','canvas_updates',
    'memories','usage','github_connection','sync_state'
  ]
  loop
    execute format('drop policy if exists %I on %I', t || '_owner', t);
    execute format(
      'create policy %I on %I for select using (user_id = auth.uid())',
      t || '_read_own', t
    );
  end loop;
end $$;

drop policy if exists turn_assets_owner on turn_assets;
create policy turn_assets_read_own on turn_assets for select
  using (exists (select 1 from turns where turns.id = turn_assets.turn_id and turns.user_id = auth.uid()));

drop policy if exists workspace_versions_owner on workspace_versions;
create policy workspace_versions_read_own on workspace_versions for select
  using (exists (select 1 from workspaces w where w.id = workspace_versions.workspace_id and w.user_id = auth.uid()));
