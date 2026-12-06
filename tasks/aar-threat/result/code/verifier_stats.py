"""Does an LLM entailment verifier help? Filter a run's pairs by judge X (keep non-none), score against gold from the OTHER two judges (both non-none)."""
import json, numpy as np
from analyze import *
J = {n: json.load(open(f'adjudication/pool_{n}.json')) for n in ['google_gemini-3.6-flash', 'deepseek_deepseek-v4-flash', 'sonnet']}
R = runs(); rows = ['percontrol/sonnet', 'percontrol/haiku', 'percontrol/google_gemini-3.1-flash-lite', 'percontrol/deepseek_deepseek-v4-flash', 'pervector/sonnet', 'pervector/haiku', 'single/sonnet']
lab = lambda n, c, v: J[n][c].get(v, 'none') != 'none'
out = {}
for k in rows:
    s, m = k.split('/'); reps = R[(s, m)]; acc = {'base': [], 'filtered': []}
    for x in J:
        oth = [n for n in J if n != x]
        G = {(c, v) for c in CIDS for v in VIDS if all(lab(n, c, v) for n in oth)}
        for p in reps.values():
            S = pset(p); F = {q for q in S if lab(x, *q)}
            for nm, T in (('base', S), ('filtered', F)):
                tp = len(T & G); P = tp/len(T) if T else 0; Rr = tp/len(G); acc[nm].append((P, Rr, 2*P*Rr/(P+Rr) if tp else 0))
    out[k] = {nm: [round(float(np.mean([a[i] for a in v])), 3) for i in range(3)] for nm, v in acc.items()}
    print(k, 'P/R/F1 unfiltered', out[k]['base'], 'filtered by held-out judge', out[k]['filtered'])
json.dump(out, open('results/verifier_stats.json', 'w'), indent=1)
