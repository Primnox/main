# Costs

Prices checked 2026-12-09 from the sources linked under each table. Providers
change prices often (Fly.io changed on 1 Oct 2026, Hetzner twice in 2026), so
re-check before paying for anything. All figures in USD unless marked €, before tax.

## §1 Price sheet

### Coordination plane: Jev + Primnox API

| Item | Price | Notes |
|---|---|---|
| Render web service, Free | $0 | Spins down after 15 min idle; 750 free instance hours per month per workspace. The repo already plans a 10-minute pinger (`web/deploy/ping.yml`) |
| Render web service, Starter | about $7/month | Always on, no cold starts |

Sources: [Render: hosting costs](https://render.com/articles/how-much-does-cloud-application-hosting-cost-for-small-businesses),
[Render pricing](https://render.com/pricing).

### Database and auth

| Item | Price | Notes |
|---|---|---|
| Supabase Free | $0 | Projects pause after 1 week of inactivity; 2 active projects |
| Supabase Pro | from $25/month | Removes the pause, adds backups |

Sources: [Supabase pricing](https://supabase.com/pricing),
[pricing snapshot, Oct 2026](https://www.withorb.com/pricing-atlas/supabase).

### Models: OpenRouter

| Item | Price | Notes |
|---|---|---|
| Model tokens | Provider's price, no markup | Pick cheap models for `fast` |
| Credit purchase fee | 5.5%, minimum $0.80 | Charged when you top up, not per request. Buy in larger chunks so the $0.80 minimum matters less |

Sources: [OpenRouter FAQ](https://openrouter.ai/docs/faq),
[privacy and ZDR settings](https://openrouter.ai/docs/guides/privacy/zdr).

### Cloud computers (one per user), sized 2 vCPU / 4 GiB for the CLIs

| Provider | Running | Stopped | Free start | Fit |
|---|---|---|---|---|
| **Daytona** | $0.1656/h (same rates as E2B) | Disk only | $200 one-time credit; 24 h sessions on the $0 tier | **Best for the free test** |
| E2B | $0.0504 per vCPU-h + $0.0162 per GiB-h → $0.1656/h | Paused sandboxes free | $100 one-time credit, but sessions max 1 hour on Hobby; Pro is $150/month | Poor fit: 1-hour cap |
| **Fly Machines** | shared-cpu-2x 512 MB is $4.39/month + $6 per extra GB → about $25.39/month always on, about $0.035/h | $0.15 per GB of root filesystem per month | No free plan | **Cheapest once paying** |
| Hetzner (one box, several users in containers) | CPX22 (2 vCPU, 4 GB) €8.49/month; CX23 €5.49 when available | n/a | No | Cheapest fixed cost, but you run the isolation yourself |

Sources: [E2B pricing](https://e2b.dev/pricing),
[E2B price formula](https://docs.e2b.dev/faq/calculate-sandbox-price),
[Daytona vs E2B](https://www.respan.ai/market-map/compare/daytona-vs-e2b),
[Daytona pricing explained](https://www.beam.cloud/blog/daytona-pricing-explained),
[Daytona session limits](https://www.agent37.com/blog/e2b-vs-daytona),
[Fly.io 2026 pricing update](https://fly.io/pricing-update/),
[Fly.io billing](https://fly.io/docs/about/billing/),
[Hetzner 2026 prices](https://www.bitdoze.com/hetzner-cloud-cost-optimized-plans/),
[CPX22](https://www.vpsbenchmarks.com/hosters/hetzner/plans/cpx22).

### Fixed extras

| Item | Price |
|---|---|
| Domain | Already owned |
| DNS + TLS | Usually $0: your registrar's DNS, and Render issues certificates for custom domains (confirm on your Render plan) |
| Anthropic Commercial Terms acceptance (CODING_CLIS.md §4) | No fee to accept |

## §2 Three budgets

Assumptions: each tester uses their cloud computer **40 hours a month** and
spends their full weekly model limit of **$1/week** (about $4.35/month, $4.58
with OpenRouter's fee). Change these and the totals scale linearly.

### A. Proof of concept: you plus 2–3 friends, about $0–6

| Item | Cost |
|---|---|
| Render Free + pinger | $0 |
| Supabase Free | $0 |
| Daytona $200 credit (≈1,200 machine-hours at 2 vCPU / 4 GiB) | $0 |
| OpenRouter: free model variants, or one $5 top-up ($5.80 with fee) | $0–5.80 |
| **Total** | **$0–6** |

### B. Closed test: 10 testers for a month, about $53–82

| Item | Cost |
|---|---|
| Render Starter (no cold starts) | $7.00 |
| Supabase Free | $0 |
| Cloud computers: Fly, 40 h each ($1.39) + 10 GB stopped disk ($1.50) | 10 × $2.89 = $28.90 |
| Models: 10 × $4.58 | $45.85 |
| **Total** | **≈ $82/month** |
| Same, with compute on Daytona's free credit | **≈ $53/month** |

### C. Early launch: 100 users, about $800/month

| Item | Cost |
|---|---|
| Render Starter or Standard | $25 (budget) |
| Supabase Pro | $25 |
| Cloud computers: 100 × $2.89 | $289 |
| Models: 100 × $4.58 | $458 |
| **Total** | **≈ $798/month**, about $8 per user |

Model spend is the biggest line at every size, and the usage limits are the
lever that controls it. At launch, either charge at least ~$8–10 per user per
month, or keep the Primnox-paid model budget for paying users and leave free
users on bring-your-own-key.

## §3 How to spend $0 until the test proves itself

1. Render Free + the existing 10-minute pinger.
2. Supabase Free (log in weekly so it does not pause).
3. Daytona's $200 credit for the cloud computers. Set auto-stop at 15 minutes idle.
4. OpenRouter: start on free model variants for plumbing tests; switch to a $5
   top-up only for the real tester week, with the key's credit limit at $5.
5. Move to paid tiers one at a time, only when a free limit actually blocks the test.
