"""Judge ALL 61x38 (control, vector) pairs blind to any mapper output. One call per control, 38 labels.
Usage: judge_pool.py JUDGE_MODEL   (claude alias or OpenRouter id) -> adjudication/pool_<judge>.json"""
import json, sys, os, re
from concurrent.futures import ThreadPoolExecutor
import run_mapping as rm
J = ("You are an independent security-standards expert judge. Given ONE control from the SL5 Standard for AI Security and a list of attack vectors from RAND's 'Securing AI Model Weights' taxonomy "
     "(attacks aimed at stealing frontier model weights, up to top-priority nation-state operations), decide for EACH vector, using ONLY what the control text/parameters/guidance actually says (not what the control family generally does), "
     "whether implementing the control would materially prevent, substantially hinder, or detect it. Labels: 'strong' (a main defence, explicitly relevant), 'weak' (helps only marginally or indirectly), 'none' (not addressed). Be strict and consistent. "
     'Output only JSON: {"labels":{"V01":"none","V02":"weak",...}} with all 38 vector ids.')
rm.SYS = "You are a careful judge. Output only a single JSON object, no prose, no code fences."
model = sys.argv[1]; name = model.replace('/', '_')
out = f'adjudication/pool_{name}.json'
res = json.load(open(out)) if os.path.exists(out) else {}
def work(cid):
    if cid in res: return
    p = f"{J}\n\nVectors:\n{rm.VLIST}\n\nControl:\n{rm.ctext(rm.CBY[cid])}"
    parsed, raw = rm.call(p, model)
    if parsed and 'labels' in parsed and len(parsed['labels']) >= 36: res[cid] = parsed['labels']
    else: print('FAIL', cid, raw[:100])
with ThreadPoolExecutor(4) as ex: list(ex.map(work, [c['id'] for c in rm.C]))
json.dump(res, open(out, 'w')); print(len(res))
