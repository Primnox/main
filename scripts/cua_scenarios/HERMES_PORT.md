# Hermes agent harness: what to port into Primnox

Read-only study. Hermes tree: `C:\Users\Cyanexani\AppData\Local\hermes\hermes-agent` (called H below).
Primnox: `C:\project\backend\primnox2` (called P below).

Two honest corrections up front, so nothing here is oversold:

- Hermes does NOT solve bug (a) by itself. Its sequential executor runs every call in a batch, including
  calls after `clarify`. `clarify` is only a barrier against PARALLEL execution. The ask-then-act fix must be
  written fresh in Primnox; Hermes gives the schema/prompt wording and the barrier idea.
- Hermes native tool use is OpenAI `tool_calls`. Its text-parsing path (`<tool_call>` JSON) exists only for the ACP
  bridge (`agent/acp_openai_bridge.py`), which is the closest analogue to `claude_code_bridge.py`.

## Ranked ports (by impact on bugs a-f)

| # | Port | Fixes | Effort |
|---|------|-------|--------|
| 1 | Final reply = last model step only, not the join of every step's prose | (b) | small |
| 2 | Parse ALL calls in a reply; an `ask_user` makes every other call in that reply "skipped, depends on the answer" | (a) | small-medium |
| 3 | Strip stray/unterminated tool-call markup (`</tool_call>` etc.) in StreamFilter and bridge; fix the `<tool` prefix opener swallowing `<tool_call>` | (c) | small |
| 4 | Result-based repeat guard (identical call AND identical result, notice at 3rd, cycle detection) instead of "observing tools are exempt" | (d) | small-medium |
| 5 | Make failover opt-in and loud: no silent cross-model switch mid-turn, visible notice, primary restored next turn | (f) | small |
| 6 | Computer-use result `verdict` ladder (done / verify_fresh_state / escalate) copied into click results | (e) | medium (already in flight) |
| 7 | Tool-name repair, arg-JSON repair tiers, 3-strike invalid-call exit with tool-role error results | robustness | small |
| 8 | Prompt blocks: tool-use enforcement, "parallel only when independent", missing-context rule, clarify schema wording | (a), (d) | small |

---

## 1. Tool-call loop: parsing and repair (items asked: 1)

### Hermes

Native calls are validated in `agent/turn_tool_validation.py::validate_tool_calls`:

1. uniquify duplicate call ids;
2. `agent/agent_runtime_helpers.py::repair_tool_call` repairs the NAME (case, `-`/space to `_`, CamelCase, `_tool` suffix, XML attribute
   fragments leaked into the name, then `difflib.get_close_matches(cutoff=0.7)`);
3. unknown names get a tool-role error result listing valid tools (a blank name gets a terse error so it does not prime a loop);
4. a batch with both valid and invalid names runs the valid ones; strikes only advance when NO call in the turn is valid, exit at 3;
5. arguments: empty to `{}`, dict to `json.dumps`, bad JSON retried up to 3 times, then tool-role error results.
   Args that do not end in `}` or `]` are treated as truncated and the turn exits as partial instead of running half a call.

```python
# agent/turn_tool_validation.py
_truncated = any(
    not (tc.function.arguments or "").rstrip().endswith(("}", "]"))
    for tc in tool_calls if tc.function.name in invalid_names)
if _truncated:
    ... return _verdict("return", _partial_exit(...))   # refuse to execute
```

JSON repair for arguments is `agent/message_sanitization.py::_repair_tool_call_arguments` (control chars via `strict=False`,
trailing commas, string-aware bracket rebalance).

Text-format parsing (the ACP bridge) is `agent/acp_openai_bridge.py::extract_tool_calls_from_text`. The load-bearing detail: it returns
`(calls, cleaned_text)` and removes only the CONSUMED spans, merging overlapping spans:

```python
TOOL_CALL_BLOCK_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)
...
for pattern, group in ((TOOL_CALL_BLOCK_RE, 1), (TOOL_CALL_JSON_RE, 0)):   # XML first, bare JSON only if XML found nothing
    for m in pattern.finditer(text): ...
    if extracted: break
```

Parallel vs sequential and dependent calls: `agent/tool_dispatch_helpers.py::_plan_tool_batch_segments`. Order is preserved; interactive
tools are barriers; only read-only tools run in parallel; unparseable args are a barrier.

