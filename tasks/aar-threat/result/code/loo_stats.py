"""Self-preference check: F1 (any) of each row against gold from only TWO judges (both must say non-none), leaving each judge out."""
import json, itertools, numpy as np
from analyze import *
J = {n: json.load(open(f'adjudication/pool_{n}.json')) for n in ['google_gemini-3.6-flash', 'deepseek_deepseek-v4-flash', 'sonnet']}
R = runs(); out = {}
for left in J:
    others = [n for n in J if n != left]
    G = {(c, v) for c in CIDS for v in VIDS if all(J[n][c].get(v, 'none') != 'none' for n in others)}
    f1 = {}
    for (s, m), reps in R.items():
        v = []
        for p in reps.values():
            S = pset(p); tp = len(S & G); P = tp/len(S); Rr = tp/len(G); v.append(2*P*Rr/(P+Rr) if tp else 0)
        f1[f'{s}/{m}'] = round(float(np.mean(v)), 3)
    out[f'without_{left}'] = dict(gold_size=len(G), f1=f1, top3=sorted(f1, key=f1.get, reverse=True)[:3])
    print(left, len(G), out[f'without_{left}']['top3'], {k: f1[k] for k in ['percontrol/sonnet', 'percontrol/haiku', 'pervector/sonnet', 'single/sonnet']})
json.dump(out, open('results/loo_stats.json', 'w'), indent=1)
