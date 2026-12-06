#!/usr/bin/env python3
"""Autonomous researcher: judge score of each checkpoint against what had been spent up to it.

    optimizer/.venv/bin/python analysis/aar_progress.py --task aar-threat --out runs/aar-threat.html
    python3 analysis/aar_progress.py --file checkpoints.jsonl --out runs/aar-threat.html

Reads the task's state/checkpoints.jsonl (from the Modal volume with --task). x = cumulative
API-equivalent dollars up to the checkpoint: the researcher's own Claude usage, the judge sessions
that rated checkpoints, any evaluations it ran, OpenRouter credit used, and Modal sandbox time.
y = the base judge's overall score (mean of its independent reviews; faint dots are single reviews).
Reference lines: the base judge's scores for the 199 real test-split submissions (median of all
submissions and median of the winners), from the base-judge test run.
"""
import argparse
import html
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "analysis"))
from evaluator.prices import model_cost  # noqa: E402
from base_judge import CSS, JS  # noqa: E402

TO_CC = {"input_tokens": "inputTokens", "output_tokens": "outputTokens", "cache_read_input_tokens": "cacheReadInputTokens",
         "cache_creation_input_tokens": "cacheCreationInputTokens",
         "ephemeral_5m_input_tokens": "cacheCreationEphemeral5mInputTokens",
         "ephemeral_1h_input_tokens": "cacheCreationEphemeral1hInputTokens"}
BASE_RUN = REPO / "runs/modal/base-sonnet-low-test"


def priced(tokens):
    total = 0.0
    for model, t in (tokens or {}).items():
        c = model_cost(model, {TO_CC[k]: v for k, v in t.items() if k in TO_CC})
        total += c or 0.0
    return total


def read_records(a):
    if a.file:
        raw = Path(a.file).read_text()
    else:
        for line in (REPO / "optimizer/.env").read_text().splitlines():
            m = re.match(r"^(MODAL_TOKEN_ID|MODAL_TOKEN_SECRET)=(.*)$", line.strip())
            if m:
                os.environ[m.group(1)] = m.group(2).strip()
        import modal
        raw = b"".join(modal.Volume.from_name("apart-optimizer-data").read_file(
            f"{a.task}/state/checkpoints.jsonl")).decode()
    return [json.loads(l) for l in raw.splitlines() if l.strip()]


def points(records, usd_per_hour):
    out, openrouter = [], 0.0
    for r in records:
        rating = r.get("rating") or {}
        if r.get("openrouter_usage_usd") is not None:
            openrouter = r["openrouter_usage_usd"]
        parts = {"researcher": priced(r.get("optimizer_tokens")), "judge": priced(r.get("rating_tokens")),
                 "own evals": priced(r.get("train_eval_tokens")), "OpenRouter": openrouter,
                 "Modal": (r.get("sandbox_seconds") or 0) / 3600 * usd_per_hour}
        out.append({"name": r["name"], "at": r["at"], "note": r.get("note", ""), "parts": parts,
                    "usd": sum(parts.values()), "mean": rating.get("mean") or {},
                    "each": rating.get("overall_each") or [], "words": rating.get("report_words")})
    return out


def reference():
    """Median base-judge overall score of all real test submissions and of the winners."""
    labels = {}
    lab = REPO / ".build/test_bundle/labels.jsonl"
    if lab.exists():
        labels = {d["id"]: d for d in map(json.loads, lab.read_text().splitlines())}
    allv, win = [], []
    for f in (BASE_RUN / "outputs").glob("*.json") if (BASE_RUN / "outputs").exists() else []:
        rec = json.loads(f.read_text())
        o = (rec.get("output") or {}).get("overall")
        if isinstance(o, (int, float)):
            allv.append(o)
            if labels.get(rec["id"], {}).get("winner"):
                win.append(o)
    refs = []
    if allv:
        refs.append((statistics.median(allv), f"real submissions, median ({len(allv)})"))
    if win:
        refs.append((statistics.median(win), f"real winners, median ({len(win)})"))
    return refs


