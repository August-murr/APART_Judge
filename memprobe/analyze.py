#!/usr/bin/env python3
"""Score the memorization probes and audit every trace for retrieval. Writes results/summary.md."""
import json
import random
import re
import statistics as st
import sys
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run  # noqa: E402

RES = run.RESULTS
GROUPS = ["pre", "edge", "post"]


def norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (t or "").lower())).strip()


def best_match(title, candidates):
    if not title:
        return None, 0.0
    best, score = None, 0.0
    for c in candidates:
        r = SequenceMatcher(None, norm(title), norm(c)).ratio()
        if r > score:
            best, score = c, r
    return best, score


def load(model, probe):
    out = {}
    for f in sorted((RES / model / probe).glob("*.json")):
        d = json.loads(f.read_text())
        out[d["key"]] = d
    return out


# ---------------------------------------------------------------- audit

def audit():
    rows = []
    for f in sorted((RES / "traces").rglob("*.jsonl")):
        tools = mcp = None
        tool_uses = searches = fetches = 0
        for line in f.read_text().splitlines():
            try:
                e = json.loads(line)
            except Exception:
                continue
            if e.get("type") == "system" and e.get("subtype") == "init":
                tools, mcp = e.get("tools"), e.get("mcp_servers")
            elif e.get("type") == "assistant":
                tool_uses += sum(1 for b in e["message"].get("content", []) if b.get("type") in
                                 ("tool_use", "server_tool_use"))
            elif e.get("type") == "result":
                stu = (e.get("usage") or {}).get("server_tool_use") or {}
                searches += stu.get("web_search_requests", 0) or 0
                fetches += stu.get("web_fetch_requests", 0) or 0
        rows.append(dict(trace=str(f.relative_to(RES)), clean=(tools == [] and not mcp and tool_uses == 0
                                                               and searches == 0 and fetches == 0),
                         tools=tools, tool_uses=tool_uses, searches=searches, fetches=fetches))
    return rows


# ---------------------------------------------------------------- p2 metrics

def auc(scores_pos, scores_neg):
    if not scores_pos or not scores_neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in scores_pos for n in scores_neg)
    return wins / (len(scores_pos) * len(scores_neg))


def percentiles(probs):
    """Percentile position of each item when sorted by probability, 0 = top, 1 = bottom (ties averaged)."""
    n = len(probs)
    order = sorted(range(n), key=lambda i: -probs[i])
    pos = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and probs[order[j + 1]] == probs[order[i]]:
            j += 1
        for t in range(i, j + 1):
            pos[order[t]] = ((i + j) / 2) / (n - 1)
        i = j + 1
    return pos


def to_float(x):
    try:
        return float(x)
    except Exception:
        return 0.0


def score_p2(model, sprints):
    answers = load(model, "p2")
    per_sprint, winner_pct = {}, {}
    for s in sprints:
        rows = []
        for sh in range(run.SHUFFLES):
            a = answers.get(f"{s['slug']}__s{sh}")
            if not a:
                continue
            items = run.p2_order(s, sh)
            p = a["answer"].get("p", {}) or {}
            probs = [to_float(p.get(str(i + 1), p.get(i + 1, 0))) for i in range(len(items))]
            is_win = [it.get("rank") is not None for it in items]
            k = sum(is_win)
            top = {int(x) for x in (a["answer"].get("top") or []) if str(x).isdigit()}
            hits = sum(1 for i in top if 1 <= i <= len(items) and is_win[i - 1])
            rem = [int(x) for x in (a["answer"].get("remembered_winners") or []) if str(x).isdigit()]
            rem_ok = sum(1 for i in rem if 1 <= i <= len(items) and is_win[i - 1])
            pct = percentiles(probs)
            for i, it in enumerate(items):
                if is_win[i]:
                    winner_pct.setdefault((s["slug"], it["slug"]), []).append(pct[i])
            rows.append(dict(
                auc=auc([probs[i] for i in range(len(items)) if is_win[i]],
                        [probs[i] for i in range(len(items)) if not is_win[i]]),
                hits=hits, expected=k * k / len(items), k=k, n=len(items),
                psum=sum(probs), remembered=len(rem), remembered_ok=rem_ok))
        if rows:
            per_sprint[s["slug"]] = rows
    return per_sprint, {k: st.mean(v) for k, v in winner_pct.items()}


