# Primnox against Claude Code: what is missing

**Update 2026-12-21:** engine gaps 1-4, the Code items and per-helper cost are built (see CHANGELOG,
"How Primnox talks to a model") and were checked the same night against real models through OpenRouter
(DeepSeek V4.1 Flash, Claude Haiku 5.5, GPT-5.6 Luna, Gemini 4 Hydrogen), which also found and fixed the
64,000-token window and the dropped pictures. Released in 2.0.0-alpha.4. Still open: the real-model checks
as a repeatable test set (the scripts were throwaway), a local failure report, and the inference gaps in
`docs/inference-audit.md`.

2026-12-20. Checked in the code, not from memory of what was built. The earlier `claude-parity.md`
compared Primnox with the Claude **app** and filed prompt caching, MCP and the computer-use API under
"not applicable", which is how the gaps below went unnoticed. This one compares with **Claude Code**, and
counts the engine (how Primnox talks to the model), not only screens and commands.

Primnox Code already has Claude Code's screens and commands: plan/auto/ask modes, permission rules, hooks,
subagents, MCP, plugins, skills, custom commands, CLAUDE.md-style instructions, rewind, fork, worktrees,
/compact and auto-compact, /context, /usage, /review, /security-review, /init, /loop, schedules, background
commands, a task list, a headless CLI. The gaps are underneath.

## The engine: worst first

| # | Gap | Where | What it costs today |
|---|---|---|---|
| 1 | **No native tool calling.** Every model writes calls as text (`<tool name="x">{json}</tool>`) and Primnox parses them; tools are sent to the provider only as a retry after a silent reply (`gateway.offering`, `scheduler.py` `offer_next`). Claude Code sends its tools and gets structured calls back. | `tools/runtime.py` prompt, `tools/native_calls.py` (20 trained syntaxes parsed back out), `models/gateway.py` | Broken JSON in calls, stray braces, `files` sent as a string, a 21,000-character file re-sent whole. "Silent" replies: DeepSeek through OpenRouter makes a real tool call the supplier swallows because no tools were offered, 7 in 20 replies (measured 2026-12-17). |
| 2 | **One tool call per reply.** The prompt says "One tool call per reply. Wait for the result before calling another." and the loop runs `calls[0]`. Claude Code runs independent calls together (read five files, search three places). | `tools/runtime.py:537`, `kernel/scheduler.py:611` | Every step is a full round trip that re-sends the conversation. An 84-slide deck took 30 steps and 10 minutes and hit the step limit; exploring a project takes 15 steps where 4 would do. |
| 3 | **Prompt caching only on the direct Anthropic route.** OpenRouter (and every OpenAI-style provider) gets no cache markers, so Claude and Gemini through OpenRouter pay full price for the whole conversation on every step. No provider's cached-token count is read back (`prompt_tokens_details.cached_tokens`), so Usage shows 0 cache reads for DeepSeek, where caching happens on DeepSeek's side anyway. | `models/gateway.py` `_cacheable_*` used only by `AnthropicProvider` | Cost on Claude/Gemini via OpenRouter; wrong Usage numbers everywhere else. |
| 4 | **Images never reach the model.** Pictures are read with local OCR; no request ever carries an image. Claude Code sends screenshots and images to a model that can see. | no `image_url` / image block anywhere in `models/` or `context/` | "What's wrong in this screenshot", checking a page Code built in its browser, reading a chart or a diagram: the model gets OCR text or nothing. |
| 5 | **The model wasn't told what its sandbox lacks.** | `sandbox/capabilities.py` | Fixed 2026-12-20 (missing libraries are named, and Settings installs them). |

## Code, smaller

| Gap | Claude Code | Primnox |
|---|---|---|
| Run a command straight from the box | `!npm test` runs it and puts the output in the conversation | No; ask Primnox, or use the Terminal pane |
| Custom status line | A script prints the line under the box | No |
| Thinking shown and steered per request | "think hard" words, Tab to toggle | /effort only |

## How Primnox is checked: the gaps that let the rest through

| Gap | What would catch it |
|---|---|
| Every test uses scripted model replies, which never misbehave. Every bug found on 2026-12-20 came from real chats. | A set of ~20 real tasks run on DeepSeek Flash (cents a run, with the user's yes each time), scored on steps, time and whether it finished. |
| Primnox does not notice its own failures; they were found by querying `primnox.db` by hand. | A local weekly report: failed and stopped turns, step limits, repeated calls, tool errors, with the reason for each. |
| Fixes reach the installed app only with a release; alpha.3 still has the models that don't load, no Python libraries and 2,000-character file reads. | Release more often. |

## Order to do them in

1. Release alpha.4 (today's fixes).
2. Native tool calling for providers that support it, text kept as the fallback for those that don't (#1).
3. Several calls per reply, run together when they only read (#2). Needs #1 to be reliable.
4. Caching through OpenRouter and cached-token counts (#3).
5. Real-model test set, then the failure report.
6. Images to vision models (#4).
7. The smaller Code items.
