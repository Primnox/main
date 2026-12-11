# Spec: Web sandbox — run model-written code, return files

**Created**: 2026-12-10
**Status**: draft
**Author**: team
**Epic**: none

## Problem
Primnox web can only stream text. Claude-style work — "make me a deck", "chart this CSV", "turn this into a Word doc" — needs code to run and files to come back. The web app runs no code, and the server must never see plaintext or keep user files.

## Goal
A reply that needs a file makes it: the model writes Python, a sandbox on AWS Lambda runs it, and the files appear under the reply with a preview beside the chat. Primnox stores no file anywhere on its servers.

## User stories
- As a tester, I ask for a PowerPoint about my product and get a `.pptx` I can preview and download.
- As a tester, I upload a CSV and get a chart and an Excel summary back.
- As a tester, when the code fails, I click **Fix it** and the model tries again with the error.

## Requirements
Must have:
- Two Lambdas. **gate** (Node, public Function URL): CORS, Supabase JWT check, size limits, invokes runner. **runner** (Python container, VPC with no NAT, no IAM permissions, no secrets): runs the code in a fresh `/tmp` job folder in its own process group, then kills the group and deletes the folder.
- Inputs `inputs/`, outputs `outputs/`. Libraries: python-pptx, python-docx, openpyxl, matplotlib, reportlab, pandas, numpy, pillow.
- Office outputs (pptx/docx/xlsx) also get a PDF preview made with LibreOffice.
- Limits: code ≤ 100 KB, ≤ 5 input files and ≤ 3 MB of them, run ≤ 60 s, outputs + previews ≤ 4 MB (the 6 MB Lambda response cap after base64), stdout/stderr ≤ 20 KB each.
- No content in logs: only status, duration and byte counts.
- Client: the model writes a ```` ```run-python ```` block. When the turn completes the browser runs it, shows file cards (Open, Download), a side-panel preview, and "Primnox doesn't keep your files."
- Results cached in the browser (IndexedDB), sealed with the vault key. Another device shows **Make again**.
- Off unless `VITE_SANDBOX_URL` is set.

Nice to have: per-user rate limit at the gate; streaming progress.

Out of scope: internet access from code, packages installed at run time, files over 4 MB, other languages.

## Data model
None on the server. Browser IndexedDB store `sandbox_results`: key `turnId:blockIndex`, value sealed JSON of the run result.

## API
`POST {gate}/run` with `Authorization: Bearer <supabase jwt>`:
```json
{ "code": "…python…", "files": [{ "name": "data.csv", "b64": "…" }] }
```
200:
```json
{ "ok": true, "exit_code": 0, "timed_out": false, "stdout": "", "stderr": "",
  "files": [{ "name": "deck.pptx", "mime": "…", "bytes": 41233, "b64": "…",
              "preview": { "mime": "application/pdf", "b64": "…" } }] }
```
401 bad token, 400 over limits, 413 output too large, 502 runner failed.

## Frontend changes
- `web/client/src/config.ts`: `sandboxUrl` from `VITE_SANDBOX_URL`.
- `web/client/src/sandbox/`: block extraction, the gate client, the sealed result cache.
- `web/client/src/ui/RunResults.tsx`: status, file cards, error with **Fix it**, small print. `FilePanel.tsx`: side preview (PDF/image/CSV table/text/HTML in a sandboxed frame).
- `Chat.tsx`: renders RunResults under each turn and the panel beside the chat.
- `client.ts`: adds sandbox instructions to the system prompt when configured.

## Edge cases
- Code loops forever → killed at 60 s, `timed_out: true`.
- Code spawns a background process → the process group is killed after the run.
- Code writes 1 GB → file-size limit stops it; outputs over 4 MB → 413 with a plain message.
- Code tries the internet → fails (no route); the error is shown.
- Expired session → 401 → "Sign in again".
- Same block on a second device → no cached result → **Make again**.

## Testing criteria
- Runner: makes a pptx/docx/xlsx/png; timeout; leftover process killed; job folder deleted; output cap; inputs readable.
- Gate: rejects missing/invalid token, oversize code and files; CORS per origin; passes runner result through.
- Client: block extraction, cache seal/unseal round trip, card rendering, Fix it message.

## Dependencies
AWS account (Lambda, ECR, VPC without NAT), Supabase JWKS, a Lambda-only IAM user for deploying.