```python
_NEVER_PARALLEL_TOOLS = frozenset({"clarify", "manage_connections", "manage_catalog", "setup_beat", "set_theme"})
_PARALLEL_SAFE_TOOLS = frozenset({"read_file", "search_files", "web_search", ...})  # reads only
```

`agent/run_agent.py::_deduplicate_tool_calls` (H `run_agent.py:1210`) drops identical `(name, canonical-args)` pairs within one turn, first wins.

### Primnox today

- `tools/runtime.py::parse_call` returns ONE call: `m = min(matches, key=lambda m: m.start())`. Everything after it in the reply is silently
  dropped (not reported to the model).
- Format priority is by FORM, not position: `matches = [_TOOL_BLOCK.search(text)]` first, then DSML, then variants. A reply with an
  `ask_user` in a variant form and a canonical `<tool name="click_element">` runs the click. This is the most plausible path for (a).
- `parse_call` has good repair already (`_balance_brackets`, `_salvage_single_value`, `_without_partial_closer`, `_unterminated`).
  Name repair does not exist: `_parse_dsml` requires an exact name, `_variant_patterns` is an exact-name alternation.
- Gateway (`models/gateway.py` ~509-521) reads only `delta.content` / reasoning. It ignores `delta.tool_calls`, so the bridge's
  `_parse_calls` output is dropped if the request ever carries `tools`.

### Port

- Add `parse_calls(text) -> list[dict]` returning every call in positional order across all forms (sort all matches by `start()`), keep
  `parse_call` as `parse_calls(text)[0]`. Do not let form priority reorder calls.
- Add `repair_tool_name(name, valid)` in `tools/runtime.py` (port `repair_tool_call` nearly verbatim; it is pure string logic) and use it in
  `parse_call` / DSML / variant paths and before `tools.execute`.
- Keep P's existing 1-malformed-correction rule; adopt H's "truncated args (no closing brace) are never run" check, which `_looks_complete`
  mostly covers already.

---

## 2. Ask-user before acting (bug a)

### Hermes

`tools/clarify_tool.py`. Schema text is the part to copy (it teaches the model when to batch and when not to):

```python
"one call (one form beats a chain of clarify calls; if one answer would "
"change another question, ask separately)... Prefer deciding low-stakes "
"questions yourself; don't use this for dangerous-command confirmation"
```

Prompt side (`agent/prompt_builder.py`, `<missing_context>` block): "Use the appropriate permitted lookup tool when missing information
is retrievable... Ask a clarifying question only when the information cannot be retrieved by tools. If you must proceed with incomplete
information, label assumptions explicitly."
Headless sessions are told not to call `clarify` at all (`prompt_builder.py:335`).

Hermes has NO "skip later calls after clarify" gate: `_execute_tool_calls_sequential` loops over all calls. So copying Hermes verbatim would
not fix (a).

### Primnox today

`tools/builtins.py::_ask_user` blocks on `permissions.broker.ask(...)` and returns "The user chose: X". The scheduler
(`kernel/scheduler.py`, loop at ~462-680) executes exactly one call per step, so a SECOND call in the same reply is dropped, not run. The
dependent action that ran on a guess therefore most likely came from (i) form-priority in `parse_call` (see 1), or (ii) a reply where the action came
first, or (iii) timeout path: `_ask_user` returns `status: success`, "Nobody answered. Proceed with your best judgement" which licenses acting on
a guess.

### Port (concrete)

In `scheduler.py` after `parse_calls(reply)`:

```python
calls = tools.parse_calls(reply)
ask = next((c for c in calls if c["name"] == "ask_user"), None)
if ask is not None:
    call = ask                       # run ONLY the question
    skipped = [c["name"] for c in calls if c is not ask]
    # append to the tool result: "Skipped (depends on the answer): click_element. Re-issue after you have the answer."
```

Also: change the timeout/"no usable answer" results in `_ask_user` from `status: success` + "proceed with best judgement" to `status: error`
+ "No answer was given. Do not perform the action that depended on it; tell the user what you need." Add Hermes's clarify sentence ("if one answer
would change another question, ask separately; an action that depends on the answer goes in a LATER reply") to the `ask_user` description in
`tools/builtins.py:830`.

---

## 3. Loop/repeat guards, step limits, duplicate final answers (items asked: 2; bugs b, d)

### Hermes: repeat guard

`agent/tool_guardrails.py` (controller is pure; runtime decides). Key facts:

