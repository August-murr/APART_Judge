#!/usr/bin/env python3
"""Base judge: accuracy against cost, one point per run. Writes a self-contained HTML page.

    python3 analysis/base_judge.py runs/base-haiku-5-5 runs/base-sonnet-5-5 runs/base-opus-5-5 \
        --out runs/base-judge.html

Each run folder is an evaluator output (metrics.json, cost.json, run.json). x = API-equivalent
dollars per submission (log scale), y = winner AUC on that run's bundle with its bootstrap 95% CI.
Reference lines: chance (0.5) and picking from titles alone (0.67, memprobe/).
"""
import argparse
import html
import json
import math
from pathlib import Path

TITLE_FLOOR = 0.67


def load(run):
    run = Path(run)
    m = json.loads((run / "metrics.json").read_text())
    c = json.loads((run / "cost.json").read_text())
    r = json.loads((run / "run.json").read_text())
    model = (r.get("env") or {}).get("JUDGE_MODEL", "default")
    return {
        "run": run.name,
        "label": model.replace("claude-", "").replace("-5-5", " 5.5").replace("-", " ").title(),
        "bundle": Path(r.get("bundle", "")).name,
        "auc": m.get("auc"), "lo": (m.get("auc_ci95") or [None, None])[0], "hi": (m.get("auc_ci95") or [None, None])[1],
        "pct": m.get("winner_percentile"), "hits": m.get("hits_at_k"), "exp_hits": m.get("expected_hits"),
        "sprints": m.get("sprints"), "n": m.get("submissions"), "complete": m.get("complete"),
        "failed": len(m.get("failed") or []),
        "usd": c.get("usd_per_submission"), "total": c.get("total_usd"),
        "secs": c.get("judge_seconds_mean"),
        "plan": [(c.get("plan_usage_first") or {}), (c.get("plan_usage_last") or {})],
    }


def fmt_usd(x):
    return "–" if x is None else (f"${x:.4f}" if x < 0.01 else f"${x:.3f}" if x < 1 else f"${x:.2f}")


def fmt(x, d=2):
    return "–" if x is None else f"{x:.{d}f}"


