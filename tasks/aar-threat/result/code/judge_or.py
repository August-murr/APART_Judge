"""Second blind judge via OpenRouter. Usage: judge_or.py MODEL OUTFILE"""
import json, sys, os, re, urllib.request
items = json.load(open('adjudication/items_blind.json'))
model, outf = sys.argv[1], sys.argv[2]
INSTR = ("You are an independent security-standards expert judge. Each item gives one control from the SL5 Standard for AI Security (text, SL5 parameter values, SL5 guidance) and one attack vector from RAND's 'Securing AI Model Weights' taxonomy (attacks aimed at stealing frontier model weights, up to top-priority nation-state operations). "
 "For each item decide, using ONLY what the control text/params/guidance actually says (not what the control family generally does), whether implementing the control would materially prevent, substantially hinder, or detect that vector. Labels: 'strong' (a main defence, explicitly relevant), 'weak' (helps only marginally or indirectly), 'none' (not addressed). Be strict and consistent. "
 'Output only JSON: {"labels":[{"item":<int>,"label":"strong|weak|none"}]} covering every item given.')
out = []
for i in range(0, len(items), 20):
    batch = items[i:i+20]
    body = dict(model=model, temperature=0, messages=[dict(role='system', content=INSTR), dict(role='user', content=json.dumps(batch))])
    req = urllib.request.Request('https://openrouter.ai/api/v1/chat/completions', data=json.dumps(body).encode(), headers={'Authorization': 'Bearer ' + os.environ['OPENROUTER_API_KEY'], 'Content-Type': 'application/json'})
    txt = json.load(urllib.request.urlopen(req, timeout=600))['choices'][0]['message']['content']
    out += json.loads(re.search(r'\{.*\}', txt, re.S).group(0))['labels']
json.dump(out, open(outf, 'w')); print(len(out))
