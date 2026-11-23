"""Code sessions: Primnox working in a project folder, the way Claude Code
works inside the Claude app.

A code session is an ordinary conversation plus one row in `code_sessions`
naming the folder. The folder is the boundary: the code_* tools (tools.py)
resolve every path against it and refuse anything outside, after symlinks and
junctions. Everything else, memory, model routing, approvals, the event stream,
is the conversation machinery the chat already uses.
"""
