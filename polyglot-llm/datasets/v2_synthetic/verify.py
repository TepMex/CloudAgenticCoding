import json,hashlib,operator,re
from pathlib import Path
from collections import Counter
groups={};stats={};ids=set()
for f in sorted(Path('.').glob('*.jsonl')):
 rows=[json.loads(x) for x in f.read_text(encoding='utf8').splitlines()]
 seen=set()
 for x in rows:
  assert x['sample_id'] not in ids
  ids.add(x['sample_id'])
  assert groups.setdefault(x['group_id'],x['split'])==x['split']
  if 'ops' in x:
   v=x['start']
   for (op,n),y in zip(x['ops'],x['states'],strict=True):
    v={'+':operator.add,'-':operator.sub,'*':operator.mul,'/':operator.truediv}[op](v,n)
    assert v==y
   assert v==x['answer']
   z=str([x['start'],x['ops']])
  else:z=x.get('text',x.get('prompts'))
  if isinstance(z,dict):assert set(z)=={'ru','en','zh'}
  for lang,value in (z.items() if isinstance(z,dict) else [('zh',z)]):
   assert (lang,value) not in seen,(f,value)
   seen.add((lang,value))
  if f.name.startswith('E13'):assert all(a in z for q,a in x['qa'])
  if f.name.startswith('E02_m'):
   assert sum(map(int,re.findall(r'\d+',z['en'])))==x['qa'][1]['gold']
   assert all(a in z[l] for l,a in x['qa'][0]['gold'].items())
 if f.name.startswith('E09'):
  for l in ['ru','en','zh']:assert len(set(x['gold'][l] for x in rows))==len(rows)
 stats[f.name]=dict(n=len(rows),split=Counter(x['split'] for x in rows),groups=len(set(x['group_id'] for x in rows)),sha256=hashlib.sha256(f.read_bytes()).hexdigest())
 print(f,stats[f.name]['split'])
p=Path('manifest.json')
if p.exists():assert json.loads(p.read_text())==stats
else:p.write_text(json.dumps(stats,indent=2))
