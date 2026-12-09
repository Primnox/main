# Coding CLIs in the cloud computer

Every cloud computer image ships with three CLIs. Each user signs in with
**their own** account. Primnox never pays for, holds, copies or forwards these
logins. That is a security rule (SECURITY.md §1) and, for Claude Code, a
licensing condition (§4 below).

Checked 2026-12-09. Re-check before launch; all three change often.

## §1 Antigravity CLI (`agy`)

- Replaced Gemini CLI, which Google retired in June 2026
  ([Real Python](https://realpython.com/antigravity-cli/)).
- Install (Linux): `curl -fsSL https://antigravity.google/cli/install.sh | bash`,
  installs to `~/.local/bin/agy`
  ([docs](https://antigravity.google/docs/cli/install)). Native binary, no Node.
- Sign-in on a remote machine: over SSH it detects that it cannot open a
  browser and prints an authorization URL to open on another device
  ([Arm install guide](https://learn.arm.com/install-guides/antigravity/)).
- Alternative: the user sets their own `GEMINI_API_KEY`; requests then go
  straight to the Gemini API with no account session
  ([docs](https://antigravity.google/docs/cli/install)).
- Do **not** set `GOOGLE_GEMINI_BASE_URL` to Jev. The CLI talks to Google on the
  user's account, not through Primnox.

## §2 Claude Code (`claude`)

- Install with Anthropic's official installer; never modify the binary.
- Runs on **the user's own Claude subscription** (or their API key). Their
  plan's limits apply; Primnox's 5-hour and weekly limits do not, and Primnox
  pays nothing for this usage. The same holds for Codex and Antigravity.
- Sign-in on a remote machine: run `claude`, choose the Claude account, open the
  printed URL on any device, paste the code back. For long-running unattended
  use the user can run `claude setup-token`, which makes a one-year token used
  via `CLAUDE_CODE_OAUTH_TOKEN`
  ([docs](https://code.claude.com/docs/en/team)).
- Usage pools: from 15 June 2026, programmatic use (headless `claude -p`, the
  Agent SDK, third-party tools) draws from a separate credit, while interactive
  use stays on the subscription limits
  ([The Register](https://www.theregister.com/ai-ml/2026/05/14/anthropic-tosses-agents-into-the-api-billing-pool/5240748)).
  Users running Claude Code in a terminal session interactively are the normal case.

## §3 Codex CLI (`codex`)

- Sign-in on a remote machine: `codex login --device-auth`, then open the
  printed link on any device and enter the one-time code
  ([OpenAI docs](https://developers.openai.com/codex/auth)). The code expires
  after 15 minutes.
- Credentials are cached at `~/.codex/auth.json` on the user's own disk.

## §4 Anthropic's conditions for hosting Claude Code (read before launch)

From [Claude Code legal and compliance](https://code.claude.com/docs/en/legal-and-compliance):

- Preinstalling or running Claude Code in a product's hosted sandboxes requires
  Primnox to agree to Anthropic's **Commercial Terms of Service**. Do this before
  testers get access (RUNBOOK phase 0).
- The Claude Code binary must be installed and run as published, with no
  authentication method removed or disabled.
- Primnox must not pay for, resell or intermediate Claude usage. Each user signs
  in with their own Anthropic API key or Claude subscription.
- Primnox must not collect, store or intermediate Claude.ai credentials or
  session tokens; sign-in must complete through Anthropic's own flow.
- Marketing may say the cloud computer "has Claude Code preinstalled", in plain
  text only, with no Claude or Anthropic logos or names in Primnox branding.

Apply the same principle to Antigravity and Codex: the user signs in through
the vendor's own flow, and Primnox never touches the credential. Read Google's
and OpenAI's current terms for hosted use before launch; this doc only checked
Anthropic's.

## §5 What this means for the build

| Rule | Implementation |
|---|---|
| Logins stay on the user's disk | `~/.claude`, `~/.codex`, `~/.gemini` live on the workspace's persistent disk. No Primnox job reads, copies, backs up or uploads them |
| No token collection | The web app never asks for a CLI token. No "paste your token here" field anywhere in Primnox |
| No routing through Jev | The CLIs' own environment does not get the workspace token. The Primnox agent holds it in its own process; the CLIs talk to their vendors directly |
| Unmodified binaries | Image build installs each CLI from its official installer, pins the version, records the checksum |
| Honest labels | UI text: "Claude Code (sign in with your own Anthropic account)" and the same pattern for the others |

## §6 Image recipe (for the Dockerfile Claude Code will write)

Built as an EC2 AMI with Packer (RUNBOOK phase 3), `arm64` for `t4g.medium`.
Before building, confirm each CLI and `sqlcipher3` has a Linux ARM build; if
one doesn't, build `x86_64` for `t3.medium` instead.

```
base: ubuntu 24.04 (arm64, or x86_64 fallback)
packages: git curl ca-certificates build-essential python3 python3-venv tmux ripgrep
node: current LTS (for Claude Code and Codex if their installers need it)
CLIs: agy (official script), claude (official installer), codex (official package)
user: non-root "primnox" with sudo OFF (runs the CLIs and sessions)
primnox-agent: systemd service, its own Unix user; holds the workspace token,
               memory.db (SQLCipher) and its key in RAM; serves the MCP socket
hardening: no swap, kernel.yama.ptrace_scope=2, core dumps off,
           no SSM agent, no SSH authorized_keys for operators
mcp: /usr/local/bin/primnox-mcp registered in each CLI's MCP config
health: agy --version && claude --version && codex --version
size check: image under 3 GB
```

## §7 Tests

| Test | Pass when |
|---|---|
| All three CLIs start | `--version` works in a fresh workspace |
| Remote sign-in works for each | A tester completes the URL/device-code flow from a phone |
| Logins survive a stop | Stop and start the workspace; all three are still signed in |
| No Primnox secret visible to a CLI | Inside a CLI session, the env and files contain no server secret (SECURITY.md §6) |
| Primnox never reads CLI logins | Code search: no reference to `.claude`, `.codex`, `.gemini` paths outside the image recipe |
