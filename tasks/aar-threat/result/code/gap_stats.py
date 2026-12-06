"""Gap-list stability: 'thin' = vector with <2 mapped controls (verified quotes) in a run; compare across reps and with consensus thin list."""
import json, itertools, collections, numpy as np
from analyze import *
R = runs(); N = sum(len(r) for r in R.values())
cnt = collections.Counter()
for reps in R.values():
    for p in reps.values():
        for pr in pset(p, verified=False): cnt[pr] += 1
cons_n = {v: sum(1 for c in CIDS if cnt[(c, v)] >= 0.6*N) for v in VIDS}
ref = {v for v in VIDS if cons_n[v] < 2}
def thin(S, k=2): return {v for v in VIDS if sum(1 for x in S if x[1] == v) < k}
out = {'consensus_thin': sorted(ref)}
print('consensus thin', len(ref), sorted(ref))
for (setup, model), reps in R.items():
    T = [thin(pset(p)) for p in reps.values()]
    jj = [jacc(a, b) for a, b in itertools.combinations(T, 2)]
    rec = [len(t & ref)/len(ref) for t in T]; prec = [len(t & ref)/len(t) if t else float('nan') for t in T]
    out[f'{setup}/{model}'] = dict(n_thin=[len(t) for t in T], rep_jaccard=[round(x, 2) for x in jj], recall_vs_consensus=[round(x, 2) for x in rec], precision_vs_consensus=[round(x, 2) for x in prec])
    print(f'{setup}/{model}', out[f'{setup}/{model}'])
json.dump(out, open('results/gap_stats.json', 'w'), indent=1)
