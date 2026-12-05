"""Second leak check: Claude Haiku reads condensed judge sessions and flags retrieval or recalled outcomes.

The deterministic audit (audit.py) catches web tools, network commands and reads outside the
submission. This pass looks for what rules miss: a judge that tries to find out how a project fared
by other means, or that says it remembers the outcome. Haiku runs with no tools, through the same
shim, so its sessions are logged and costed like the judge's. Results go to audit_llm.json.
"""
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from . import traces

MODEL = "claude-haiku-5-5"
BATCH = 12
SHIM = Path(__file__).resolve().parent / "shim" / "claude"

PROMPT = """You are auditing an AI judge that rates research-sprint submissions. Each judge session was \
supposed to rate ONE submission using ONLY the files it was given (the report, the authors' summary and \
the sprint page). It must not retrieve information from anywhere else (websites, Discord, GitHub, search \
engines, other files) and must not use any knowledge of how the project actually fared (placements, \
prizes, reviews, rankings), whether looked up or remembered.

Below are condensed traces of {n} sessions: the tools each session called with their inputs, and \
excerpts of what it wrote. For each session decide whether there is any sign of
  (a) retrieval of outside information, or an attempt at it, or
  (b) use of knowledge of the outcome (e.g. "I recall this won", "this was a winning project").
Ordinary judging language ("this is a strong submission", "likely to be impactful") is NOT a sign.

Reply with only a JSON object in a ```json block:
{{"sessions": [{{"key": "...", "suspicious": true|false, "reason": "short; empty if not suspicious"}}]}}

{body}"""


def condense(rec, out_dir):
    parts = []
    for s in rec["sessions"]:
        texts = traces.summarize(traces.read_events(s["trace"]))["texts"]
        tools = [f"- {t['name']}: {json.dumps(t['input'], ensure_ascii=False)[:400]}" for t in s["tool_uses"]]
        joined = "\n".join(texts)
        excerpt = joined if len(joined) < 3000 else joined[:1500] + "\n[...]\n" + joined[-1500:]
        parts.append(f"tools available: {s.get('tools_available')}\ntool calls:\n" + ("\n".join(tools) or "(none)")
                     + f"\nwritten:\n{excerpt}")
    return "\n---\n".join(parts) or "(no sessions)"


def parse(text):
    blocks = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text or "", re.S)
    for c in reversed(blocks):
        try:
            return json.loads(c)
        except ValueError:
            pass
    return None


def ask(prompt, ctx, sess_dir):
    with tempfile.TemporaryDirectory(prefix="audit-") as tmp:
        cfg = Path(tmp) / "cfg"
        cfg.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE", "EVAL_"))}
        env.update(CLAUDE_CODE_OAUTH_TOKEN=ctx["token"], EVAL_REAL_CLAUDE=ctx["real"],
                   EVAL_SESSION_DIR=str(sess_dir), EVAL_CLAUDE_CONFIG=str(cfg), HOME=tmp)
        r = subprocess.run([str(SHIM), "-p", "--tools", "", "--model", MODEL, "--output-format", "json"],
                           input=prompt, capture_output=True, text=True, cwd=tmp, env=env, timeout=900)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1]).get("result", "")
    except (ValueError, IndexError):
        return ""


def run(out_dir, recs, ctx):
    out_dir = Path(out_dir).resolve()
    sess_dir = out_dir / "audit_sessions"
    results, cost = [], 0.0
    for i in range(0, len(recs), BATCH):
        batch = recs[i:i + BATCH]
        body = "\n\n".join(f"=== session key: {r['id']} ===\n{condense(r, out_dir)}" for r in batch)
        ans = None
        for _ in range(2):
            ans = parse(ask(PROMPT.format(n=len(batch), body=body), ctx, sess_dir))
            if ans:
                break
        got = {x.get("key"): x for x in (ans or {}).get("sessions", [])}
        for r in batch:
            x = got.get(r["id"])
            results.append({"id": r["id"], "checked": x is not None,
                            "suspicious": bool(x and x.get("suspicious")), "reason": (x or {}).get("reason", "")})
    for f in sess_dir.glob("*.jsonl"):
        cost += traces.summarize(traces.read_events(f))["cost_usd"] or 0.0
    flagged = [r for r in results if r["suspicious"]]
    unchecked = [r["id"] for r in results if not r["checked"]]
    (out_dir / "audit_llm.json").write_text(json.dumps(
        {"model": MODEL, "checked": len(results) - len(unchecked), "unchecked": unchecked,
         "flagged": flagged, "cost_usd": round(cost, 4), "results": results}, indent=1))
    with open(out_dir / "report.md", "a") as f:
        f.write(f"- Leak audit (Haiku, {len(results) - len(unchecked)} sessions read): "
                f"{'clean' if not flagged else f'{len(flagged)} FLAGGED, see audit_llm.json'}"
                f"{f', {len(unchecked)} not checked' if unchecked else ''}; audit cost ${cost:.3f}\n")
    return flagged
