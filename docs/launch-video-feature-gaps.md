# Launch video: features to build afterwards

The launch script (PRIMNOX, ~2:35) describes eight moments that Primnox 2.0 does
not do yet. The video ships with corrected lines. Each entry below is the feature
that would make the original line true, so the line can go back into the video
once the feature ships. The voiceover is a separate track, so re-cutting a line is cheap.

Status: nothing started. Sizes are rough guesses, not estimates.

| # | Script moment | What 2.0 does today | Feature to build | Where to start | Size |
|---|---|---|---|---|---|
| 1 | 0:55 "The user reaches for the mouse. Primnox immediately releases control." | Stops only on holding Esc or pressing **Take back control**. While it draws, your mouse and keyboard are held. | **Hand back control on real user input.** Physical mouse or keyboard input (not Primnox's own injected input) ends the control session at once. Decide what happens mid-draw: abort the draw, or keep holding input. | `backend/primnox2/computer/pointer.py` (the Esc watcher's keyboard hook), `computer/session.py`, `computer/glow.py` | M |
| 2 | 0:43 On-screen "PRIMNOX IS USING YOUR COMPUTER" | Label reads "Primnox is using your mouse and keyboard · hold Esc to stop". | Copy decision only: keep the current label, or change `glow.LABEL` to the shorter line. | `computer/glow.py` `LABEL` | XS |
| 3 | 0:43 "Not simulated. Not a demonstration." | The product acts on the real desktop; the video is a rendered demo. | **Real footage for marketing:** record an actual control session as video, so a future cut can use unrendered footage. Builds on the existing "Record trace". | `frontend/src/app/TraceDialog.tsx`, `kernel/trace.py` | M |
| 4a | 0:22 Primnox says "I'll take care of it." | No voice. Replies are text only. | **Spoken replies.** Local text-to-speech (Kokoro runs on-device), off by default, per-chat toggle. | new `backend/primnox2/voice/`; Settings | M |
| 4b | 0:22–1:03 One vague prompt ("I need this finished.") produces the whole chain: plan, desktop work, report, PowerPoint | Desktop control is experimental, and a turn is capped at `tools.max_tool_steps()` steps. Each capability works on its own; long unattended chains are unreliable. | **Long-horizon tasks:** plan → checkpointed steps across tools, a higher or adaptive step budget, resume after a cap, progress in the task chip. | `kernel/scheduler.py` (`max_steps = tools.max_tool_steps()`), `PlanNote`, `TaskIndicator.tsx`, `scripts/cua_bench` | L |
| 5 | 1:03 "Final artifact lands on desktop." | Sandbox output stays in the sandbox's own folder by design, and the run card lists it. | **Save an artifact to your folders:** a "Save to Desktop / Documents…" action on sandbox artifacts that goes through the existing approved-plan file tool (never overwrites; you approve). | `tools/files.py` (`change_files`), `ExecutionRun` in `packages/ui/src/components/FluentProcessBlocks.tsx` | S |
| 6 | 1:27 "CONTRADICTION DETECTED" between two knowledge-graph nodes | Only compares what's said in a chat against a stored memory ("Disagrees with memory" card). | **Document-level contradictions:** detect facts that disagree across imported documents, and mark them in the knowledge graph view. | `knowledge/graph.py`, `frontend/src/app/knowledge/KnowledgeGraph.tsx`, `ContextPanel.tsx` (existing card) | L |
| 7 | 1:48 `NAME → [PERSON_01]` | Placeholders are `§FIRSTNAME_1§`, `§LASTNAME_1§`, `§EMAIL_1§`, `§PHONENUMBER_1§`. | Optional: merge a first-and-last-name pair into one `§PERSON_1§` placeholder, a plainer card and fewer tokens. Must keep rehydration exact. | `privacy/mirror.py` (`_NAME_LABELS`, `ScrubSession`) | S |
| 8 | Final frame, no call to action | — | Video only: the CTA line is added to the current cut. Not a product feature. | — | — |

## After each ships

Re-cut the video with the original line (voiceover track in the brag output's
`work/` folder), and re-check the claim against the build that testers get.
