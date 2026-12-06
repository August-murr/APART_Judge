"""Estimate per-setup precision/recall from the stratified adjudication sample; consensus gap list."""
import json, collections, numpy as np
from analyze import *
key = json.load(open('adjudication/items_key.json'))
R = runs(); N = sum(len(r) for r in R.values())
cnt = collections.Counter()
for reps in R.values():
    for p in reps.values():
        for pr in pset(p, verified=False): cnt[pr] += 1
def stratum(pr):
    c = cnt.get(pr, 0)
    return 'A' if c >= 0.6*N else 'B' if c >= 2 else 'C' if c == 1 else 'D'
sizes = collections.Counter(stratum((c, v)) for c in CIDS for v in VIDS)
out = {'N_runs': N, 'stratum_sizes': dict(sizes)}
for judge in ['opus', 'gemini']:
    lab = {x['item']: x['label'] for x in json.load(open(f'adjudication/labels_{judge}.json'))}
    for mode in ['any', 'strong']:
        ok = (lambda l: l != 'none') if mode == 'any' else (lambda l: l == 'strong')
        p = {}
        for s in 'ABCD':
            l = [ok(lab[i]) for i, it in enumerate(key) if it['stratum'][0] == s]
            p[s] = float(np.mean(l))
        T = sum(sizes[s]*p[s] for s in 'ABCD')
        tab = {}
        for (setup, model), reps in R.items():
            pr_, rc_ = [], []
            for r, ps in reps.items():
                S = pset(ps, verified=False)
                tp = sum(p[stratum(x)] for x in S)
                pr_.append(tp/len(S)); rc_.append(tp/T)
            tab[f'{setup}/{model}'] = dict(precision=[round(x, 2) for x in pr_], recall=[round(x, 2) for x in rc_], P_mean=round(float(np.mean(pr_)), 3), R_mean=round(float(np.mean(rc_)), 3))
        out[f'{judge}_{mode}'] = dict(stratum_precision=p, est_true_pairs=round(T, 1), setups=tab)
# consensus coverage per vector
cons = {v: sorted(c for c in CIDS if cnt.get((c, v), 0) >= 0.6*N) for v in VIDS}
vname = {v['id']: v['name'] for v in V}
out['consensus_cover'] = {v: dict(name=vname[v], n_controls=len(cons[v]), controls=cons[v]) for v in VIDS}
json.dump(out, open('results/final_stats.json', 'w'), indent=1)
for k in ['opus_any', 'opus_strong', 'gemini_any', 'gemini_strong']:
    print(k, out[k]['stratum_precision'], out[k]['est_true_pairs'])
    for s, t in out[k]['setups'].items(): print('  ', s, t['P_mean'], t['R_mean'])
print(sizes)
for v in VIDS:
    print(v, vname[v][:50], len(cons[v]), cons[v][:6])