def svg(points):
    W, H, L, R, T, B = 720, 420, 64, 120, 24, 52
    pw, ph = W - L - R, H - T - B
    xs = [p["usd"] for p in points if p["usd"]]
    lo_x = 10 ** math.floor(math.log10(min(xs + [0.01])))
    hi_x = 10 ** math.ceil(math.log10(max(xs + [0.1])))
    y0, y1 = 0.3, 1.0
    for p in points:
        if p["lo"] is not None:
            y0 = min(y0, math.floor(p["lo"] * 10) / 10)

    def X(v):
        return L + (math.log10(v) - math.log10(lo_x)) / (math.log10(hi_x) - math.log10(lo_x)) * pw

    def Y(v):
        return T + (y1 - v) / (y1 - y0) * ph

    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-labelledby="ctitle" class="chart">'
           '<title id="ctitle">Winner AUC against judge cost per submission</title>']
    # grid and axes
    for k in range(int(round(y0 * 10)), 11):
        v = k / 10
        out.append(f'<line class="grid" x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}"/>'
                   f'<text class="tick" x="{L - 8}" y="{Y(v) + 4:.1f}" text-anchor="end">{v:.1f}</text>')
    d = lo_x
    while d <= hi_x * 1.0001:
        out.append(f'<line class="grid" x1="{X(d):.1f}" x2="{X(d):.1f}" y1="{T}" y2="{T + ph}"/>'
                   f'<text class="tick" x="{X(d):.1f}" y="{T + ph + 18}" text-anchor="middle">{fmt_usd(d)}</text>')
        d *= 10
    out.append(f'<line class="axis" x1="{L}" x2="{L + pw}" y1="{T + ph}" y2="{T + ph}"/>')
    out.append(f'<text class="axlabel" x="{L + pw / 2}" y="{H - 10}" text-anchor="middle">'
               'Judge cost per submission (API-equivalent dollars, log scale)</text>')
    out.append(f'<text class="axlabel" transform="translate(16 {T + ph / 2}) rotate(-90)" text-anchor="middle">'
               'Winner AUC</text>')
    # reference lines, labelled at the right edge
    for v, name in ((TITLE_FLOOR, "titles alone"), (0.5, "chance")):
        if y0 <= v <= y1:
            out.append(f'<line class="ref" x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}"/>'
                       f'<text class="reflabel" x="{L + pw + 6}" y="{Y(v) + 4:.1f}">{name} {v:.2f}</text>')
    # points: CI whisker, dot, direct label, generous hit target
    obstacles = []  # boxes (x0, y0, x1, y1) taken by dots, whiskers and placed labels
    for p in points:
        if p["auc"] is not None and p["usd"]:
            x, y = X(p["usd"]), Y(p["auc"])
            obstacles.append((x - 7, y - 7, x + 7, y + 7))
            if p["lo"] is not None:
                obstacles.append((x - 6, Y(p["hi"]), x + 6, Y(p["lo"])))

    def place(x, y, text):
        w, h = 7.2 * len(text), 14
        cands = [(x + 10, y - 6), (x + 10, y + 18), (x - 10 - w, y - 6), (x - 10 - w, y + 18),
                 (x - w / 2, y - 22), (x - w / 2, y + 30)]
        for cx, cy in cands:
            box = (cx, cy - h + 3, cx + w, cy + 3)
            inside = L <= box[0] and box[2] <= L + pw + R - 4 and T <= box[1] and box[3] <= T + ph
            clear = all(box[2] < o[0] or o[2] < box[0] or box[3] < o[1] or o[3] < box[1] for o in obstacles)
            if inside and clear:
                obstacles.append(box)
                return cx, cy
        return cands[0]

    for i, p in enumerate(points):
        if p["auc"] is None or not p["usd"]:
            continue
        x, y = X(p["usd"]), Y(p["auc"])
        tip = html.escape(f'{p["label"]}|AUC {fmt(p["auc"])} (95% CI {fmt(p["lo"])}–{fmt(p["hi"])})|'
                          f'{fmt_usd(p["usd"])} per submission, {fmt(p["secs"], 0)} s|'
                          f'{p["n"]} submissions in {p["sprints"]} sprints ({p["bundle"]})')
        if p["lo"] is not None:
            out.append(f'<line class="ci" x1="{x:.1f}" x2="{x:.1f}" y1="{Y(p["hi"]):.1f}" y2="{Y(p["lo"]):.1f}"/>')
            for v in (p["lo"], p["hi"]):
                out.append(f'<line class="ci" x1="{x - 5:.1f}" x2="{x + 5:.1f}" y1="{Y(v):.1f}" y2="{Y(v):.1f}"/>')
        out.append(f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="5"/>')
        lx, ly = place(x, y, f'{p["label"]} {fmt(p["auc"])}')
        out.append(f'<text class="ptlabel" x="{lx:.1f}" y="{ly:.1f}">{html.escape(p["label"])} '
                   f'<tspan class="ptval">{fmt(p["auc"])}</tspan></text>')
        out.append(f'<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="16" data-tip="{tip}"/>')
    out.append("</svg>")
    return "\n".join(out)


def table(points):
    rows = []
    for p in points:
        rows.append("<tr>" + "".join(f"<td>{c}</td>" for c in (
            html.escape(p["label"]), html.escape(p["bundle"]), f'{p["n"]} / {p["sprints"]}',
            f'{fmt(p["auc"])} [{fmt(p["lo"])}, {fmt(p["hi"])}]', fmt(p["pct"]),
            f'{p["hits"]} vs {fmt(p["exp_hits"], 1)}', fmt_usd(p["usd"]), fmt_usd(p["total"]), fmt(p["secs"], 0),
            f'{p["failed"]}' + ("" if p["complete"] else ", incomplete"))) + "</tr>")
    head = ("Judge", "Bundle", "Submissions / sprints", "Winner AUC [95% CI]", "Winners' mean percentile",
            "Winners in top k (vs random)", "$ / submission", "$ total", "s / submission", "Failed")
    return ("<table><thead><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join(rows) + "</tbody></table>")


CSS = """
:root{--bg:#ffffff;--ink:#191919;--ink2:#666666;--grid:#e6e6e6;--mark:#257de0;--ref:#999999}
@media (prefers-color-scheme:dark){:root{--bg:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#333333;--mark:#338ced;--ref:#777777}}
body{background:var(--bg);color:var(--ink);font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;margin:32px;max-width:980px}
h1{font-size:20px;margin:0 0 4px} p.sub{color:var(--ink2);margin:0 0 20px}
.chart{width:100%;max-width:760px;height:auto;display:block}
.grid{stroke:var(--grid);stroke-width:1} .axis{stroke:var(--ink2);stroke-width:1}
.tick,.reflabel{fill:var(--ink2);font-size:12px} .axlabel{fill:var(--ink2);font-size:12px}
.ref{stroke:var(--ref);stroke-width:1.5;stroke-dasharray:4 4}
.ci{stroke:var(--mark);stroke-width:2;stroke-linecap:round}
.dot{fill:var(--mark);stroke:var(--bg);stroke-width:2}
.ptlabel{fill:var(--ink);font-size:13px;font-weight:600} .ptval{fill:var(--ink2);font-weight:400}
.hit{fill:transparent;cursor:default}
#tip{position:fixed;pointer-events:none;background:var(--bg);color:var(--ink);border:1px solid var(--grid);
 border-radius:6px;padding:8px 10px;font-size:12px;box-shadow:0 2px 8px rgba(0,0,0,.15);display:none;max-width:320px}
#tip b{display:block;margin-bottom:2px}
table{border-collapse:collapse;margin-top:12px;font-size:13px} th,td{padding:6px 10px;border-bottom:1px solid var(--grid);text-align:left}
th{color:var(--ink2);font-weight:500} td:not(:first-child){font-variant-numeric:tabular-nums}
details{margin-top:24px} summary{cursor:pointer;color:var(--ink2)} .note{color:var(--ink2);font-size:13px;margin-top:20px}
"""

JS = """
const tip=document.getElementById('tip');
document.querySelectorAll('.hit').forEach(h=>{
 h.addEventListener('mousemove',e=>{const [t,...r]=h.dataset.tip.split('|');
  tip.innerHTML='<b>'+t+'</b>'+r.join('<br>');tip.style.display='block';
  tip.style.left=(e.clientX+14)+'px';tip.style.top=(e.clientY+14)+'px';});
 h.addEventListener('mouseleave',()=>tip.style.display='none');});
"""


def page(points):
    bundles = sorted({p["bundle"] for p in points})
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Base judge: accuracy and cost</title><style>{CSS}</style></head><body>
<h1>Base judge: accuracy and cost per model</h1>
<p class="sub">Each submission rated on its own; afterwards, within each sprint, how often a winner outscores a
non-winner (winner AUC, averaged over sprints). Bundle: {html.escape(", ".join(bundles))}. Whiskers: bootstrap 95% CI.</p>
{svg(points)}
<div id="tip"></div>
<details open><summary>Table</summary>{table(points)}</details>
<p class="note">Cost is tokens × API list price (cache writes and reads included), not what the subscription charges.
"Titles alone" is the AUC of picking winners from submission titles only (memprobe/), the floor a judge reading
the reports should beat.</p>
<script>{JS}</script></body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out", default="runs/base-judge.html")
    a = ap.parse_args()
    points = sorted((load(r) for r in a.runs), key=lambda p: p["usd"] or 0)
    Path(a.out).write_text(page(points))
    for p in points:
        print(f'{p["label"]:12s} AUC {fmt(p["auc"])} [{fmt(p["lo"])}, {fmt(p["hi"])}]  {fmt_usd(p["usd"])}/sub  '
              f'n={p["n"]} sprints={p["sprints"]} {p["bundle"]}')
    print("wrote", a.out)


if __name__ == "__main__":
    main()
