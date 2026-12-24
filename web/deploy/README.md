# Deploying

| File | What it is for |
|---|---|
| `r2.md` | Moving attachments from Supabase Storage to Cloudflare R2, step by step |
| `ping.yml` | A GitHub Actions workflow that asks the server's `/health` every ten minutes, so that a free Render instance doesn't fall asleep. Copy it to `.github/workflows/` and set the repository variable `RENDER_HEALTH_URL` |

How the server and the app are set up is in [`../README.md`](../README.md).
