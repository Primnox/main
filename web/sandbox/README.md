# Primnox web sandbox

Runs the Python a reply writes and hands the files back to the browser.
Spec: `.planning/specs/web-sandbox.md`.

```
browser ──POST /run (Supabase JWT)──▶ gate (Lambda, Node, public URL)
                                          │ lambda:InvokeFunction
                                          ▼
                                       runner (Lambda, Python container,
                                               VPC with no internet, no IAM rights)
```

- **gate** checks the session token, refuses oversize jobs, and invokes the runner. It has internet only to fetch Supabase's public signing keys.
- **runner** runs each job in a fresh `/tmp` folder and process group, kills both afterwards, and makes PDF previews of Office files with LibreOffice. It has no secrets, no AWS permissions and no network route out.
- Neither logs code, output or files. Nothing is stored: results go straight back to the browser, which keeps them sealed with the user's key.

## Local checks

```powershell
# runner (needs Python 3.11+)
python -m venv .venv; .venv\Scripts\pip install -r runner\requirements.txt pytest
.venv\Scripts\python -m pytest runner

# gate, plus gate + real runner end to end
cd gate; npm install
$env:RUNNER_PYTHON = (Resolve-Path ..\.venv\Scripts\python.exe); npx vitest run
```

## Deploy to AWS (one-time)

Region: `ap-southeast-1` (Singapore, next to the server and database). Use an IAM user that can only manage Lambda, ECR, IAM roles for Lambda and the VPC pieces below — not the root account. **Do not create a NAT Gateway**: the runner must have no way out.

1. **Network with no exit.** Create a VPC (`10.20.0.0/16`) with two private subnets and **no** internet gateway or NAT. Create a security group with **no outbound rules**.
2. **Runner image.** Create an ECR repository `primnox-sandbox-runner`, then from `runner/`:
   ```powershell
   docker build --platform linux/amd64 -t primnox-sandbox-runner .
   # tag and push to the ECR repository (the console shows the exact commands)
   ```
3. **Runner role.** IAM role `primnox-sandbox-runner` for Lambda with only `AWSLambdaVPCAccessExecutionRole` (needed to attach to the VPC; it includes writing logs).
4. **Runner function.** Lambda `primnox-sandbox-runner` from the image: 2048 MB memory, 2048 MB ephemeral storage, timeout 300 s (60 s run + up to 3 previews), the VPC/subnets/security group above, **reserved concurrency 5** (caps cost and abuse). No environment variables. No function URL.
5. **Gate role.** IAM role `primnox-sandbox-gate` for Lambda with `AWSLambdaBasicExecutionRole` plus one inline permission: `lambda:InvokeFunction` on the runner's ARN only.
6. **Gate function.** `cd gate; npm install; npm run package` makes `dist/gate.zip`. Create Lambda `primnox-sandbox-gate` (Node.js 20, handler `index.handler`, 256 MB, timeout 310 s, **not** in the VPC) and upload the zip. Environment:
   | Key | Value |
   |---|---|
   | `ALLOWED_ORIGINS` | `https://primnox-tester.onrender.com` (comma-separate more sites) |
   | `SUPABASE_JWKS_URL` | `https://<ref>.supabase.co/auth/v1/.well-known/jwks.json` |
   | `SUPABASE_JWT_ISS` | `https://<ref>.supabase.co/auth/v1` |
   | `RUNNER_FUNCTION` | `primnox-sandbox-runner` |

   Reserved concurrency 10.
7. **Gate URL.** Add a Function URL to the gate with auth type `NONE` (the gate checks the Supabase token itself) and **no** CORS settings in AWS (the gate sends its own).
8. **Website.** On the Render static site set `VITE_SANDBOX_URL` to the gate's Function URL and redeploy.

## Cost

Per run: ~2 GB × a few seconds on the runner. AWS bills about $0.0000167 per GB-second, so 1,000 five-second runs ≈ 10,000 GB-s ≈ **$0.17**, inside the free tier of 400,000 GB-s a month. The VPC with no NAT costs nothing. ECR storage for the ~1 GB image is about $0.10 a month.

## Limits

Code ≤ 100 KB · up to 5 input files, ≤ 3 MB · 60 s per run · files out ≤ 4 MB (Lambda's 6 MB response cap after base64) · no internet · no installing packages.
