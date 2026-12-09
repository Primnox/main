# Runbook: building the cloud test

Work through the phases in order. Each phase ends with a check that must pass
before the next one starts. Steps marked **YOU** need Aniketh in a browser
(accounts, payments, DNS); Claude Code should stop there and say exactly what
to click and which value to bring back.

House rules still apply: spec before code (`/spartan:spec`, `/spartan:plan`),
tests first, all timestamps UTC, nothing that touches money or secrets
without asking.

---

## Phase 0: accounts and settings (YOU, about 1 hour)

| # | Step | Bring back |
|---|---|---|
| 0.1 | **YOU** Supabase: create a project (Free). Enable Auth with email and GitHub | Project URL, anon key, JWKS URL, `DATABASE_URL` |
| 0.2 | **YOU** Render: create a web service from `web/server` (Free to start) | Service URL |
| 0.3 | **YOU** OpenRouter: create an account and an API key with a **credit limit**. In Privacy settings: Zero Data Retention **on** (exclude Safety Retention), training **opt-out**, input/output logging **off** | Key (goes straight into Render secrets, never into chat or git) |
| 0.4 | **YOU** AWS (decision D1): create an account on the **free plan** ($200 credit). Region **Mumbai (`ap-south-1`)**. Turn on MFA for the root user, then never use root again. In Billing → Budgets, add alerts at $5, $20 and $50. In EC2 settings, turn on **EBS encryption by default**. Turn on CloudTrail | Account ID |
| 0.4b | **YOU** AWS IAM: create a user `primnox-orchestrator` with only the policy from Phase 3 step 1, and one access key for it | Access key ID + secret (Render secrets, never chat or git) |
| 0.5 | **YOU** Anthropic Console: accept the Commercial Terms (needed to host Claude Code, CODING_CLIS.md §4). Read Google's and OpenAI's terms for hosted Antigravity and Codex | Done / not done |
| 0.6 | **YOU** Registrar: confirm you can edit DNS for the domain | Registrar name |

Check: every secret is in Render's environment settings, none in the repo
(`git grep` for each key prefix returns nothing).

## Phase 1: Primnox API + Jev on Render

Code lives in `web/server` (TypeScript, already deployed shape).

1. Migration `web/supabase/migrations/0002_cloud.sql`: `plan_limits`,
   `user_plans`, `usage_events` (USAGE_LIMITS.md), plus `workspaces`
   (`id`, `user_id`, `provider`, `provider_ref` (the EC2 instance id),
   `volume_id`, `agent_public_key`, `wrapped_db_key` (ciphertext,
   MEMORY_ON_CLOUD_PC.md §1), `status`, `last_started_at`, `created_at`,
   `updated_at`, `revoked_at`, `deleted_at`), plus `compute_usage`
   (`workspace_id`, `started_at`, `stopped_at`) for the monthly hour cap.
   Apply it to the Supabase project.
2. Config: add to `server/src/config.ts` and `.env.example` (names only, no values):
   `OPENROUTER_API_KEY`, `WORKSPACE_TOKEN_PRIVATE_KEY`, `WORKSPACE_TOKEN_PUBLIC_KEY`,
   `AWS_REGION` (`ap-south-1`), `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`,
   `EC2_LAUNCH_TEMPLATE_ID`, `EC2_SUBNET_ID`, `EC2_SECURITY_GROUP_ID`,
   `JEV_MAX_OUTPUT_TOKENS`, `JEV_MODELS` (alias → model id → prices).
3. Routes:
   - `POST /v1/workspaces` (user JWT) create or wake the user's cloud computer
   - `POST /v1/workspaces/token` (workspace token) refresh, 15-minute expiry
   - `POST /v1/jev/chat` (workspace token) limits → forward → settle
   - `GET /v1/usage` (user JWT) the user's own 5-hour and weekly totals
4. Tests first for: token issue/verify/expiry/revoke, limit check incl. the
   20-parallel-request race, reservation cleanup, error mapping that never
   leaks upstream text, and "no prompt text in logs".

Check: deployed on Render; `curl` with a test workspace token gets a streamed
reply from a cheap model; the usage row appears with cost; a second request
over the budget gets `429 LIMIT_5H`.

## Phase 2: link the domain

1. **YOU** Render → service → Settings → Custom Domains → add `api.<domain>`.
   Render shows the DNS record to create.
2. **YOU** At the registrar, create that record (normally a CNAME from `api`
   to the Render hostname). Wait for Render to show the certificate as issued.
3. Update `CLIENT_ORIGIN` / CORS to the web app's origin. When the web app
   moves to `app.<domain>`, repeat steps 1–2 for it on its host.
4. Update the pinger's `RENDER_HEALTH_URL` to `https://api.<domain>/health`.

Check: `https://api.<domain>/health` answers over HTTPS with a valid certificate.

## Phase 3: the cloud computer on EC2

1. **IAM policy** for `primnox-orchestrator` (least privilege): `ec2:RunInstances`
   only from `EC2_LAUNCH_TEMPLATE_ID`; `StartInstances`, `StopInstances`,
   `TerminateInstances`, `CreateTags`, `DescribeInstances`, `DescribeVolumes`,
   `DescribeSnapshots`, `CreateSnapshot`, `DeleteSnapshot`, `CreateVolume`,
   `AttachVolume`, `DetachVolume`, `DeleteVolume` only on resources tagged
   `primnox:managed=true`. **No**
   `iam:PassRole` (instances get no instance profile), no VPC or IAM write
   rights. Write it as JSON in `web/deploy/aws/orchestrator-policy.json`.
