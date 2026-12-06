"""Load runs, verify quotes mechanically, compute agreement/gap metrics. Usage: analyze.py > results/summary.json"""
import json, os, re, glob, itertools, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_mapping import C, CBY, V
VIDS = [v['id'] for v in V]; CIDS = [c['id'] for c in C]
norm = lambda s: re.sub(r'[^a-z0-9]+', ' ', s.lower()).strip()
SRC = {c['id']: norm(' '.join([c['title'], c['text'], c['params'], c['sl5']])) for c in C}

def load(rundir):
    """-> list of dict(control, vector, strength, quote_ok) (deduped by pair; quote_ok if any quote verifies)"""
    pairs = {}
    for f in glob.glob(f'{rundir}/*.json'):
        for m in json.load(open(f))['parsed'].get('mappings', []):
            c, v = m.get('control'), m.get('vector')
            if c not in SRC or v not in VIDS: continue
            q = norm(m.get('quote', '') or '')
            ok = len(q) >= 10 and q in SRC[c]
            p = pairs.setdefault((c, v), dict(control=c, vector=v, strength='partial', quote_ok=False))
            p['quote_ok'] |= ok
            if m.get('strength') == 'primary': p['strength'] = 'primary'
    return list(pairs.values())

def runs():
    out = {}
    for d in sorted(glob.glob(f'{HERE}/runs/*__*__r*')):
        name = os.path.basename(d)
        setup, model, rep = name.split('__')
        out.setdefault((setup, model), {})[rep] = load(d)
    return out

def pset(pairs, verified=True, primary=False):
    return {(p['control'], p['vector']) for p in pairs if (p['quote_ok'] or not verified) and (p['strength'] == 'primary' or not primary)}
def jacc(a, b): return len(a & b) / len(a | b) if a | b else 1.0
def gaps(S): return {v for v in VIDS if not any(x[1] == v for x in S)}

if __name__ == '__main__':
    res = {}
    for (setup, model), reps in runs().items():
        k = f'{setup}/{model}'
        allp = {r: ps for r, ps in reps.items()}
        r = dict(n_reps=len(reps))
        r['pairs_raw'] = [len(pset(p, False)) for p in allp.values()]
        r['pairs_verified'] = [len(pset(p)) for p in allp.values()]
        r['quote_valid_rate'] = [float(np.mean([x['quote_ok'] for x in p])) if p else 0 for p in allp.values()]
        r['primary_verified'] = [len(pset(p, True, True)) for p in allp.values()]
        r['gaps'] = [sorted(gaps(pset(p))) for p in allp.values()]
        r['n_gaps'] = [len(g) for g in r['gaps']]
        if len(reps) > 1:
            r['pair_jaccard'] = [jacc(pset(a), pset(b)) for a, b in itertools.combinations(allp.values(), 2)]
            r['gap_jaccard'] = [jacc(gaps(pset(a)), gaps(pset(b))) for a, b in itertools.combinations(allp.values(), 2)]
        res[k] = r
    print(json.dumps(res, indent=1))
