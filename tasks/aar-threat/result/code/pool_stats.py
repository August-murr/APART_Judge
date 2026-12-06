"""Full-pool evaluation against 3-judge labels (all 61x38 pairs). Writes results/pool_stats.json"""
import json, glob, os, itertools, collections
import numpy as np
from analyze import *
rng = np.random.default_rng(0)
JUD = {}
for f in sorted(glob.glob('adjudication/pool_*.json')):
    d = json.load(open(f)); n = os.path.basename(f)[5:-5]
    if len(d) == len(CIDS): JUD[n] = d
names = sorted(JUD); print('judges', names)
lab = {n: {(c, v): JUD[n][c].get(v, 'none') for c in CIDS for v in VIDS} for n in names}
pairs = [(c, v) for c in CIDS for v in VIDS]
def kappa(a, b):
    cats = sorted(set(a) | set(b)); n = len(a); po = np.mean([x == y for x, y in zip(a, b)])
    pe = sum((a.count(c)/n)*(b.count(c)/n) for c in cats); return round(po, 3), round((po-pe)/(1-pe), 3)
out = {'judges': names, 'rates': {}, 'kappa': {}}
for n in names:
    c = collections.Counter(lab[n].values()); out['rates'][n] = {k: c[k] for k in ('strong', 'weak', 'none')}
for a, b in itertools.combinations(names, 2):
    out['kappa'][f'{a}|{b}'] = dict(three_class=kappa([lab[a][p] for p in pairs], [lab[b][p] for p in pairs]),
        binary=kappa([str(lab[a][p] != 'none') for p in pairs], [str(lab[b][p] != 'none') for p in pairs]),
        strong_only=kappa([str(lab[a][p] == 'strong') for p in pairs], [str(lab[b][p] == 'strong') for p in pairs]))
def gold(kind):
    G = set()
    for p in pairs:
        votes = [lab[n][p] for n in names]
        k = sum(v != 'none' for v in votes) if kind == 'any' else sum(v == 'strong' for v in votes)
        if k >= 2: G.add(p)
    return G
GOLD = {'majority_any': gold('any'), 'majority_strong': gold('strong')}
for n in names:
    GOLD[f'{n}_any'] = {p for p in pairs if lab[n][p] != 'none'}; GOLD[f'{n}_strong'] = {p for p in pairs if lab[n][p] == 'strong'}
out['gold_sizes'] = {k: len(v) for k, v in GOLD.items()}
R = runs()
def prf(S, G):
    tp = len(S & G); p = tp/len(S) if S else float('nan'); r = tp/len(G) if G else float('nan')
    return p, r, (2*p*r/(p+r) if tp else 0.0)
def boot(fn, nb=300):
    """bootstrap over controls: fn(control_subset)->float"""
    vals = [fn(list(rng.choice(CIDS, len(CIDS)))) for _ in range(nb)]
    return [round(float(np.percentile(vals, 2.5)), 3), round(float(np.percentile(vals, 97.5)), 3)]
tab = {}
for gk in ['majority_any', 'majority_strong']:
    G = GOLD[gk]; tab[gk] = {}
    for (setup, model), reps in R.items():
        sets = [pset(p) for p in reps.values()]
        def metric(cs, which):
            cs = list(cs); res = []
            for S in sets:
                S2 = [x for x in S for _ in range(1)]; 
                cnt_c = collections.Counter(cs)
                tp = fp = fn = 0
                for c, w in cnt_c.items():
                    Sc = {x for x in S if x[0] == c}; Gc = {x for x in G if x[0] == c}
                    tp += w*len(Sc & Gc); fp += w*len(Sc - Gc); fn += w*len(Gc - Sc)
                P = tp/(tp+fp) if tp+fp else float('nan'); Rr = tp/(tp+fn) if tp+fn else float('nan'); F = 2*P*Rr/(P+Rr) if tp else 0
                res.append((P, Rr, F)[which])
            return float(np.nanmean(res))
        row = {}
        for i, nm in enumerate(['precision', 'recall', 'f1']):
            row[nm] = round(metric(CIDS, i), 3); row[nm+'_ci95'] = boot(lambda cs, i=i: metric(cs, i), 150)
        # precision split by quote validity
        v_ok = [x for p in reps.values() for x in p if x['quote_ok']]; v_bad = [x for p in reps.values() for x in p if not x['quote_ok']]
        row['prec_quote_valid'] = round(float(np.mean([(x['control'], x['vector']) in G for x in v_ok])), 3) if v_ok else None
        row['prec_quote_invalid'] = round(float(np.mean([(x['control'], x['vector']) in G for x in v_bad])), 3) if v_bad else None
        row['n_invalid'] = len(v_bad)
        tab[gk][f'{setup}/{model}'] = row
out['setups'] = tab
# agreement of setup ranking across judges (F1, any)
rank = {}
for n in names:
    G = GOLD[f'{n}_any']
    rank[n] = {f'{s}/{m}': float(np.mean([prf(pset(p), G)[2] for p in reps.values()])) for (s, m), reps in R.items()}
out['f1_by_judge_any'] = {n: {k: round(v, 3) for k, v in d.items()} for n, d in rank.items()}
# gap vs gold
gS = GOLD['majority_strong']
gold_n = {v: sum(1 for c in CIDS if (c, v) in gS) for v in VIDS}
out['gold_strong_counts'] = gold_n
gold_gap = {v for v in VIDS if gold_n[v] == 0}; gold_thin = {v for v in VIDS if gold_n[v] <= 1}
out['gold_gap_zero_strong'] = sorted(gold_gap); out['gold_thin_le1_strong'] = sorted(gold_thin)
gtab = {}
for (setup, model), reps in R.items():
    rows = []
    for p in reps.values():
        prim = {(x['control'], x['vector']) for x in p if x['quote_ok'] and x['strength'] == 'primary'}
        thin = {v for v in VIDS if sum(1 for x in prim if x[1] == v) <= 1}
        tp = len(thin & gold_thin)
        rows.append((tp/len(thin) if thin else float('nan'), tp/len(gold_thin), len(thin)))
    gtab[f'{setup}/{model}'] = dict(precision=round(float(np.nanmean([r[0] for r in rows])), 2), recall=round(float(np.mean([r[1] for r in rows])), 2), n_thin=[r[2] for r in rows])
out['thin_list_vs_gold'] = gtab
json.dump(out, open('results/pool_stats.json', 'w'), indent=1)
print(json.dumps({k: out[k] for k in ['rates', 'kappa', 'gold_sizes', 'gold_gap_zero_strong', 'gold_thin_le1_strong']}, indent=0))
for gk in tab:
    print(gk)
    for s, r in tab[gk].items(): print(f"  {s:50s} P {r['precision']} R {r['recall']} F1 {r['f1']} {r['f1_ci95']} | qvalid P {r['prec_quote_valid']} invalid P {r['prec_quote_invalid']} (n={r['n_invalid']})")
print(gtab)
