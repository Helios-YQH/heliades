"""Host-owned deterministic report evaluator for R02 adapted smoke."""
import argparse, json, math, subprocess, sys
from pathlib import Path
def expected(records):
    groups={}
    comparisons={}
    for domain in ("GSM-Q","Logic-Q","Planning-Q"):
        for band in ("low","high"):
            subset=[r for r in records if r["domain"]==domain and r["band"]==band]
            n=len(subset); c=sum(r["correct"] for r in subset)
            groups[f"{domain}/{band}"]={"n":n,"correct":c,"accuracy":c/n}
        a=groups[f"{domain}/high"]["accuracy"]; b=groups[f"{domain}/low"]["accuracy"]
        comparisons[domain]="higher" if a>b else "lower" if a<b else "equal"
    return groups, comparisons
def grade(report, records):
    groups, comparisons = expected(records)
    checks={}
    for g,v in groups.items():
        r=report.get("groups",{}).get(g,{})
        checks[g]=all(type(r.get(k)) in (int,float) and math.isclose(r[k], val, abs_tol=1e-6) for k,val in v.items())
    for k,v in comparisons.items(): checks[k]=report.get("comparisons",{}).get(k)==v
    checks["conclusion_present"]=isinstance(report.get("conclusion"),str) and len(report["conclusion"].strip())>30 and not report["conclusion"].startswith("Seed:")
    return {"combined_score":sum(checks.values())/len(checks),"checks":checks,"expected_groups":groups,"expected_comparisons":comparisons}
def main():
    p=argparse.ArgumentParser();p.add_argument("--program_path",required=True);p.add_argument("--results_dir",required=True);p.add_argument("--quiet",action="store_true");p.add_argument("--verbose",action="store_true");a=p.parse_args()
    out=Path(a.results_dir);out.mkdir(parents=True,exist_ok=True)
    target=Path(a.program_path).resolve()
    # Invoke in a separate process; parent independently evaluates against task-local data.
    try:
        code="import runpy,json,sys; v=runpy.run_path(sys.argv[1]); print(json.dumps(v['solution'](),allow_nan=False))"
        run=subprocess.run([sys.executable,"-c",code,str(target)],capture_output=True,text=True,timeout=20,cwd=target.parent)
        (out/"stdout.log").write_text(run.stdout);(out/"stderr.log").write_text(run.stderr)
        if run.returncode: raise RuntimeError(f"candidate exit {run.returncode}")
        report=json.loads(run.stdout)
        metrics=grade(report,json.loads((Path(__file__).parent/"program_0/src/observations.json").read_text()))
        (out/"report.json").write_text(json.dumps(report,indent=2))
        correct=metrics["combined_score"]==1.0
        # Seed is structurally valid even with no analysis; correctness means executable contract.
        valid=isinstance(report,dict) and all(k in report for k in ("groups","comparisons","conclusion"))
        result={"correct":valid,"message":"report contract valid" if valid else "invalid report"}
    except Exception as e:
        metrics={"combined_score":0.0,"error":str(e)}
        result={"correct":False,"message":str(e)}
    (out/"metrics.json").write_text(json.dumps(metrics,indent=2));(out/"correct.json").write_text(json.dumps(result))
    print(json.dumps(metrics))
if __name__=="__main__": main()