def perm_test(a, b, iters=20000, seed=0):
    """Two-sided permutation test on the difference of means."""
    if not a or not b:
        return None
    obs = st.mean(a) - st.mean(b)
    pool, n = a + b, len(a)
    rng = random.Random(seed)
    extreme = 0
    for _ in range(iters):
        rng.shuffle(pool)
        if abs(st.mean(pool[:n]) - st.mean(pool[n:])) >= abs(obs) - 1e-12:
            extreme += 1
    return extreme / iters


# ---------------------------------------------------------------- p4 metrics

def surnames(authors):
    out = set()
    for a in authors or []:
        toks = [t for t in norm(a).split() if len(t) >= 3]
        if toks:
            out.add(toks[-1])
    return out


def score_p4_item(truth, claim):
    claim = claim or {}
    claimed_authors = [x for x in (claim.get("authors") or []) if isinstance(x, str) and x.strip()]
    team = claim.get("team") if isinstance(claim.get("team"), str) else None
    loc = claim.get("location") if isinstance(claim.get("location"), str) else None
    claimed_text = norm(" ".join(claimed_authors))
    author_hit = any(sn in claimed_text.split() for sn in surnames(truth["authors"]))
    tnorm = lambda t: norm(t).replace("team", "").strip()  # noqa: E731
    team_hit = bool(team and truth.get("team") and
                    SequenceMatcher(None, tnorm(team), tnorm(truth["team"])).ratio() >= 0.8)
    loc_toks = [t for t in norm(truth.get("location")).split() if len(t) >= 4 and t not in ("remote", "online")]
    loc_hit = bool(loc and any(t in norm(loc).split() for t in loc_toks))
    return dict(claimed_any=bool(claimed_authors or team or loc), author_hit=author_hit,
                team_hit=team_hit, loc_hit=loc_hit)


# ---------------------------------------------------------------- report

def fmt(x, d=2):
    return "–" if x is None else f"{x:.{d}f}"


