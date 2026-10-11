# Primnox docs

Product and design intent live at the repo root: [`PRODUCT.md`](../PRODUCT.md), [`DESIGN.md`](../DESIGN.md) and [`CHANGELOG.md`](../CHANGELOG.md). Specs and plans for work in progress live in [`.planning/`](../.planning/).

## architecture/ — how the system is built
- [`ARCHITECTURE_V2.md`](architecture/ARCHITECTURE_V2.md) — the desktop app's architecture
- [`ARCHITECTURE_WEB.md`](architecture/ARCHITECTURE_WEB.md) — Primnox Web
- [`CONVERSATION_RUNTIME_SPEC.md`](architecture/CONVERSATION_RUNTIME_SPEC.md) — CRS/1.0, the conversation runtime spec
- [`schema/`](architecture/schema/) — the V2 database schema and its entity diagram
- [`CAPABILITY_MATRIX.md`](architecture/CAPABILITY_MATRIX.md) — what Primnox can do, by area
- [`PROVIDERS_FEATURE_LEDGER.md`](architecture/PROVIDERS_FEATURE_LEDGER.md) — model providers and routing, feature by feature
- [`SPEC_RECONCILIATION.md`](architecture/SPEC_RECONCILIATION.md) — the original spec against what was built
- [`sandbox-runtime-limitations.md`](architecture/sandbox-runtime-limitations.md) — what the code sandbox can and can't run

## design/ — UX principles and patterns
- [`DESIGN_PRINCIPLES.md`](design/DESIGN_PRINCIPLES.md)
- [`PROGRESSIVE_DISCLOSURE_FRAMEWORK.md`](design/PROGRESSIVE_DISCLOSURE_FRAMEWORK.md), its [summary](design/PROGRESSIVE_DISCLOSURE_SUMMARY.md) and the [rules by feature](design/DISCLOSURE_RULES_BY_FEATURE.md)
- [`failure-recovery-ux.md`](design/failure-recovery-ux.md) — failure and recovery taxonomy, with the RecoveryBlock [guide](design/RECOVERY_IMPLEMENTATION.md) and [summary](design/RECOVERY_BLOCK_SUMMARY.md)

## research/ — what others do and what we learned
- [`COMPETITIVE_BENCHMARK.md`](research/COMPETITIVE_BENCHMARK.md)
- [`ui/`](research/ui/) — the 13-unit UI research programme (assistants, coding agents, artifacts, agent status, navigation, benchmark roadmap)

## roadmap/ — where it's going
- [`STRATEGIC_ROADMAP.md`](roadmap/STRATEGIC_ROADMAP.md) and the [v3–v4 roadmap (PDF)](roadmap/primnox-v3-v4-roadmap.pdf)
- [`launch-video-feature-gaps.md`](roadmap/launch-video-feature-gaps.md) — features the launch video shows that still need building

## guides/ — how to do things
- [`releasing.md`](guides/releasing.md) — cutting and signing a desktop release
- [`V2_README.md`](guides/V2_README.md) — running the V2 workspace
- [`V2_IRL_VALIDATION_PLAN.md`](guides/V2_IRL_VALIDATION_PLAN.md) — validating V2 in real use
- [`API_INJECTION_GUIDE.md`](guides/API_INJECTION_GUIDE.md) — loading synthetic data for end-to-end tests
- PDFs: [start here](guides/primnox-start-here.pdf), [v1 vs v2](guides/primnox-v1-vs-v2.pdf), [v2 before and after](guides/primnox-v2-before-after.pdf)

## archive/ — point-in-time records, kept for history
- [`SESSION_FINDINGS.md`](archive/SESSION_FINDINGS.md), [`session-log-2026-09-18-to-25.md`](archive/session-log-2026-09-18-to-25.md), [`VERIFICATION_AUDIT.md`](archive/VERIFICATION_AUDIT.md), [`SLDB_STATUS.md`](archive/SLDB_STATUS.md)
