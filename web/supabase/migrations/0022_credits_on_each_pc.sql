-- AI credits on several PCs of one account (web/server/src/tester-keys.ts).
--
-- Run this BEFORE the server that needs it goes out: it writes tester_model_keys.device with every new key. The server
-- that is running goes on with it as before.
--
-- A person had one key for the desktop, so setting their credits up on a second PC switched the first one off. Now each PC
-- has a key of its own, a few at most (TESTER_MAX_PCS, 3). `device` says which: made from the PC's own random number and
-- the account (backend/primnox2/account/checkin.py row_id), never its name. It is empty for the web, whose one key is in the
-- person's vault, and for desktop apps older than this. What all of them spend counts against the same person's limits
-- (tester-limits-db.ts), as the web's and the PC's did.

alter table tester_model_keys
  add column if not exists device text not null default '' check (length(device) <= 64);

create unique index if not exists idx_tester_model_keys_active_device on tester_model_keys (user_id, place, device) where disabled_at is null;
drop index if exists idx_tester_model_keys_active_place;