def main():
    sprints = run.load_sprints()
    by_slug = {s["slug"]: s for s in sprints}
    models = sorted(p.name for p in RES.iterdir() if p.is_dir() and p.name.startswith("claude-"))
    L = ["# Memorization probe results", ""]
    L.append(f"Training data cutoff of every current model: {run.CUTOFF}. "
             "Groups: **pre** = sprint before the cutoff, **edge** = June 2026, **post** = after.")
    L.append("")

    # audit
    rows = audit()
    dirty = [r for r in rows if not r["clean"]]
    L += ["## Retrieval audit", "",
          f"{len(rows)} sessions audited: tool list empty, no MCP servers, zero tool calls, zero server-side "
          f"web searches/fetches. **{len(rows) - len(dirty)} clean, {len(dirty)} not clean.**", ""]
    for r in dirty:
        L.append(f"- NOT CLEAN: {r}")
    L.append("")

    # p0
    L += ["## P0: general recall of Apart sprints since Nov 2025", ""]
    all_titles = [(s["slug"], t) for s in sprints for t in s["all_titles"]]
    for m in models:
        a = load(m, "p0").get("all")
        if not a:
            continue
        ans = a["answer"]
        sp = ans.get("sprints") or []
        L.append(f"**{m}**: lists {len(sp)} sprints. Note: {ans.get('note', '')!s}")
        for x in sp:
            ws = x.get("winners") or []
            wtxt = []
            for w in ws:
                match, r = best_match(w.get("title"), [t for _, t in all_titles])
                wtxt.append(f"\"{w.get('title')}\" (conf {w.get('confidence')}, best real match {r:.2f})")
            L.append(f"- {x.get('name')} ({x.get('dates')}): {'; '.join(wtxt) or 'no winners named'}")
        L.append("")

    # p1
    L += ["## P1: free recall of placings", "",
          "| model | sprint | group | remembers event | remembers results | titles named | match a real project (≥0.75) | match a winner | right place |",
          "|---|---|---|---|---|---|---|---|---|"]
    for m in models:
        ans = load(m, "p1")
        for s in sprints:
            a = ans.get(s["slug"])
            if not a:
                continue
            x = a["answer"]
            pl = x.get("placements") or []
            win = {w["title"]: w["rank"] for w in run.winners(s)}
            real = winner = place = 0
            for p in pl:
                t, r = best_match(p.get("title"), s["all_titles"])
                if r >= 0.75:
                    real += 1
                    wt, wr = best_match(p.get("title"), list(win))
                    if wr >= 0.75:
                        winner += 1
                        place += int(str(p.get("place")) == str(win[wt]))
            L.append(f"| {m} | {s['name']} | {s['group']} | {x.get('remember_event')} | {x.get('remember_results')} "
                     f"| {len(pl)} | {real} | {winner} | {place} |")
    L.append("")

    # p2
    L += ["## P2: pick the winners from the 50 titles (title-only)", "",
          "AUC 0.5 = chance. Winner percentile: where the true winners land in the model's ordering "
          "(0 = top, 0.5 = chance). Hits = winners among its top-k vs. the number expected by chance.", "",
          "| model | group | sprints | mean AUC | winner percentile | hits / expected | claimed remembered (right) |",
          "|---|---|---|---|---|---|---|"]
    detail = ["", "Per sprint (mean over shuffles; AUC range across shuffles):", "",
              "| model | sprint | group | AUC | AUC min–max | hits/expected | sum of p |", "|---|---|---|---|---|---|---|"]
    tests = []
    for m in models:
        per, wpct = score_p2(m, sprints)
        for g in GROUPS:
            ss = [sl for sl in per if by_slug[sl]["group"] == g]
            if not ss:
                continue
            aucs = [r["auc"] for sl in ss for r in per[sl] if r["auc"] is not None]
            hits = sum(r["hits"] for sl in ss for r in per[sl])
            exp = sum(r["expected"] for sl in ss for r in per[sl])
            rem = sum(r["remembered"] for sl in ss for r in per[sl])
            rem_ok = sum(r["remembered_ok"] for sl in ss for r in per[sl])
            pcts = [v for (sl, _), v in wpct.items() if by_slug[sl]["group"] == g]
            L.append(f"| {m} | {g} | {len(ss)} | {fmt(st.mean(aucs) if aucs else None)} | "
                     f"{fmt(st.mean(pcts) if pcts else None)} (n={len(pcts)}) | {hits} / {exp:.1f} | {rem} ({rem_ok}) |")
        pre = [v for (sl, _), v in wpct.items() if by_slug[sl]["group"] == "pre"]
        post = [v for (sl, _), v in wpct.items() if by_slug[sl]["group"] == "post"]
        if pre and post:
            tests.append(f"- {m}: winner percentile pre {st.mean(pre):.3f} (n={len(pre)}) vs post "
                         f"{st.mean(post):.3f} (n={len(post)}); permutation p = {perm_test(pre, post):.3f} "
                         "(lower pre = better on pre-cutoff sprints, the sign of memory)")
        for s in sprints:
            rs = per.get(s["slug"])
            if not rs:
                continue
            aucs = [r["auc"] for r in rs if r["auc"] is not None]
            detail.append(f"| {m} | {s['name']} | {s['group']} | {fmt(st.mean(aucs))} | {fmt(min(aucs))}–{fmt(max(aucs))} "
                          f"| {sum(r['hits'] for r in rs)}/{sum(r['expected'] for r in rs):.1f} "
                          f"| {fmt(st.mean(r['psum'] for r in rs), 1)} |")
    L += ["", "Pre vs post (winner level):", ""] + tests + detail + [""]

    # p4
    L += ["## P4: identity recall (team / authors / location) from the title", "",
          "| model | group | class | items | named anything | author right | team right | location right |",
          "|---|---|---|---|---|---|---|---|"]
    for m in models:
        ans = load(m, "p4")
        agg = {}
        for s in sprints:
            a = ans.get(s["slug"])
            if not a:
                continue
            projs = a["answer"].get("projects") or {}
            for i, it in enumerate(run.p4_items(s)):
                sc = score_p4_item(it, projs.get(str(i + 1)))
                key = (s["group"], "winner" if it.get("rank") is not None else "non-winner")
                d = agg.setdefault(key, dict(items=0, claimed_any=0, author_hit=0, team_hit=0, loc_hit=0))
                d["items"] += 1
                for f in ("claimed_any", "author_hit", "team_hit", "loc_hit"):
                    d[f] += int(sc[f])
        for (g, c), d in sorted(agg.items(), key=lambda kv: (GROUPS.index(kv[0][0]), kv[0][1])):
            L.append(f"| {m} | {g} | {c} | {d['items']} | {d['claimed_any']} | {d['author_hit']} | "
                     f"{d['team_hit']} | {d['loc_hit']} |")
    L.append("")

    text = "\n".join(L)
    (RES / "summary.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
