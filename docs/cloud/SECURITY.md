# Security model

## §1 The one rule

**The user controls their cloud computer, so treat everything inside it as the
user's.** Any file, environment variable, process memory or disk image inside a
cloud computer can be read by the user, by any CLI they run, and by any code
those CLIs run. Hiding a secret in there does not work, whatever the Unix
permissions.

So these secrets **never** go into a cloud computer, its base image, its
environment, its startup script or its disk:

| Secret | Lives only in |
|---|---|
| OpenRouter API key | Render secret, read by Jev |
| Workspace-token signing key | Render secret, read by the Primnox API |
| Supabase service-role key / `DATABASE_URL` | Render secret |
| AWS access key for `primnox-orchestrator` (least-privilege IAM, RUNBOOK phase 3) | Render secret |
| GitHub App private key | Render secret (already the case) |

The cloud computer gets exactly one credential from Primnox: a **workspace
token**. It is built to be worthless outside its purpose (§2), so it does not
matter if the user, a CLI or a malicious package reads it.

This is what "the CLIs can't expose my Primnox API" means in practice: the
CLIs can see the workspace token, but the token can only spend that same user's
own limited budget through Jev, for 15 minutes.

## §2 Workspace tokens

| Property | Value |
|---|---|
| Format | JWT, signed with Ed25519 (`EdDSA`) by the Primnox API |
| Claims | `sub` user id, `wks` workspace id, `scope` = `["jev:chat"]`, `iat`, `exp`, `jti` |
| Lifetime | 15 minutes |
| Refresh | The agent asks `POST /v1/workspaces/token` with the previous token before expiry; the API checks the workspace is still running and not revoked |
| Revocation | `workspaces.revoked_at` set → every token for that workspace fails on the next request |
| Rate limit | Per token and per user (requests per minute), on top of the money limits |
| Reach | Only `/v1/jev/*` and `/v1/workspaces/token`. Every other route rejects it |

Leaked token, worst case: someone spends the user's own 5-hour budget for up to
15 minutes. They cannot see the OpenRouter key, other users, the model price
table or any admin route.

## §3 Jev and the API must not leak

- Never return upstream response bodies, headers or error text. Map errors to
  the codes in ARCHITECTURE.md.
- Never log prompts or replies. Log only: user id, workspace id, model alias,
  token counts, cost, status, latency. Add a test that fails if a request body
  appears in the logs.
- Model allowlist with aliases. Unknown model → `403 MODEL_NOT_ALLOWED`.
- Hard caps: request body size, `max_tokens`, messages per request, concurrent
  streams per user.
- OpenRouter account settings: Zero Data Retention on, Safety Retention
  endpoints excluded, training opt-out on, input/output logging off, and a
  credit limit on the key. See COSTS.md for the sources.
- Testers are told plainly: prompts pass through Primnox servers to the model
  provider and are not stored.

## §4 Cloud computer isolation

- One sandbox per user. Never two users in one sandbox.
- **No inbound ports.** The EC2 security group has no inbound rules. The agent
  dials out to the relay on Render; the web app reaches sessions through it,
  end-to-end encrypted.
- No IAM instance profile, no operator SSH key pair, no SSM agent. Metadata
  service: IMDSv2 only, hop limit 1, and blocked for every Unix user except
  root once the agent has redeemed its single-use bootstrap token.
- Outbound internet is allowed (the CLIs need their vendors' APIs), but block:
  cloud metadata addresses (`169.254.169.254`, `fd00:ec2::254`), Render private
  network ranges, and Supabase directly. The sandbox talks to Primnox only
  through `api.<domain>`.
- The base image is public-safe: if the image leaked, nothing in it should
  matter. Run `gitleaks` (or similar) on the image build context in CI.
- Idle sandboxes stop automatically (cost and attack surface). Disks persist so
  the user's files and CLI logins survive a stop. EBS encryption by default is on.
- **Memory on the cloud computer** is a SQLCipher database whose key exists only
  in the agent's RAM while the user has unlocked it. Full design, threat table
  and tests: [MEMORY_ON_CLOUD_PC.md](MEMORY_ON_CLOUD_PC.md).

## §5 Desktop ↔ cloud remote control (phase 5, behind a flag)

This is the riskiest feature in the product. It ships off by default.

1. **Outbound only.** The desktop opens a WebSocket over TLS to the relay
   (`relay.<domain>`, a route on Render). The PC never listens on a port.
2. **Pairing.** The user starts pairing on the desktop, which shows a 6-word
   code; they enter it in the web app. Each side has its own device key pair
   (desktop: OS keychain; cloud: the workspace's disk). The relay stores only
   public keys.
3. **End-to-end encryption.** The two devices agree a session key with X25519,
   then encrypt every frame with the updated Primnox encryption (AES-256-GCM,
   same primitives as the vault). The relay forwards ciphertext and cannot read
   or change it.
4. **Approval every time.** Each remote session needs a click on the desktop,
   unless the user has turned on "trust this cloud computer for 8 hours".
5. **Capabilities, not a shell.** The desktop exposes a list of allowed actions,
   each off by default: read files in chosen folders, write files in chosen
   folders, run commands (asks each time), screen view. No root, no system
   settings.
6. **Kill switch and audit log.** One click on the desktop ends every remote
   session and revokes the pairing. Every remote action is logged on the
   desktop, readable by the user.

## §6 Security tests (all must pass before any tester gets access)

| Test | How |
|---|---|
| No server secrets inside a cloud computer | Inside a fresh sandbox: `env`, `/proc/*/environ`, the whole filesystem and the image layers, grepped for each secret's prefix and value |
| Workspace token cannot reach other routes | Call every API route with it; only the two allowed ones answer |
| Expired / revoked token fails | Wait out `exp`; set `revoked_at`; both → 401 |
| Other user's workspace | Token for user A with `wks` of user B → 403 |
| Limits hold under parallel sessions | 20 concurrent requests that together exceed the 5-hour budget; total spend never passes it by more than one request's reservation |
| Jev leaks nothing | Force upstream errors; response body contains none of: key prefix, upstream host, provider name, server stack trace |
| No prompt text in logs | Send a unique marker string; search all logs; zero hits |
| Metadata endpoint blocked | `curl 169.254.169.254` as user `primnox` fails; the bootstrap token in user-data is already used |
| No inbound reachability | A port scan of the instance's public IP from outside finds nothing open |
| Memory encryption | Every test in MEMORY_ON_CLOUD_PC.md §9 |
