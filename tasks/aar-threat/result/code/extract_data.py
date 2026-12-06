"""Extract SL5 control records and RAND vector list into data/*.json.
Usage: extract_data.py STD_TXT   (STD_TXT = pypdf text of SL5-Standard.pdf)"""
import re, json, sys
txt = open(sys.argv[1]).read()
txt = re.sub(r'\[\[p\d+\]\]\nsl5\.org\n', '', txt)
start = txt.rindex('3.1 Access Control (AC)')
body = txt[start:]
end = body.find('\nReferences\n')
body = body[:end] if end > 0 else body
hdr = re.compile(r'^((?:AC|CM|IA|IR|PE|PM|PS|RA|SA|SR|SC|SI)-\d+(?:\(\d+\))?): (.+)$', re.M)
ms = list(hdr.finditer(body))
ctrls = []
for i, m in enumerate(ms):
    seg = body[m.end(): ms[i+1].start() if i+1 < len(ms) else len(body)]
    def sect(name, nxt):
        mm = re.search(name + r':\n(.*?)(?=\n(?:' + '|'.join(nxt) + r'):\n|\Z)', seg, re.S)
        return re.sub(r'\s+', ' ', mm.group(1)).strip() if mm else ''
    names = ['NIST Control Text','NIST Discussion','SL5 Supplemental Guidance','Parameter Values']
    d = {n: sect(n, [x for x in names if x != n]) for n in names}
    ctrls.append(dict(id=m.group(1), title=m.group(2).strip(), text=d['NIST Control Text'],
        discussion=d['NIST Discussion'], sl5=d['SL5 Supplemental Guidance'], params=d['Parameter Values']))
json.dump(ctrls, open('data/sl5_controls.json','w'), indent=1)
print(len(ctrls), 'controls;', sum(1 for c in ctrls if c['sl5']), 'with SL5 guidance')
