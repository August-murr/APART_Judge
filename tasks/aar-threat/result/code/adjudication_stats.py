import json, collections, itertools
key = json.load(open('adjudication/items_key.json'))
L = {n: {x['item']: x['label'] for x in json.load(open(f'adjudication/labels_{n}.json'))} for n in ['opus', 'gemini']}
def kappa(a, b, cats=('strong','weak','none')):
    n=len(a); po=sum(x==y for x,y in zip(a,b))/n
    pe=sum((a.count(c)/n)*(b.count(c)/n) for c in cats); return po,(po-pe)/(1-pe)
ids=sorted(L['opus']); print(len(ids))
print('3-class agreement, kappa', kappa([L['opus'][i] for i in ids],[L['gemini'][i] for i in ids]))
b=lambda m:[m[i]!='none' for i in ids]
print('binary(any vs none) agreement,kappa',kappa([str(x) for x in b(L['opus'])],[str(x) for x in b(L['gemini'])],('True','False')))
for n in L:
    print(n)
    by=collections.defaultdict(list)
    for it,i in zip(key,range(len(key))): by[it['stratum']].append(L[n][i])
    for s,l in sorted(by.items()): print(' ',s,len(l),{c:l.count(c) for c in ('strong','weak','none')})
