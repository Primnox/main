"""Move MarkdownMessage's inline `components={{...}}` into a useMemo, verbatim."""
from pathlib import Path

p = Path(r"C:\project\frontend\src\app\MarkdownMessage.tsx")
s = p.read_text(encoding="utf-8")

start_marker = "        components={{\n"
start = s.index(start_marker)
# The object closes at the first "        }}\n      >" after it.
end_marker = "        }}\n      >"
end = s.index(end_marker, start)
body = s[start + len(start_marker):end]          # the object's entries, verbatim

# Re-indent the entries by -4 (they sat at 10 spaces inside JSX; they go to 6
# inside `useMemo(() => ({ ... }))` at 4).
lines = body.split("\n")
reindented = "\n".join(l[4:] if l.startswith("    ") else l for l in lines)

memo = (
    "  /* Built once per (styles, streaming, turnId). Inline, every render made new\n"
    "     component types, so react-markdown remounted each custom renderer on every\n"
    "     re-render of the chat. A DiagramBlock was rebuilt ~9 times a second while\n"
    "     idle, reset to \"Drawing…\" each time, and never finished: measured\n"
    "     2026-11-23 on a passport flowchart that mermaid draws in 130 ms. */\n"
    "  const components = useMemo<Components>(() => ({\n"
    + reindented +
    "  }), [styles, streaming, turnId]); // eslint-disable-line react-hooks/exhaustive-deps\n\n"
)

s = s[:start] + "        components={components}\n      >" + s[end + len(end_marker):]
anchor = "  return (\n    <div className={styles.root} ref={rootRef} dir=\"auto\">"
assert s.count(anchor) == 1, s.count(anchor)
s = s.replace(anchor, memo + anchor, 1)
p.write_text(s, encoding="utf-8", newline="")
print("moved", len(lines), "lines into useMemo")
