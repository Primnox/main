# Costs

Prices checked 2026-12-09 from the sources linked under each table. Providers
change prices often (Fly.io changed on 1 Oct 2026, Hetzner twice in 2026), so
re-check in the AWS Pricing Calculator and each provider's page before paying
for anything. All figures in USD unless marked €, before tax.

**Decision (2026-12-09): cloud computers run on AWS EC2 in Mumbai
(`ap-south-1`).** Daytona and Fly stay listed as fallbacks.

## §1 Price sheet

### Cloud computers: AWS EC2, Mumbai (`ap-south-1`)

| Item | Price | Notes |
|---|---|---|
| `t4g.medium` (2 vCPU, 4 GiB, ARM Graviton) | $0.0224/h | Only while running. Default size |
| `t3.medium` (2 vCPU, 4 GiB, x86) | about $0.0448/h | Fallback if a CLI (check Antigravity first) has no Linux ARM build |
| Public IPv4 address | $0.005/h | An auto-assigned public IP is released when the instance stops, so it's only charged while running |
| EBS gp3 disk | about $0.0912/GB-month (2021 figure; confirm) | **Charged while it exists, running or stopped.** No disk comes with the instance: you pick a size, 1 GB to 16 TB |
| CPU credits (t4g/t3 unlimited mode) | $0.04 per vCPU-hour above baseline | Long builds can run past the baseline. Alert on it, or switch to standard mode to cap it |
| **NAT Gateway: never create one** | $0.045/h, about $33/month, from the moment it exists | The "VPC and more" console wizard can add one. Use public IPs with no inbound ports instead |
| EBS encryption by default | $0 | Uses the AWS-managed key |
| New-account credit | Up to $200 ($100 at sign-up + up to $100 for trying services) | The free plan closes after 6 months or when credits run out, unless you upgrade to the paid plan |

**Disk size per user: 10 GB minimum.** Each instance's disk holds the whole
system (Ubuntu, Node, the three CLIs, the agent) plus the user's files, so 5 GB
is not enough on EC2. 10 GB ≈ $0.91/month, 20 GB ≈ $1.82, 30 GB ≈ $2.74.

Ways to cut disk cost later, if needed:
- **Snapshots:** snapshot and delete the volume after N days without use;
  restore on the next start (slower first start). Check Mumbai's snapshot price.
- **Shared hosts:** several users in containers on one bigger instance with one
  disk. Cheaper per user, but you build the isolation (SECURITY.md §4).

