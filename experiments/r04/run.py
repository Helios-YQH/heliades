"""One direct call per case via bounded relay."""
import json,random,urllib.request,concurrent.futures,time
from pathlib import Path
out=Path(__file__).parent
records=json.loads((out/'source.json').read_text())
jobs=[]
for x in records:
 for mode in ('orig',):
  req=json.loads(json.dumps(x['request']))
  body,opts=req['messages'][0]['content'].rsplit('\nOptions: ',1)
  choices=json.loads(opts)
  assert set(x['expected']) & set(choices)
  if mode=='reverse':req['messages'][0]['content']=body+'\nOptions: '+json.dumps(choices[::-1])
  jobs.append((x['id'],mode,req))
random.Random(20261221).shuffle(jobs)
def run(job):
 q,m,req=job
 a=dict(id=q,mode=m,request=req,start=time.time())
 try:
  r=urllib.request.Request('http://127.0.0.1:8767/v1/chat/completions',data=json.dumps(req).encode(),headers={'Content-Type':'application/json'})
  with urllib.request.urlopen(r,timeout=110) as f:a['response']=json.load(f)
  a['choice']=json.loads(a['response']['choices'][0]['message']['content'])['choice']
 except Exception as e:a['error']=str(e)
 a['end']=time.time()
 return a
with (out/'responses.jsonl').open('x') as f,concurrent.futures.ThreadPoolExecutor(8) as pool:
 for a in pool.map(run,jobs): print(json.dumps(a),file=f,flush=True)