- Signature = sha256 of canonical args. Identity for a streak is `(tool, args, RESULT hash)`, so re-reading a window that CHANGED is not a repeat.
- 3rd consecutive identical call+result appends a notice to the result. Pollers are exempt. A repeating cycle of 2-4 calls (A,B,A,B) is detected too.
- Hard stop only for unattended platforms; on interactive it is notice-only.
- From the 2nd byte-identical result >= 512 chars, the duplicate payload becomes a reference stub (context saving).

```python
STALL_GUARD_IDENTICAL_CALL_THRESHOLD = 3
_IDENTICAL_CALL_NOTICE = ("[hermes note: this is the {ordinal} consecutive identical call to {tool_name} with "
    "identical arguments returning the same result. Do not repeat it — change arguments, use a different tool, "
    "or proceed with what you have.]")
```

Computer use adds `tools/computer_use/tool.py::_screenshot_dedup_check`: when a capture of the same target is byte-identical to the previous
one, return text metadata plus "screen unchanged" and omit the image (max 2 omissions in a row).

### Primnox today

`scheduler.py::_repeat_is_pointless`: `return earlier["status"] == "error" or name not in _OBSERVING`. `_OBSERVING` includes `read_window`,
`list_windows`, `read_page`, `wait_for`. So any number of identical `read_window` calls is allowed; the only ceiling is `tools.max_steps`
(16 in `settings/tunables.py:340`). That is bug (d). The key (`_call_key`) is args-only, never the result.

### Port

- Record `result_hash` in `seen_calls` (hash of `result["summary"]` plus output, or the ledger text). In the `_OBSERVING` branch: allow the
  call, but if the new result hash equals the previous one for this key, increment a streak; at streak 3 append H's notice to the
  tool result text; at streak 5 treat like `repeating` (existing `ended_early` path).
- Also fire when the same observing tool repeats with no ACTION call between (a `read_window` x4 with no click/type in between), regardless of args.
- Port `_detect_identical_cycle` idea only if cycles show up; cheap version: keep the last 8 `(key, result_hash)` and flag a period-2 repeat.
- Port screenshot-dedup into `tools/computer.py` read results: when the window tree/screenshot hash equals the last for the same window, return
  "unchanged since last read" (short) instead of the full tree. This directly cuts the cost of (d).

### Step limits / stopping

H: `agent/iteration_budget.py`, wrap-up injection (`conversation_loop.py::_maybe_inject_run_budget_wrapup`), 3-strike invalid tool calls, empty-response
retry ladder (`turn_empty_response.py`). P already has `max_steps`, `_WRAP_UP` and a no-tools final call. That is equivalent; nothing to port except
the "invalid tool call 3 strikes" (item 7).

### Duplicate final answers (bug b)

H's rule: the final answer is the LAST assistant message's content. Interim prose that came with tool calls is stored as interim commentary and
never concatenated into the answer. `agent/turn_tool_round.py::stage_tool_call_message` even computes `duplicate_previous_interim` to avoid re-showing
identical commentary:

```python
duplicate_previous_interim = (bool(current_interim_visible) and previous_msg.get("role") == "assistant"
    and previous_msg.get("finish_reason") == "incomplete"
    and agent._interim_assistant_visible_text(previous_msg) == current_interim_visible)
```

P: `scheduler.py` builds `final = _strip_breadcrumbs("".join(visible_total)).strip()` where `visible_total` accumulates the prose of EVERY step
(and the `_WRAP_UP` call). A step that says "Done, X" next to a tool call, followed by a final step that says "Done, X", yields it twice. Confirmed
root cause of (b).

Port: track per-step prose (`step_prose: list[str]`, filled from `visible_total[shown_before:]` per step). At the end:

```python
last = step_prose[-1].strip()
earlier = "\n\n".join(p.strip() for p in step_prose[:-1] if p.strip())
final = last if last else earlier                 # last non-empty step wins
# if the last step merely restates earlier prose, drop the earlier copy:
if last and earlier and (last in earlier or earlier in last): final = max(last, earlier, key=len)
```

Keep live streaming as is (tokens already emitted), but store/return `final` as above and emit a `token.replace`-style correction only if the
front end supports it; otherwise at least dedupe what is stored via `turns.complete(turn_id, final)`. Add a regression test: step 1 prose "Done." + tool call, step 2 "Done." gives one "Done.".

---

## 4. Stray `</tool_call>` shown as the reply (bug c)

### Hermes

Two layers. Streaming/display strip in `hermes_cli/cli_render.py::_strip_reasoning_tags` plus shared patterns in
`agent/agent_runtime_helpers.py`:

