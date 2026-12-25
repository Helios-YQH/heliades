"""FIRE QuestBench direct subject sampling. Run from this directory."""
import csv, json, sys
from pathlib import Path
base=Path(sys.argv[1])/"benchmark/papers/questbench/data/questbench_data"
paths=["GSM-Q/gsm_CSP_heldout_pilot.csv","Logic-Q/simplelogic_heldout_1k_o1_subsample.csv","Planning-Q/planning_heldout_7500_o1_subsample.csv"]
depths=["depth","min_num_rules_needed","min_depth"]
import random
rng=random.Random(1221)
exclude={(x['source'],x['row']) for x in json.load(open("excluded.json"))}
all_rows=[]
for i,(path,depth) in enumerate(zip(paths,depths)):
    with (base/path).open() as f: rows=[dict(r,_row=j) for j,r in enumerate(csv.DictReader(f))]
    rows=[r for r in rows if r.get(depth) and r[depth].replace(".","",1).isdigit()]
    rows.sort(key=lambda r:(float(r[depth]),r["_row"]))
    L,H=[(2,3),(7,8),(9,10)][i]
    pool=[k for k,r in enumerate(rows) if (path,r['_row']) not in exclude]
    rng.shuffle(pool)
    for j,k in enumerate(pool[:(134 if i==0 else 84)]):
        r=rows[k]
        if i==0:
            inp={"problem":r["Rewritten Problem"],"options":json.loads(r["Possible Questions"])}
            labels=r["GT Question"]
        elif i==1:
            inp={k:r[k] for k in ("known_facts","known_untrue_facts","cannot_ask_facts","goal","rules")}
            inp["options"]=r["all_valid_qs"]; labels=r["gt_qs"]
        else:
            inp={"conditions":r["conditions"],"goals":r["goals"],"options":r["all_valid_qs"]}; labels=r["gt_qs"]
        all_rows.append({"id":f"{path.split('/')[0]}-{j}","source":path,"row":r["_row"],"difficulty":int(float(r[depth])),"band":"low" if float(r[depth])<=L else "high","input":inp,"labels":labels})
import ast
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

for x in all_rows:
 x['expected']=labels(x['labels'])
 x['request']={'model':'deepseek-flash','messages':[{'role':'user','content':prompt(x)}],'temperature':0,'max_tokens':120,'response_format':{'type':'json_object'}}
all_rows=[x for x in all_rows if set(x["expected"]) & set(json.loads(x["request"]["messages"][0]["content"].rsplit("Options: ",1)[1]))]
assert len(all_rows)==300
Path(sys.argv[2]).write_text(json.dumps(all_rows,indent=2))
