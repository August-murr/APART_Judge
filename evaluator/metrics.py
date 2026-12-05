"""Accuracy of a judge: where do the real winners land when each sprint's submissions are sorted by score?

Scores are given to each submission on its own; ranking happens only here, after the fact.
Primary metric: winner AUC per sprint (the chance that a winner outscores a non-winner, ties count
half), averaged over sprints. It equals 1 - (mean percentile of the winners among the non-winners).
"""
import random
import statistics as st


def auc(pos, neg):
    if not pos or not neg:
        return None
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


def avg_ranks(scores):
    """Rank 1 = highest score; ties share the average rank."""
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    ranks = [0.0] * len(scores)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        for t in range(i, j + 1):
            ranks[order[t]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def sprint_metrics(items):
    """items: [(score, is_winner)] for one sprint."""
    scores = [s for s, _ in items]
    wins = [w for _, w in items]
    n, k = len(items), sum(wins)
    ranks = avg_ranks(scores)
    pct = [(r - 1) / (n - 1) if n > 1 else 0.0 for r in ranks]
    top = sorted(range(n), key=lambda i: (-scores[i], i))[:k]
    return {
        "n": n, "winners": k,
        "auc": auc([s for s, w in items if w], [s for s, w in items if not w]),
        "winner_percentile": st.mean(p for p, w in zip(pct, wins) if w) if k else None,
        "winner_ranks": sorted(r for r, w in zip(ranks, wins) if w),
        "hits_at_k": sum(wins[i] for i in top), "expected_hits": k * k / n if n else None,
    }


def evaluate(rows, n_boot=2000, seed=0):
    """rows: [{"sprint", "score", "winner"}]. Per-sprint metrics, their mean, and a bootstrap CI."""
    by = {}
    for r in rows:
        by.setdefault(r["sprint"], []).append((r["score"], bool(r["winner"])))
    per = {s: sprint_metrics(v) for s, v in sorted(by.items())}
    aucs = [m["auc"] for m in per.values() if m["auc"] is not None]
    pcts = [m["winner_percentile"] for m in per.values() if m["winner_percentile"] is not None]
    rng = random.Random(seed)
    boot = []
    for _ in range(n_boot):
        vals = []
        for v in by.values():
            pos = [s for s, w in v if w]
            neg = [s for s, w in v if not w]
            if pos and neg:
                vals.append(auc([rng.choice(pos) for _ in pos], [rng.choice(neg) for _ in neg]))
        if vals:
            boot.append(st.mean(vals))
    boot.sort()
    ci = (boot[int(0.025 * len(boot))], boot[int(0.975 * len(boot)) - 1]) if boot else (None, None)
    return {
        "auc": st.mean(aucs) if aucs else None,
        "auc_ci95": ci,
        "winner_percentile": st.mean(pcts) if pcts else None,
        "hits_at_k": sum(m["hits_at_k"] for m in per.values()),
        "expected_hits": round(sum(m["expected_hits"] or 0 for m in per.values()), 2),
        "sprints": len(aucs), "submissions": len(rows),
        "per_sprint": per,
    }
