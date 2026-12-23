# To do

2026-12-21. One list of what is open, in order, with where each comes from. Details and reasons are in
`docs/research-map.md` (all sixteen areas) and `docs/inference-audit.md` (tokens and cost). Move a line to
the CHANGELOG when it ships.

## Next

1. **Real-model test set.** The checks run on 2026-12-21 (deck, CSV, 84-slide deck, picture, PDF, data, app,
   memory, web, Code fix, `!` command) as a repeatable script with expected outcomes. Paid: run only with a yes.

## Then

6. **Outcomes per turn.** Tests passed, the person corrected it, retried: recorded, so cost per verified
   outcome can be measured.
7. **Task state in compaction.** Goal, decisions, files changed, errors, open work kept beside the summary.
8. **Usage detail.** Retry and tool-schema tokens shown apart; cost per task across turns.
9. **Named effects on tools.** Reads files, writes files, network, sends something; rules match on them.

## Later

12. **Plans as a structure** the runtime executes, with dependencies between helpers (DAG), priorities and
    a budget reserved per task.
13. **Learned routing** from the outcome data, minding selection bias; small predictive models only after.
14. **Evidence packs** per helper instead of whole documents; semantic de-duplication of context.
15. **Video QA**: frame sampling before an MP4 is saved; per-scene rendering if video becomes its own product.
16. **Screen differencing** for desktop control.
17. **Resume an interrupted turn** where it stopped.

## Only with own model serving

KV-cache quantization and offloading, speculative decoding, continuous batching (vLLM or llama.cpp
settings on the GPU).

## Outside the code

- **Tauri 2.11 → 2.13 with updater 2.14.1**, on a Windows machine. GitHub reports a critical hole in `zip` 4.6.1
  (GHSA-m665-v7pm-7grj), which only the updater uses. It can't be reached from outside: `download` checks our signature
  before the file is opened, the file stays in memory until it is installed, and the installer is an `.exe`, not a zip. The
  new version also changes `wry`, `windows` and `webview2-com`, so windows, the native browser and an update need a try
  by hand first. `glib` 0.18.5 (moderate, Linux only) comes with GTK 3 and has no newer version there. Checked 2026-12-23.
- Installer size: ONNX models and download on first launch, waiting on the AWS servers.