```python
_STRAY_TOOL_CALL_CLOSER_PATTERN = re.compile(
    rf'</(?:{_NS_PREFIX}(?:{"|".join(_TOOL_CALL_TAG_NAMES)}|function))>\s*', re.IGNORECASE)
_UNTERMINATED_TOOL_CALL_PATTERN = re.compile(
    rf'(?:^|\n)[ \t]*<{_NS_PREFIX}(?:{"|".join(_TOOL_CALL_TAG_NAMES)})\b[^>]*>.*$' ..., re.DOTALL | re.IGNORECASE)
```

`_TOOL_CALL_TAG_NAMES` = tool_call, tool_calls, tool_result, function_call, function_calls (+ namespaced). An unclosed tool call is dropped to end of
text (it is unrecoverable); prose that merely mentions a tag survives because the unterminated pattern requires a line-start tag.
Empty tool names get a "that was data, do not re-emit" error (`conversation_loop.py::_invalid_tool_name_error_content`).

### Primnox today

`tools/runtime.py::StreamFilter` already strips orphan closers, but only the ones derived from `_CLOSE` (`</tool>`, `</plan>`, `</name>`, DSML).
Two gaps:

1. `<tool_call>` / `</tool_call>` / `<tool_calls>` / `<function_call>` are not in `_CLOSE`. `_CLOSE["<tool"] = "</tool>"` is a PREFIX opener, so
   `<tool_call>{...}` opens a block that waits for `</tool>`, which `</tool_call>` never contains, so the filter swallows the rest of the reply.
   The tail of the reply surfaces at `flush()` as the stray text.
2. `claude_code_bridge.py::_parse_calls` removes matched `<tool_call>...</tool_call>` only when parsing succeeded (`if calls`), and its `TOOL_CALL_RE`
   leaves an orphan `</tool_call>` behind when the model closes twice. When `tools` is absent the bridge returns raw text untouched.

### Port

- `StreamFilter.__init__`: add `self._CLOSE["<tool_call>"] = "</tool_call>"`, `"<tool_calls>"`, `"<function_call>"`, `"<function_calls>"`, `"<tool_result>"`,
  and make the generic `<tool` opener require a following space or `>` so it cannot grab `<tool_call`. Add to `_BARE_CLOSERS` automatically (it derives from `_CLOSE`).
