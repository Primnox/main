---
title: Hooks
lead: Run your own program at set moments, so a rule is kept every time and not only when the model remembers it.
---
A hook is a command, a web address or a question you write. Primnox runs it when something happens, hands it the details, and does what it says.

```json title=".primnox/settings.json"
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [{ "type": "command", "command": "npx prettier --write ." }]
      }
    ]
  }
}
```

Hooks go in the same files as [permission rules](code-permissions.html#rules-for-a-project), in the format Claude Code uses.

:::warning
A hook runs on your computer as you. One that comes with a project does nothing until you approve it in `/hooks`, and waits again if its text changes.
:::

## When they run

| Event | When | What it can do |
|---|---|---|
| `SessionStart` | A session begins | Add to what Primnox knows |
| `UserPromptSubmit` | Before your message is read | Add to it, or refuse it |
| `PreToolUse` | Before a tool runs | Stop it, allow it, or make it ask |
| `PostToolUse` | After a tool worked | Add a note for the model |
| `PostToolUseFailure` | After a tool failed | Add a note for the model |
| `SubagentStart` | Before a helper begins | Add to its task, or stop it |
| `SubagentStop` | A helper is done | Told only |
| `Notification` | Primnox is waiting for your answer | Told only |
| `DirectoryAdded` | Another folder was added with `/add-dir` | Told only |
| `Stop` | Before Primnox finishes | Send it back to work, twice at most |
| `StopFailure` | A reply failed | Told only |
| `SessionEnd` | A session is archived or deleted | Told only |

`matcher` picks the tools for the tool events, and the kind of helper for the helper events. It is a pattern: `Edit|Write`, `mcp__.*`. Leave it out for all of them.

## What a hook is given

JSON, on its standard input:

```json
{
  "hook_event_name": "PreToolUse",
  "session_id": "conv_…",
  "cwd": "C:\\work\\shop",
  "tool_name": "code_run",
  "tool_input": { "command": "git push" }
}
```

Other events add `prompt`, `tool_response`, `agent_type`, `message`, `error` or `reason`. The project's folder is in `PRIMNOX_PROJECT_DIR`.

## What it answers

The exit code decides:

| Exit code | What happens |
|---|---|
| `0` | Carry on. Anything it printed is added to what the model reads. |
| `2` | Stop. What it wrote to standard error is the reason the model gets. |
| Anything else | Carry on, and show you that the hook failed. |

Or print JSON for more say:

```json
{
  "hookSpecificOutput": {
    "permissionDecision": "ask",
    "permissionDecisionReason": "This touches production."
  }
}
```

`permissionDecision` is `allow`, `deny` or `ask`.

A hook has 30 seconds, or what you set as `timeout`, up to 300. If it runs over, it is stopped and Primnox goes on.

## Other kinds

| `type` | What happens | Needs |
|---|---|---|
| `command` | Runs on your computer | `command` |
| `http` | The event is sent to an address, and its JSON answer means what a command's would | `url` |
| `prompt` | The session's model says yes or no | `prompt` |

An `http` hook can send `headers`. A `$NAME` in one is filled from your environment only if you list it in `allowedEnvVars`.

Any hook can also have:

- **`if`**: a permission rule, such as `Bash(git push:*)`, so it runs only for that.
- **`async`**: for a command, carry on without waiting. With `asyncRewake`, exit code `2` later sends the session back to work.
- **`"onFailure": "block"`**: stop when the hook itself couldn't run. Without it, Primnox carries on and tells you.

`/doctor` names any hook that can never run, and why.

## Examples

**Ask a question before a push**

```json
{ "hooks": { "PreToolUse": [{ "matcher": "Bash", "hooks": [{ "type": "prompt", "if": "Bash(git push:*)", "prompt": "Allow only a push to a branch that isn't main." }] }] } }
```

**Don't finish while the types are broken**

```json
{ "hooks": { "Stop": [{ "hooks": [{ "type": "command", "command": "npx tsc --noEmit || exit 2", "timeout": 120 }] }] } }
```

**Give every session today's branch and changes**

```json
{ "hooks": { "SessionStart": [{ "hooks": [{ "type": "command", "command": "git status -sb" }] }] } }
```
