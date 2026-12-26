# Deploying

| File | What it is for |
|---|---|
| `r2.md` | Moving attachments from Supabase Storage to Cloudflare R2, step by step |
| `backup.md` | A sealed copy of the database every night, switching it on, and putting one back. `backup.sh` and `restore.sh` do it; `backup.test.sh` is the round trip |
| `ping.yml` | A GitHub Actions workflow that asks the server's `/health` every ten minutes, so that a free Render instance doesn't fall asleep. Copy it to `.github/workflows/` and set the repository variable `RENDER_HEALTH_URL` |

How the server and the app are set up is in [`../README.md`](../README.md).