2. **Network** (**YOU** click, Claude Code writes the exact steps):
   - Use the default VPC's public subnet in `ap-south-1a`. Do **not** use the
     "VPC and more" wizard, and never create a NAT Gateway (COSTS.md §1).
   - Security group `primnox-workspace`: **no inbound rules at all**; outbound
     443 and 80 only (the CLIs, package registries and `api.<domain>`).
   - Instances get an auto-assigned public IPv4 (released on stop, so it costs
     nothing while stopped).
3. **Image (AMI)**: build with Packer from the recipe in CODING_CLIS.md §6 for
   `arm64` (`t4g.medium`). First confirm that `agy`, `claude`, `codex` and
   `sqlcipher3` all run on Linux ARM; if one doesn't, build for `x86_64` and
   use `t3.medium` instead. The image includes the MEMORY_ON_CLOUD_PC.md §3
   hardening (no swap, ptrace scope 2, core dumps off, separate agent user),
   no SSM agent and no operator SSH keys. No secrets in the build context;
   CI runs a secret scanner on it.
4. **Launch template**: the AMI, `t4g.medium`, 10 GB gp3 root volume
   (encrypted, `DeleteOnTermination=false`), the security group, **no** IAM
   instance profile, **no** key pair, metadata options
   `HttpTokens=required` and `HttpPutResponseHopLimit=1`, tags
   `primnox:managed=true`, `primnox:user=<id>`, `primnox:workspace=<id>`.
   Credit specification: `standard` for the test (caps CPU, no surprise credit
   charges); try `unlimited` only if builds are too slow.
5. **`primnox-agent`**: started by systemd as Unix user `primnox-agent`.
   - Reads a **single-use** bootstrap token from instance user-data, redeems it
     at once for a workspace token, then blocks the metadata address for every
     user except root (`iptables -m owner`), so nothing can read user-data later.
   - Refreshes the workspace token, runs sessions under `~primnox/sessions/<id>`,
     reports session status to the API, and is the only process that ever holds
     the workspace token.
   - **Dials out** to the relay (`relay.<domain>` on Render) over a WebSocket,
     because the security group has no inbound ports. The web app's terminal
     and chat reach the sessions through this relay, end-to-end encrypted.
   - Holds the SQLCipher memory database and its key, and serves the MCP
     context server (MEMORY_ON_CLOUD_PC.md).
6. **Orchestrator** in `web/server` (AWS SDK v3, `@aws-sdk/client-ec2`):
   - Create: `RunInstances` from the launch template, store instance and
     volume ids in `workspaces`.
   - Start / stop: `StartInstances` / `StopInstances`. Show "starting…" in the
     UI: an EC2 boot takes around 30 seconds.
   - Auto-stop: the agent reports activity; the orchestrator stops instances
     idle for 15 minutes. A scheduled job also stops anything running past the
     user's monthly hour cap (PAID_PLAN.md §3).
   - Idle disks: after 14 days without a start, `CreateSnapshot`, wait for it,
     then detach and delete the root volume (the instance stays, stopped); on
     the next start, create a volume from the snapshot, attach it as the root
     device and start. Tell the user the first start after a break is slower.
   - Delete: `TerminateInstances` + delete volume and snapshots, then set
     `deleted_at`.
   - Never more than one instance per user (unique check before `RunInstances`).
7. **Memory on the cloud computer**: build MEMORY_ON_CLOUD_PC.md §2–§5
   (unlock over the E2E link, lock, MCP server, sync).

Check: SECURITY.md §6, CODING_CLIS.md §7 and MEMORY_ON_CLOUD_PC.md §9 tests all
pass, including a real sign-in to each CLI from a phone. The VPC console shows
**zero NAT Gateways**, and AWS Cost Explorer shows only EC2, EBS and public IPv4
charges after one test day.

## Phase 4: web app on cloud sessions

1. Sign in → "Open my cloud computer" → list of sessions → open one.
2. Several sessions running at once; closing the tab leaves them running.
3. Usage meter (from `GET /v1/usage`) with the reset time shown in local time.
4. Plain disclosure on first use: "Prompts to Primnox models pass through our
   servers to the model provider. We don't store them. Coding CLIs use your own
   accounts. Your memory on the cloud computer is encrypted at rest and unlocked
   only while you're using it."
5. Unlock screen: the passphrase is typed in the web app, never in the cloud
   computer; first connection shows the agent's 6-word fingerprint
   (MEMORY_ON_CLOUD_PC.md §2).

Check: two testers, three parallel sessions each, one day of real use, limits
behave, nobody can see anyone else's sessions.

## Phase 5: desktop ↔ cloud link (behind a flag, after the test is stable)

Build SECURITY.md §5 exactly: outbound-only relay, pairing code, X25519 +
AES-256-GCM end to end, approval per session, capability list off by default,
kill switch, audit log. Red-team it before any tester enables the flag.

## Phase 6: closed test

1. Invite up to 10 testers. Set `plan_limits` for `tester`. Before any
   paid plan: remove the beta key escrow (MEMORY_ON_CLOUD_PC.md §7).
2. Watch the admin view daily; adjust limits from real data.
3. After one week: write `docs/cloud/TEST_REPORT.md` with spend (from AWS
   Cost Explorer and OpenRouter), hours and disk per user, the SQLCipher
   benchmark on `t4g.medium`, failures, and what to change before launch.
