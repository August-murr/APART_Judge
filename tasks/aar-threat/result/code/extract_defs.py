"""Extract first ~450 chars of each RAND Appendix A vector description. Usage: extract_defs.py RAND_TXT"""
import json, re, sys
lines = open(sys.argv[1]).read().split('\n')
V = json.load(open('data/rand_vectors.json'))
norm = lambda s: re.sub(r'[^a-z0-9]', '', s.lower())
base = next(i for i, l in enumerate(lines) if l.startswith('Exploiting Vulnerabilities for Which a Patch Exists'))
out = {}
for v in V:
    key = norm(v['name'])[:28]
    for i in range(base, len(lines)):
        # heading may wrap over two lines
        h = norm(lines[i] + (lines[i+1] if i+1 < len(lines) else ''))
        if h.startswith(key) and len(lines[i]) < 90 and (lines[i][:1].isupper()):
            j = i + 1
            while j < len(lines) and (len(lines[j]) < 45 or lines[j].startswith('[[p') or 'Detailed List' in lines[j] or 'Securing AI Model Weights' in lines[j]): j += 1
            txt = ' '.join(lines[j:j+8]); txt = re.sub(r'\s+', ' ', txt)
            out[v['id']] = txt[:450]; break
    else: print('MISSING', v['id'], v['name'])
json.dump(out, open('data/rand_definitions.json', 'w'), indent=1)
print(len(out))
for k in ['V01','V14','V19','V37']: print(k, out.get(k))
