# Deploying

| File | What it is for |
|---|---|
| `r2.md` | Moving attachments from Supabase Storage to Cloudflare R2, step by step |
| `ping.yml` | Not needed any more: `.github/workflows/web-is-up.yml` asks every ten minutes, and tells somebody when there is no answer. It was: a workflow that asks the server's `/health` every ten minutes, so that a free Render instance doesn't fall asleep. Copy it to `.github/workflows/` and set the repository variable `RENDER_HEALTH_URL` |

How the server and the app are set up is in [`../README.md`](../README.md).
