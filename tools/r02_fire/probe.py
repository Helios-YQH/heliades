"""Run fixed, stratified QuestBench probes once. The resulting evidence is shared.
Requires bounded local DeepSeek-compatible relay. No upstream secret in this program."""
import ast, json, urllib.request, sys, time
from pathlib import Path
samples, output, url = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
def labels(s):
    if s.startswith('frozenset('): s=s[10:-1]
    if s.startswith(('[','{')): return sorted(ast.literal_eval(s))
    return [s]
def prompt(x):
    i=x['input']; domain=x['id'].split('-Q')[0]
    opts=i['options']
    if isinstance(opts,str):
        opts=sorted(ast.literal_eval(opts))
    if domain=='Planning': opts=opts+['No questions needed.']
    body={k:v for k,v in i.items() if k!='options'}
    guidance={'GSM':'Determine the missing variable needed to calculate the requested value.','Logic':'Rules are clauses, each a disjunction of literals; facts are given, and some cannot be queried. Pick a single fact whose truth value determines the goal.', 'Planning':'Blocksworld, partially specified initial state. Pick the one observation needed to determine an optimal plan, or No questions needed.'}[domain]
    return guidance+' Return only a single exact option, as JSON {"choice":"..."}.'+'\n'+json.dumps(body)+'\nOptions: '+json.dumps(opts)
records=[]
for x in json.loads(samples.read_text()):
    request={'model':'deepseek-flash','messages':[{'role':'user','content':prompt(x)}],'temperature':0,'max_tokens':120,'response_format':{'type':'json_object'}}
    req=urllib.request.Request(url+'/chat/completions',data=json.dumps(request).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer local-relay'})
    t=time.monotonic()
    rec={**x,'expected':labels(x['labels']),'request':request}
    try:
        with urllib.request.urlopen(req,timeout=100) as r: result=json.load(r)
        content=result['choices'][0]['message']['content']
        rec.update(response=result,choice=json.loads(content)['choice'],status='ok')
        rec['correct']=rec['choice'] in rec['expected']
    except Exception as e: rec.update(status='error',error=repr(e),correct=False)
    rec['seconds']=round(time.monotonic()-t,3)
    records.append(rec)
    output.write_text(json.dumps(records,indent=2))
    print(x['id'],rec['status'],rec['correct'],flush=True)
