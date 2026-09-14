-- BETA ONLY. Plaintext passphrase escrow so the operator can recover a
-- locked-out beta tester's vault. This deliberately breaks the zero-knowledge
-- guarantee for the accounts that opt in.
--
-- REMOVE BEFORE GENERAL AVAILABILITY:
--   1. unset BETA_ESCROW on Render and VITE_BETA_ESCROW on Pages
--   2. DROP TABLE beta_passphrase_escrow;
--
-- The server only writes here when BETA_ESCROW=1. Rows are addressed by the
-- Supabase auth uid. RLS lets a user read/delete their own row; the operator
-- reads the table directly in the Supabase dashboard.

CREATE TABLE IF NOT EXISTS beta_passphrase_escrow (
  user_id     TEXT PRIMARY KEY,
  passphrase  TEXT NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ
);

ALTER TABLE beta_passphrase_escrow ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS beta_passphrase_escrow_owner ON beta_passphrase_escrow;
CREATE POLICY beta_passphrase_escrow_owner ON beta_passphrase_escrow
  USING (user_id = auth.uid()::text)
  WITH CHECK (user_id = auth.uid()::text);
