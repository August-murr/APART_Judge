"""Build the blind adjudication sample: stratified by how many of the runs proposed each (control, vector) pair."""
import json, random, os
from analyze import *
random.seed(20261205)
R = runs()
allruns = [(k, r, p) for k, reps in R.items() for r, p in reps.items()]
# only count complete runs
def complete(p, setup): return True
cnt = {}
for k, r, p in allruns:
    for pr in pset(p, verified=False): cnt[pr] = cnt.get(pr, 0) + 1
N = len(allruns)
pool = [(c, v) for c in CIDS for v in VIDS]
strata = {'A_high(>=60% runs)': [x for x in pool if cnt.get(x, 0) >= 0.6*N],
          'B_mid(2 runs..<60%)': [x for x in pool if 2 <= cnt.get(x, 0) < 0.6*N],
          'C_single(1 run)': [x for x in pool if cnt.get(x, 0) == 1],
          'D_none(0 runs)': [x for x in pool if cnt.get(x, 0) == 0]}
items = []
for s, l in strata.items():
    k = min(25, len(l)); print(s, len(l), '->', k)
    for x in random.sample(l, k): items.append(dict(stratum=s, control=x[0], vector=x[1], n_runs=cnt.get(x, 0)))
random.shuffle(items)
V_ = {v['id']: v for v in V}
out = []
for i, it in enumerate(items):
    c = CBY[it['control']]
    out.append(dict(item=i, control_id=c['id'], control_title=c['title'], control_text=c['text'][:1800], sl5_params=c['params'][:600], sl5_guidance=c['sl5'][:1800],
                    vector=f"{it['vector']} | {V_[it['vector']]['category']} | {V_[it['vector']]['name']}"))
os.makedirs('adjudication', exist_ok=True)
json.dump(out, open('adjudication/items_blind.json', 'w'), indent=1)
json.dump(items, open('adjudication/items_key.json', 'w'), indent=1)
print(N, 'runs;', len(items), 'items')