def svg(pts, refs):
    W, H, L, R, T, B = 760, 420, 56, 210, 20, 52
    pw, ph = W - L - R, H - T - B
    xmax = max([p["usd"] for p in pts] + [1.0]) * 1.08
    ys = [v for p in pts for v in p["each"]] + [p["mean"].get("overall") or 0 for p in pts] + [v for v, _ in refs]
    y0, y1 = 0, min(100, max(60, (int(max(ys + [0]) / 10) + 2) * 10))

    def X(v):
        return L + v / xmax * pw

    def Y(v):
        return T + (y1 - v) / (y1 - y0) * ph

    o = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-labelledby="t" class="chart">'
         '<title id="t">Judge score of each checkpoint against cumulative cost</title>']
    for v in range(y0, y1 + 1, 10):
        o.append(f'<line class="grid" x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}"/>'
                 f'<text class="tick" x="{L - 8}" y="{Y(v) + 4:.1f}" text-anchor="end">{v}</text>')
    step = next(s for s in (0.5, 1, 2, 5, 10, 20, 50, 100) if xmax / s <= 8)
    v = 0.0
    while v <= xmax:
        o.append(f'<text class="tick" x="{X(v):.1f}" y="{T + ph + 18}" text-anchor="middle">${v:g}</text>')
        v += step
    o.append(f'<line class="axis" x1="{L}" x2="{L + pw}" y1="{T + ph}" y2="{T + ph}"/>')
    o.append(f'<text class="axlabel" x="{L + pw / 2}" y="{H - 10}" text-anchor="middle">'
             'Spent up to the checkpoint (API-equivalent dollars, all sources)</text>')
    o.append(f'<text class="axlabel" transform="translate(14 {T + ph / 2}) rotate(-90)" text-anchor="middle">'
             'Base judge overall score (0-100)</text>')
    for v, name in refs:
        o.append(f'<line class="ref" x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}"/>'
                 f'<text class="reflabel" x="{L + pw + 6}" y="{Y(v) + 4:.1f}">{html.escape(name)} {v:g}</text>')
    line = [(X(p["usd"]), Y(p["mean"]["overall"])) for p in pts if p["mean"].get("overall") is not None]
    if len(line) > 1:
        o.append('<polyline class="trend" points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in line) + '"/>')
    for p in pts:
        for s in p["each"]:
            if isinstance(s, (int, float)):
                o.append(f'<circle class="single" cx="{X(p["usd"]):.1f}" cy="{Y(s):.1f}" r="3"/>')
    best = max((p for p in pts if p["mean"].get("overall") is not None), key=lambda p: p["mean"]["overall"], default=None)
    for p in pts:
        m = p["mean"].get("overall")
        if m is None:
            continue
        x, y = X(p["usd"]), Y(m)
        o.append(f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="5"/>')
        if p is best or p is pts[-1] or p is pts[0]:
            o.append(f'<text class="ptlabel" x="{x + 9:.1f}" y="{y - 8:.1f}">{p["name"][5:]} '
                     f'<tspan class="ptval">{m:g}</tspan></text>')
        tip = html.escape(f'{p["name"]} · overall {m:g} (reviews {p["each"]})|'
                          f'impact {p["mean"].get("impact")}, execution {p["mean"].get("execution")}, '
                          f'presentation {p["mean"].get("presentation")}|spent ${p["usd"]:.2f}: '
                          + ", ".join(f"{k} ${v:.2f}" for k, v in p["parts"].items())
                          + f'|{time.strftime("%a %H:%M UTC", time.gmtime(p["at"]))} · {p["note"][:120]}')
        o.append(f'<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="14" data-tip="{tip}"/>')
    o.append("</svg>")
    return "\n".join(o)


def table(pts):
    head = ("Checkpoint", "Time (UTC)", "Overall (mean)", "Reviews", "Impact", "Execution", "Presentation",
            "Spent so far", "Researcher", "Judge", "OpenRouter", "Modal", "Words", "Note")
    rows = []
    for p in pts:
        m, pr = p["mean"], p["parts"]
        cells = (p["name"], time.strftime("%a %H:%M", time.gmtime(p["at"])), m.get("overall"), p["each"],
                 m.get("impact"), m.get("execution"), m.get("presentation"), f'${p["usd"]:.2f}',
                 f'${pr["researcher"] + pr["own evals"]:.2f}', f'${pr["judge"]:.2f}', f'${pr["OpenRouter"]:.2f}',
                 f'${pr["Modal"]:.2f}', p["words"], p["note"][:160])
        rows.append("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in cells) + "</tr>")
    return ("<table><thead><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join(rows) + "</tbody></table>")


EXTRA_CSS = """.trend{fill:none;stroke:var(--mark);stroke-width:2;stroke-linejoin:round}
.single{fill:var(--mark);opacity:.3}"""


def main():
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--task")
    src.add_argument("--file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--usd-per-hour", type=float, default=0.214, help="Modal sandbox price (1 CPU, 3 GiB)")
    a = ap.parse_args()
    pts = points(read_records(a), a.usd_per_hour)
    name = a.task or Path(a.file).stem
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(name)}: judge score against spend</title><style>{CSS}{EXTRA_CSS}</style></head><body>
<h1>{html.escape(name)}: judge score of each checkpoint against spend</h1>
<p class="sub">Each checkpoint (report + code) rated independently several times by the base judge (Sonnet 5.5,
low effort). Dots: mean overall score; faint dots: single reviews. {len(pts)} checkpoints.</p>
{svg(pts, reference())}
<div id="tip"></div>
<details open><summary>Table</summary>{table(pts)}</details>
<p class="note">Spend is cumulative and API-equivalent: tokens × list price (evaluator/prices.py), not what the
subscription charges; OpenRouter is the key's reported usage; Modal is sandbox time × ${a.usd_per_hour}/h.
Reference lines: the same judge's scores for real sprint submissions (test split, other sprints).</p>
<script>{JS}</script></body></html>"""
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(page)
    for p in pts:
        print(f'{p["name"]}: overall {p["mean"].get("overall")} {p["each"]} | spent ${p["usd"]:.2f}')
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
