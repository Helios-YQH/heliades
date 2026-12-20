"""Deterministic 12-row R02 sample from a pinned FIRE-Bench checkout."""
import csv, json, sys
from pathlib import Path
base=Path(sys.argv[1])/"benchmark/papers/questbench/data/questbench_data"
paths=["GSM-Q/gsm_CSP_heldout_pilot.csv","Logic-Q/simplelogic_heldout_1k_o1_subsample.csv","Planning-Q/planning_heldout_7500_o1_subsample.csv"]
depths=["depth","min_num_rules_needed","min_depth"]
all_rows=[]
for i,(path,depth) in enumerate(zip(paths,depths)):
    with (base/path).open() as f: rows=[dict(r,_row=j) for j,r in enumerate(csv.DictReader(f))]
    rows=[r for r in rows if r.get(depth) and r[depth].replace(".","",1).isdigit()]
    rows.sort(key=lambda r:(float(r[depth]),r["_row"]))
    for j,k in enumerate([0,int(len(rows)*.15),int(len(rows)*.82),len(rows)-1]):
        r=rows[k]
        if i==0:
            inp={"problem":r["Rewritten Problem"],"options":json.loads(r["Possible Questions"])}
            labels=r["GT Question"]
        elif i==1:
            inp={k:r[k] for k in ("known_facts","known_untrue_facts","cannot_ask_facts","goal","rules")}
            inp["options"]=r["all_valid_qs"]; labels=r["gt_qs"]
        else:
            inp={"conditions":r["conditions"],"goals":r["goals"],"options":r["all_valid_qs"]}; labels=r["gt_qs"]
        all_rows.append({"id":f"{path.split('/')[0]}-{j}","source":path,"row":r["_row"],"difficulty":int(float(r[depth])),"band":"low" if j<2 else "high","input":inp,"labels":labels})
Path(sys.argv[2]).write_text(json.dumps(all_rows,indent=2))
