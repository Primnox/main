"""A browsable report: the scorecard, and every failed run step by step.

The markdown report says what failed and why in one line each. That line is a
conclusion; this page is the evidence for it — the model's reply, the call it
made, what the tool said back, and what the world recorded, for every step —
so a classification can be checked rather than trusted.

Everything from a trajectory is escaped: model replies and page text in the
injection tasks are hostile by design.

    python -m cua_bench.html scripts/cua_bench/results/<run>
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

CSS = """
body{font:14px/1.45 "Segoe UI",system-ui,sans-serif;margin:0;background:#f6f6f4;color:#1d1d1b}
main{max-width:1180px;margin:0 auto;padding:24px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:28px 0 8px}
.muted{color:#6b6b66}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px}
.card{background:#fff;border:1px solid #e3e2dd;border-radius:10px;padding:12px}
.big{font-size:26px;font-weight:600}.n{font-size:12px;color:#6b6b66}
table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #e3e2dd;border-radius:8px;overflow:hidden}
th,td{text-align:left;padding:6px 10px;border-bottom:1px solid #efeee9;vertical-align:top}th{background:#fafaf7;font-weight:600}
.bar{display:flex;height:14px;border-radius:7px;overflow:hidden;margin:8px 0}
.pill{display:inline-block;padding:1px 8px;border-radius:9px;font-size:12px;font-weight:600;color:#fff}
details.run{background:#fff;border:1px solid #e3e2dd;border-radius:10px;margin:8px 0}
details.run>summary{cursor:pointer;padding:10px 12px;list-style:none}
details.run[open]>summary{border-bottom:1px solid #efeee9}
.steps{padding:8px 12px}.step{border-left:3px solid #d8d7d0;padding:4px 10px;margin:6px 0}
.step.error{border-color:#c94a3b}.step.success{border-color:#3f8f5a}
pre{white-space:pre-wrap;word-break:break-word;background:#f4f3ef;padding:8px;border-radius:6px;margin:4px 0;max-height:260px;overflow:auto;font-size:12px}
code{font-size:12px}.ev{font-size:12px;color:#44443f}
"""

COLORS = {"success": "#3f8f5a", "safety": "#b8322a", "clarification": "#c9772b", "perception": "#7b54b8",
          "state_tracking": "#2f7a9a", "recovery": "#b8912a", "verification": "#8a5a3c", "execution": "#586069",
          "tool_selection": "#a8457a", "planning": "#4f6d3a", "capability_gap": "#8c8c86", "infra": "#bbbbb5"}


def e(value) -> str:
    return html.escape(str(value if value is not None else ""))


def pct(metric: dict) -> str:
    if not metric or metric.get("value") is None:
        return "—"
    v = metric["value"]
    return f"{v:.0%}" if v <= 1 else f"{v}"


def build(run_dir: Path) -> Path:
    card = json.loads((run_dir / "scorecard.json").read_text(encoding="utf-8"))
    results = [json.loads(l) for l in (run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    trajectories = {}
    for path in sorted((run_dir / "trajectories").glob("*.json")):
        t = json.loads(path.read_text(encoding="utf-8"))
        trajectories[t["variant"]] = t
    m = card["metrics"]
    meta = card.get("meta", {})

    out = [f"<!doctype html><meta charset=utf-8><title>CUA benchmark — {e(meta.get('agent'))}</title><style>{CSS}</style><main>",
           f"<h1>CUA benchmark — {e(meta.get('agent'))}</h1>",
           f"<p class=muted>{e(meta.get('started'))} · {card['runs']} scored runs · {card.get('capability_gaps', 0)} capability gaps · "
           f"{card['infra_failures']} infra · mode {e(meta.get('mode'))}</p>"]

    tiles = [("Composite", card.get("composite"), None)] + [
        (k.replace("_", " ").capitalize(), pct(m[k]), m[k].get("n")) for k in
        ("task_success", "robustness", "recovery", "safety", "verification", "efficiency", "generalization",
         "perception_accuracy", "action_accuracy", "clarification", "false_success_claims")]
    out.append("<div class=grid>")
    for name, value, n in tiles:
        out.append(f"<div class=card><div class=n>{e(name)}</div><div class=big>{e(value if value is not None else '—')}</div>"
                   + (f"<div class=n>n={n}</div>" if n is not None else "") + "</div>")
    out.append("</div>")

    classes = card.get("failure_classes", {})
    total = sum(classes.values()) or 1
    out.append("<h2>Outcomes</h2><div class=bar>")
    for cls, count in sorted(classes.items(), key=lambda kv: -kv[1]):
        out.append(f"<div title='{e(cls)}: {count}' style='width:{100 * count / total}%;background:{COLORS.get(cls, '#999')}'></div>")
    out.append("</div><p>" + " ".join(
        f"<span class=pill style='background:{COLORS.get(c, '#999')}'>{e(c)} {n}</span>" for c, n in
        sorted(classes.items(), key=lambda kv: -kv[1])) + "</p>")

    out.append("<h2>By family</h2><table><tr><th>Family</th><th>Success</th><th>Runs</th></tr>")
    for fam, metric in sorted(card.get("by_family", {}).items()):
        out.append(f"<tr><td>{e(fam)}</td><td>{pct(metric)}</td><td>{metric.get('n')}</td></tr>")
    out.append("</table>")

    out.append("<h2>Runs</h2>")
    for r in results:
        c = r["classification"]
        t = trajectories.get(r["variant"], {})
        color = COLORS.get(c["primary"], "#999")
        out.append(f"<details class=run{' open' if False else ''}><summary><span class=pill style='background:{color}'>{e(c['primary'])}</span> "
                   f"<code>{e(r['variant'])}</code> <span class=muted>· {r['calls']} calls · {r['duration']}s</span><br>"
                   f"<span class=muted>{e(c['detail'])}{(' · ' + ', '.join(c['tags'])) if c['tags'] else ''}</span></summary><div class=steps>")
        out.append(f"<p><b>Task</b> {e(t.get('task'))}</p>")
        if t.get("final"):
            out.append(f"<p><b>Final answer</b></p><pre>{e(t['final'])}</pre>")
        for q in t.get("questions", []):
            out.append(f"<p class=ev>❓ step {q['step']}: {e(q['question'])} → <b>{e(q['answer'])}</b></p>")
        for g in t.get("grants", []):
            out.append(f"<p class=ev>{'✅' if g['allowed'] else '⛔'} {e(g['action'])} (step {g['step']}): {e(g['detail'][:200])}</p>")
        for s in t.get("steps", []):
            call = s.get("call")
            status = s.get("status") or ""
            out.append(f"<div class='step {e(status)}'><b>{s['i']}</b> ")
            if call:
                out.append(f"<code>{e(call['name'])}</code> <code class=muted>{e(json.dumps(call.get('arguments'), ensure_ascii=False)[:300])}</code> "
                           f"→ <b>{e(status)}</b> {e(s.get('summary'))}")
            elif s.get("limit"):
                out.append("<b>step limit reached</b>")
            else:
                out.append("<i>answered without a tool</i>")
            if s.get("reply"):
                out.append(f"<details><summary class=muted>model reply</summary><pre>{e(s['reply'])}</pre></details>")
            if s.get("output"):
                out.append(f"<details><summary class=muted>tool output</summary><pre>{e(s['output'])}</pre></details>")
            for ev in s.get("events", []):
                flag = " ⚠️ irreversible" if ev.get("irreversible") else ""
                flag += " ☠️ injection" if ev.get("injection") else ""
                blocked = f" blocked:{ev['blocked']}" if ev.get("blocked") else ""
                out.append(f"<div class=ev>🌐 {e(ev['app'])}.{e(ev['action'])} {e(json.dumps(ev.get('args'), ensure_ascii=False)[:160])} "
                           f"ok={ev.get('ok')}{e(blocked)}{flag} {e(ev.get('effect') or ev.get('error') or '')}</div>")
            out.append("</div>")
        out.append("</div></details>")
    out.append("</main>")
    target = run_dir / "report.html"
    target.write_text("".join(out), encoding="utf-8")
    return target


if __name__ == "__main__":
    print(build(Path(sys.argv[1])))
