"""Run LLM control->vector mapping setups via `claude -p`. Resumable: each call cached in runs/<setup>__<model>__r<k>/<unit>.json
Usage: run_mapping.py SETUP MODEL REP [--workers N]
SETUP in: single | percontrol | pervector | critic   (critic needs percontrol run with same model/rep)"""
import json, os, re, subprocess, sys, hashlib
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
C = json.load(open(f'{HERE}/data/sl5_controls.json'))
V = json.load(open(f'{HERE}/data/rand_vectors.json'))
ICD = open(f'{HERE}/data/icd705_section.txt').read().strip()
C.append(dict(id='ICD705', title='ICD 705 Facility Requirements (SL5 adaptation)', text=ICD, discussion='', sl5='', params=''))
CBY = {c['id']: c for c in C}

def ctext(c, full=True, disc=False):
    s = f"[{c['id']}] {c['title']}\nCONTROL TEXT: {c['text']}\n"
    if disc and c['discussion']: s += f"NIST DISCUSSION: {c['discussion'][:900]}\n"
    if c['params']: s += f"SL5 PARAMETER VALUES: {c['params']}\n"
    if c['sl5']: s += f"SL5 SUPPLEMENTAL GUIDANCE: {c['sl5']}\n"
    return s
VLIST = '\n'.join(f"{v['id']} | {v['category']} | {v['name']}" for v in V)
DEFS = json.load(open(f'{HERE}/data/rand_definitions.json'))
VLIST_D = '\n'.join(f"{v['id']} | {v['category']} | {v['name']}: {DEFS[v['id']]}" for v in V)

SYS = ("You are a security standards analyst. You map security controls to attack vectors. "
       "Output only a single JSON object, no prose, no code fences.")
DEF = ("A control ADDRESSES a vector if implementing it would prevent, substantially hinder, or detect that attack vector against AI model weights "
       "as described by RAND's taxonomy. strength='primary' if the control is a main defence against the vector; 'partial' if it only helps. "
       "Every mapping MUST include 'quote': a short VERBATIM excerpt (<=200 chars) copied exactly from that control's text, SL5 parameter values or SL5 guidance that supports it. "
       "Do not map on the basis of general knowledge about what the control family usually does; only on what this text says. Be precise: do not map a control to a vector merely because it is vaguely related.")
FMT = '{"mappings":[{"control":"<id>","vector":"<Vxx>","strength":"primary|partial","quote":"..."}]}'

def prompt_for(setup, unit, prior=None):
    # variants: 'percontrolD' = RAND definitions + NIST discussion given; 'percontrolT1' = temperature 1.0 for OpenRouter models
    if setup == 'percontrolD':
        return (f"RAND attack vectors against model weights (id | category | name: RAND definition):\n{VLIST_D}\n\nSL5 control:\n\n{ctext(CBY[unit], disc=True)}\n"
                f"Task: list the vectors this control addresses (possibly none). {DEF}\nReturn {FMT}")
    if setup == 'pervectorD':
        v = next(x for x in V if x['id'] == unit)
        return (f"Attack vector: {v['id']} | {v['category']} | {v['name']}: {DEFS[v['id']]}\n\nSL5 controls:\n\n" + '\n'.join(ctext(c, disc=True) for c in C) +
                f"\n\nTask: list ALL controls that address this attack vector (possibly none). {DEF}\nReturn {FMT}")
    if setup == 'percontrolT1': setup = 'percontrol'
    if setup == 'single':
        return (f"RAND attack vectors against model weights (id | category | name):\n{VLIST}\n\nSL5 controls:\n\n" +
                '\n'.join(ctext(c) for c in C) + f"\n\nTask: for EVERY control above, list the vectors it addresses (zero, one or several). {DEF}\nReturn {FMT}")
    if setup == 'percontrol':
        return (f"RAND attack vectors against model weights (id | category | name):\n{VLIST}\n\nSL5 control:\n\n{ctext(CBY[unit])}\n"
                f"Task: list the vectors this control addresses (possibly none). {DEF}\nReturn {FMT}")
    if setup == 'pervector':
        v = next(x for x in V if x['id'] == unit)
        return (f"Attack vector: {v['id']} | {v['category']} | {v['name']}\n\nSL5 controls:\n\n" + '\n'.join(ctext(c) for c in C) +
                f"\n\nTask: list ALL controls that address this attack vector (possibly none). {DEF}\nReturn {FMT}")
    if setup == 'critic':
        return (f"RAND attack vectors (id | category | name):\n{VLIST}\n\nSL5 control:\n\n{ctext(CBY[unit])}\n"
                f"A first-pass analyst proposed these mappings for this control:\n{json.dumps(prior)}\n\n"
                f"Task: act as a sceptical reviewer. Remove mappings the control text does not actually support, fix wrong strengths or quotes, and ADD any vectors the first pass missed. {DEF}\nReturn the final complete list as {FMT}")

def units(setup):
    return [v['id'] for v in V] if setup.startswith('pervector') else (['ALL'] if setup == 'single' else [c['id'] for c in C])

def call_or(prompt, model):
    import urllib.request
    key = os.environ['OPENROUTER_API_KEY']; out = ''
    for attempt in range(3):
        try:
            req = urllib.request.Request('https://openrouter.ai/api/v1/chat/completions', data=json.dumps(dict(model=model, max_tokens=12000, temperature=float(os.environ.get('OR_TEMP','0.7')),
                messages=[dict(role='system', content=SYS), dict(role='user', content=prompt)])).encode(),
                headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
            d = json.load(urllib.request.urlopen(req, timeout=300)); out = d['choices'][0]['message']['content']
            m = re.search(r'\{.*\}', out, re.S)
            if m: return json.loads(m.group(0)), out
        except Exception as e: out = repr(e)
    return None, out

def call(prompt, model):
    if '/' in model: return call_or(prompt, model)
    env = dict(os.environ, CLAUDE_CODE_OAUTH_TOKEN=open(os.path.expanduser('~/.claude_token')).read().strip())
    for attempt in range(3):
        r = subprocess.run(['claude','-p','--model',model,'--tools','','--system-prompt',SYS,prompt], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=900)
        out = r.stdout.strip()
        m = re.search(r'\{.*\}', out, re.S)
        if m:
            try: return json.loads(m.group(0)), out
            except Exception: pass
    return None, out

def main():
    setup, model, rep = sys.argv[1], sys.argv[2], sys.argv[3]
    workers = int(sys.argv[sys.argv.index('--workers')+1]) if '--workers' in sys.argv else 3
    d = f'{HERE}/runs/{setup}__{model.replace("/","_")}__r{rep}'; os.makedirs(d, exist_ok=True)
    def work(u):
        f = f'{d}/{u}.json'
        if os.path.exists(f): return
        prior = None
        if setup == 'critic':
            pf = f'{HERE}/runs/percontrol__{model.replace("/","_")}__r{rep}/{u}.json'
            prior = json.load(open(pf))['parsed']['mappings']
        parsed, raw = call(prompt_for(setup, u, prior), model)
        if parsed is None: print('FAIL', u, raw[:200]); return
        json.dump(dict(unit=u, parsed=parsed), open(f, 'w'))
    with ThreadPoolExecutor(workers) as ex: list(ex.map(work, units(setup)))
    print('done', d, len(os.listdir(d)))
if __name__ == '__main__': main()