- Add a final pass in `scheduler.py` just before `turns.complete`: `re.sub(r"</?(?:tool_calls?|function_calls?|tool_result)\b[^>]*>\s*", "", final)`
  (H's patterns). If `final` becomes empty, the existing `empty_reply` path already applies.
- `claude_code_bridge.py::_parse_calls`: always run `rest = TOOL_CALL_RE.sub("", text)` then strip orphan `</?tool_call>` tags, even when `calls` is empty,
  and parse BOTH `<tool_call>{name, arguments}` and the OpenAI-shaped `{id,type,function}` JSON (H's `TOOL_CALL_JSON_RE`). Optionally ALSO accept
  Primnox `<tool name="...">` so Claude can follow Primnox's own grammar.
- Add a test: reply `"</tool_call>"` alone gives empty visible text; `"Done.</tool_call>"` gives `"Done."`.

---

## 5. Computer use / browser (items asked: 3; bug e)

Hermes does not hand-roll the desktop layer. `tools/computer_use/` (`tool.py`, `schema.py`, `cua_backend*.py`) wraps the same `cua-driver` Primnox
already uses (MCP `cua-driver` here), and the browser is `tools/browser_use_cli.py::browser_exec` (CDP via browser-harness). The harness-level ideas
worth copying are all in `tools/computer_use/tool.py`:

1. Per-result semantic `verdict` (precedence order, advisory, never licenses repeating confirmed input):

```python
def _classify_action_result(res):
    if res.effect == "confirmed" or res.verified is True:      return {"decision": "done"}
    if res.effect == "unverifiable": return {"decision": "verify_fresh_state", "hint": "Input was delivered but not confirmed. Re-capture and check the result BEFORE any retry"}
    if res.effect == "suspected_noop" or not res.ok or res.code is not None:
        return {"decision": "escalate", "recommended": ..., "hint": "... Climb one rung: 'px' -> coordinate; 'foreground' -> delivery_mode='foreground'"}
    return {"decision": "verify_fresh_state", "hint": "Transport succeeded but the effect is unproven."}
```

   The last line is exactly bug (e): "transport success is not proof of effect". Bare success is never reported as `done`.
2. Sticky-target guard: input goes to the target of the last capture/focus, and a mismatching `app=` is refused rather than typed into the wrong window.

```python
if spec.input and requested_app and (mismatch := _input_target_mismatch(backend, requested_app)) is not None:
    return json.dumps({"ok": False, "code": "input_target_mismatch", "error": f"... Call capture(app=...) or focus_app first, then retry."})
```

3. Background-first delivery ladder (`delivery_mode` background default, `foreground` is a separate approval; `bring_to_front` is a separate tool and scope).
   A zero-char `type` result escalates to `set_value` (writes via the accessibility API, bypassing synthetic-key filtering). Descriptions say "never repeat confirmed input".
4. `capture_after=true` on any action returns a follow-up capture in the same call (saves a round-trip for verification).
5. Screenshot dedup (see section 3).
6. A single consolidated tool with an `action` enum, `element` index preferred over coordinates, schema byte-frozen for prompt-cache stability. Unknown actions are
   NOT aliased but get a "did you mean" suggestion (`_ACTION_SUGGESTIONS`).

Tab switching: Hermes has no tab logic of its own; browser tab handling is inside browser-harness/CDP, so there is nothing to lift for the Firefox-tab case.

### Primnox today

`tools/computer.py` (2306 lines), `computer/actions.py`, `computer/cua.py`, `computer/operations.py`, `computer/waiting.py` (not re-read in depth: the user
says (e) is already being fixed). Whatever result shape `click_element` returns, port Hermes's contract: three states, never plain success.

### Port

- Give every input-tool result a `verdict` field in the same three-state shape and have `scheduler._SCREEN_ACTIONS` set `acted_on_screen` only when
  verdict is `done` (that flag backs `_unbacked_claim`, so an unverified click stops being believed as a done action).
- Background click on a Firefox tab: classify as `unverifiable` unless a post-action read shows a changed tree or title; message "Input was delivered but
  not confirmed. Re-capture before retrying." Escalation recommendation: foreground delivery, same approval model Primnox already has.
- Add the sticky-target guard to `click_element` / `type_into` / `press_keys` if they accept a window/app argument.
- Add `capture_after` (or an always-on cheap post-state hash) to cut the redundant `read_window` round-trips behind (d).

---

## 6. System prompt and tool descriptions (items asked: 4)

Hermes conventions worth copying, with sources:

- `agent/prompt_builder.py::TOOL_USE_ENFORCEMENT_GUIDANCE`: "Every response should either (a) contain tool calls that make progress, or (b) deliver a final result.
  Responses that only describe intentions without acting are not acceptable." Injected only for model families that need it (`TOOL_USE_ENFORCEMENT_MODELS`: gpt,
  codex, gemini, gemma, grok, glm, qwen, deepseek, muse). Claude is excluded because it does not show the failure. Measured with ablations (see the comment next to `nemotron`).
- `PARALLEL_TOOL_CALL_GUIDANCE`: batch independent calls; "Only serialize calls when a later call genuinely depends on an earlier call's result."
  This is the model-facing counterpart of `_plan_tool_batch_segments`. For Primnox (one call per step) the equivalent rule is the opposite: tell the model to emit ONE call, or
  an `ask_user` alone.
- `<missing_context>`, `<verification>`, `<external_state_verification>` blocks: verify by reading back; "a successful tool call is not a successful task". Matches (e) and
  `_unbacked_claim`.
- Per-tool conditional guidance: `_EXECUTION_GUIDANCE_LINE_TOOLS` drops a guidance line when none of the tools it names exist in the session. Primnox's
  `tools/runtime.py` prompt could do the same per focus set (it already narrows by `focus="desktop"`).
- Tool descriptions state the next step: results carry a `verdict` with a hint; errors say what to do ("Call capture(app=...) or focus_app first, then retry").
  `_invalid_tool_name_error_content` lists valid names only when the name is non-empty.
- Anti-prime: a tool call echoed inside tool output or file content is "data, do not re-emit it as a tool call". Worth adding to Primnox's prompt for the `read_page`/`read_workspace` family.

---

## 7. Provider abstraction and silent model switching (items asked: 5; bug f)

### Hermes

Fallback is OPT-IN and VISIBLE. `agent/agent_init_fallback.py::_init_fallback_chain` builds `agent._fallback_chain` only from configured
`fallback_model` / `fallback_providers`; empty config means no fallback. On activation `agent/chat_completion_helpers.py::try_activate_fallback` buffers a
user-visible notice:

```python
notice = (f"⚠️ Model fallback: {old_model} via {old_provider} unavailable "
          f"({_fallback_reason_text(reason)}); using {fb_model} via {fb_provider}.")
```

It is turn-scoped: `agent_runtime_helpers.py::restore_primary_runtime` puts the primary back at the start of the next turn. `agent/fallback_cooldown.py` arms a rate-limit
cooldown with exponential backoff (60 s up to 4 h) and has an opt-in `fallback.min_switch_reset_seconds` to prefer waiting over switching when the primary resets soon.
`agent/error_classifier.py` (1741 lines) classifies failures into `FailoverReason` so only the right ones switch.

### Primnox today

`models/gateway.py::stream_completion` + `models/routing.py::chain` + `failures.should_failover`. Failover is ON by default (`models.failover_attempts` = 3,
`settings/tunables.py:373`), UNKNOWN failures fail over ("trying one more provider is the cheaper mistake", `failures.py::_decide`), and the chain includes ranked
`fallback_candidates(allow_cloud=...)`. The only trace is `_routing_log.warning` and `totals["model_profile"]`; nothing is shown to the user. The user's
`model_profile` override is honoured, but "override then ranked fallbacks" (`routing.chain(override_profile=...)`) still switches silently. Also the failover is per step, so step 5
can run on a different model than step 4 of the same turn, with a different tool grammar.

Good existing design (keep): failover commits on the first token; scrubbing is done once per chain; circuit breaker health.

### Port

- Surface it: after `_stream_once`, if `len(route) > 1` (already computed there) emit a `turn.notice` / `turns.add_notice(turn_id, "model_fallback", "Model fallback: X failed (reason); answered by Y.")`.
  The data is all in `route`; this is a few lines at `scheduler.py` next to the existing `_routing_log.warning` block (~line 625-640 in `_stream_once`).
- Pin per turn: once a turn has started on candidate A, later steps should try A first (pass `override_profile=route[-1]["provider"]` for step >= 1 unless A is circuit-open). That mirrors
  H's "primary restored next turn" and avoids a mid-loop model change.
- Default policy: for UNKNOWN failures, do not fail over when `override_profile` is set (the user chose that model); make `allow_cross_provider` opt-in per profile. Keep 429/5xx/network failover but announce it.
- Optional: port the "wait if the reset is soon" rule (`switch_deferred_by_reset`), because a rate-limit that clears in 10 s is cheaper to wait out than a model change.

---

## 8. Clarifying questions tooling (items asked: 6)

See section 2. Extra Hermes details Primnox could take:

- Up to 5 INDEPENDENT questions in one call, each with up to 4 choices, `multi_select`, open-ended allowed, and the first choice marked "(Recommended)" by the UI
  (`mark_recommended`). Primnox's `ask_user` is one question with 2-4 forced options plus "None of these". Keep P's "must name real alternatives" rule; add an optional free-text escape and a recommended-first convention.
- Structured result `{responses:[{question, status: answered|skipped|unanswered, user_response}], outcome: submitted|cancelled|timed_out|undelivered, notice}`. The
  `outcome` field gives the scheduler a clean signal: anything other than `submitted` must block dependent actions (this is the machine-checkable version of the fix in section 2).
- Hermes explicitly says "prefer deciding low-stakes questions yourself" and "not for dangerous-command confirmation" (a separate approval gate handles that). P has `permissions.broker` for approvals already; keep the two paths separate.

---

## Test plan for the ports

1. Unit: `parse_calls` order across mixed forms; `ask_user` plus `click_element` in one reply runs only the question and reports the skip.
2. Unit: `StreamFilter` with `<tool_call>{...}</tool_call>`, stray `</tool_call>`, split across chunks; bridge `_parse_calls` with an orphan closer.
3. Scheduler: scripted model with step1 "Done." + tool call, step2 "Done." gives final "Done." once.
4. Scheduler: 4 identical `read_window` calls with identical results gives notice at the 3rd, stop at the 5th; a changed result resets the streak.
5. Gateway: primary fails, fallback answers, a `model_fallback` notice is recorded and step 2 stays on the fallback; with `override_profile` set, UNKNOWN failure does not switch.
6. Computer: click result with no observed change reports `verify_fresh_state`, not success; `acted_on_screen` stays False.