Sources: [EC2 On-Demand pricing](https://aws.amazon.com/ec2/pricing/on-demand/),
[VPC pricing: public IPv4 and NAT Gateway](https://aws.amazon.com/vpc/pricing/),
[EBS pricing](https://aws.amazon.com/ebs/pricing/),
[gp3 in Mumbai (May 2021)](https://zesty.co/?p=1275),
[T4g unlimited mode](https://aws.amazon.com/ec2/pricing/on-demand/),
[AWS Free Tier](https://aws.amazon.com/free/).

### Coordination plane: Jev + Primnox API

| Item | Price | Notes |
|---|---|---|
| Render web service, Free | $0 | Spins down after 15 min idle; 750 free instance hours per month per workspace. The repo already plans a 10-minute pinger (`web/deploy/ping.yml`) |
| Render web service, Starter | about $7/month | Always on, no cold starts |
| Render persistent disk | $0.25/GB-month, paid services only | **Not used.** The server is stateless (below) |

**Render stores nothing.** Its filesystem is wiped on every deploy and restart,
and a persistent disk would block running more than one instance and cause
downtime on every deploy. So `web/server` keeps no files: data goes to
Supabase, user files to the user's EC2 disk, and shared context or encrypted
backups to Supabase Storage or S3.

Sources: [Render: hosting costs](https://render.com/articles/how-much-does-cloud-application-hosting-cost-for-small-businesses),
[Render pricing](https://render.com/pricing),
[Render disks](https://render.com/docs/disks),
[Render disk price (staff answer)](https://community.render.com/t/disk-usage-time-and-payment-price/15770).

### Database and auth: Supabase

| Item | Price | Notes |
|---|---|---|
| Supabase Free | $0 | 500 MB database, shared CPU, 500 MB RAM. Pauses after a week of inactivity. Enough for the test: usage rows are tiny |
| Supabase Pro | $25/month | Includes $10/month compute credit (one Micro instance), 8 GB disk then $0.125/GB, 100K monthly active users, 100 GB file storage. No pausing |
| AWS RDS Postgres (`db.t4g.micro`, Mumbai), for comparison | about $0.021/h ≈ $15/month + storage | Database only: you'd build auth yourself. **Not chosen** |

Sources: [Supabase pricing](https://supabase.com/pricing.md),
[Supabase billing](https://supabase.com/docs/guides/platform/org-based-billing),
[db.t4g.micro prices](https://sparecores.com/database/aws/db.t4g.micro).

### Encryption

| Item | Price | Notes |
|---|---|---|
| Primnox's own encryption (vault, SQLCipher, sealed sync) | $0 | Keys live on the user's devices; see MEMORY_ON_CLOUD_PC.md |
| AWS KMS | $1/key/month + $0.03 per 10,000 requests after 20,000 free | **Not needed.** Only relevant if the server ever held keys, which the design forbids |

Encrypted fields grow by 28 bytes each (AES-256-GCM IV and tag). Store them as
`bytea`, not base64 text, to avoid another third.

Source: [AWS KMS pricing](https://aws.amazon.com/kms/pricing/).

### Models: OpenRouter

| Item | Price | Notes |
|---|---|---|
| Model tokens | Provider's price, no markup | Pick cheap models for `fast` |
| Credit purchase fee | 5.5%, minimum $0.80 | Charged when you top up, not per request. Buy in larger chunks so the $0.80 minimum matters less |

Sources: [OpenRouter FAQ](https://openrouter.ai/docs/faq),
[privacy and ZDR settings](https://openrouter.ai/docs/guides/privacy/zdr).

### Fallback cloud-computer providers

| Provider | Running | Stopped | Free start | Fit |
|---|---|---|---|---|
| Daytona | $0.1656/h (same rates as E2B) | Disk only | $200 one-time credit | Fastest to set up (sandboxes start in seconds, start/stop/isolation built in) |
| E2B | $0.1656/h | Paused sandboxes free | $100 credit, but 1-hour sessions on Hobby | Poor fit |
| Fly Machines | about $0.035/h | $0.15/GB-month root filesystem | None | About 30% more than EC2 at 10 GB |
| Hetzner (one box, containers) | CPX22 €8.49/month | n/a | None | Cheap fixed cost, you build the isolation |

Sources: [E2B pricing](https://e2b.dev/pricing),
[Daytona pricing explained](https://www.beam.cloud/blog/daytona-pricing-explained),
[Fly.io 2026 pricing update](https://fly.io/pricing-update/),
[Hetzner 2026 prices](https://www.bitdoze.com/hetzner-cloud-cost-optimized-plans/).

### Fixed extras

| Item | Price |
|---|---|
| Domain | Already owned |
| DNS + TLS | Usually $0: your registrar's DNS, and Render issues certificates for custom domains (confirm on your Render plan) |
| Anthropic Commercial Terms acceptance (CODING_CLIS.md §4) | No fee to accept |

## §2 Three budgets

Assumptions: each tester uses their cloud computer **40 hours a month** with a
**10 GB** disk, and spends their full weekly model limit of **$1/week** (about
$4.35/month, $4.58 with OpenRouter's fee). Change these and the totals scale
linearly.

EC2 per tester per month: 40 h × $0.0224 = $0.90 running, + 40 h × $0.005 =
$0.20 IPv4, + 10 GB × $0.0912 = $0.91 disk → **$2.01**.

The coding CLIs cost Primnox nothing in model fees: each user signs in with
their own Claude, ChatGPT or Google account, and that usage counts against
their own plan.

### A. Proof of concept: you plus 2–3 friends, about $0–6

| Item | Cost |
|---|---|
| Render Free + pinger | $0 |
| Supabase Free | $0 |
| EC2, paid from the $200 AWS credit | $0 |
| OpenRouter: free model variants, or one $5 top-up ($5.80 with fee) | $0–5.80 |
| **Total** | **$0–6** |

### B. Closed test: 10 testers for a month, about $53–73

| Item | Cost |
|---|---|
| Render Starter (no cold starts) | $7.00 |
| Supabase Free | $0 |
| EC2: 10 × $2.01 | $20.10 |
| Models: 10 × $4.58 | $45.85 |
| **Total** | **≈ $73/month** |
| Same, with EC2 paid from the $200 AWS credit | **≈ $53/month** |

### C. Early launch: 100 users, about $710/month

| Item | Cost |
|---|---|
| Render Starter or Standard | $25 (budget) |
| Supabase Pro | $25 |
| EC2: 100 × $2.01 | $201 |
| Models: 100 × $4.58 | $458 |
| **Total** | **≈ $709/month**, about $7 per user |

Model spend is the biggest line at every size, and the usage limits are the
lever that controls it. At launch, either charge at least ~$7–10 per user per
month, or keep the Primnox-paid model budget for paying users and leave free
users on bring-your-own-key.

## §3 How to spend $0 until the test proves itself

1. Render Free + the existing 10-minute pinger.
2. Supabase Free (log in weekly so it does not pause).
3. EC2 on the $200 AWS credit. Auto-stop after 15 idle minutes. Set an AWS
   Budget alert at $5, $20 and $50 on day one.
4. No NAT Gateway, ever. Check the VPC console after setup: the NAT Gateways
   list must be empty.
5. OpenRouter: start on free model variants for plumbing tests; switch to a $5
   top-up only for the real tester week, with the key's credit limit at $5.
6. Move to paid tiers one at a time, only when a free limit actually blocks the test.
