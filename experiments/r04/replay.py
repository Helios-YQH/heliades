"""Offline reproduction. Only execute reviewed archived programs, no network required."""
import gzip, json, shutil, subprocess, sys, tempfile
from pathlib import Path
from score import cost

root = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    wd = Path(tmp)
    for name in ('source.json','responses.jsonl','usage.jsonl','physics.jsonl'):
        (wd/name).write_bytes(gzip.decompress((root/(name+'.gz')).read_bytes()))
    for script, expected in [('score.py','results.txt'),('audit.py','audit.txt')]:
        actual = subprocess.check_output([sys.executable,root/script],cwd=wd,text=True)
        assert actual == (root/expected).read_text(), script
        print(actual)
    assert subprocess.check_output([sys.executable,root/"probe_status.py"],cwd=wd,text=True) == (root/"status.txt").read_text()
    if '--physics' in sys.argv:
        subprocess.run([sys.executable,root/'physics.py','--check'],cwd=wd,check=True)
    template = root.parents[1]/'tools/r02_fire/task'
    shutil.copytree(template, wd/'task')
    shutil.copy(wd/'observations.json',wd/'task/program_0/src')
    budget = cost(wd/'usage.jsonl')['estimate_cny']
    for arm in ('native','v3'):
        folder = root/arm
        ledger = cost(folder/'usage.jsonl')
        print(arm,ledger)
        assert ledger == json.loads((folder/'cost.json').read_text())['tokens_and_cost']
        budget += ledger['estimate_cny']
        if not (folder/'program.py').exists():
            print(arm,'no candidate')
            continue
        shutil.copy(folder/'program.py',wd)
        subprocess.run([sys.executable,wd/'task/evaluate.py','--program_path',wd/'program.py',
                        '--results_dir',wd/arm],cwd=wd,check=True)
        for name in ('metrics.json','report.json'):
            assert json.loads((wd/arm/name).read_text())==json.loads((folder/name).read_text())
    cached = root/'cached'
    for path in (cached/'first',cached):
        ledger = cost(path/'usage.jsonl')
        assert ledger == json.loads((path/'cost.json').read_text())['tokens_and_cost']
        budget += ledger['estimate_cny']
    trace = json.loads(gzip.decompress((cached/'trace.json.gz').read_bytes()))
    queries = [json.loads(x) for x in trace['queries.jsonl'].splitlines()]
    rows = json.loads((wd/'observations.json').read_text())
    index = {x['id']:x for x in rows}
    for q in queries:
        assert q['response'] == [index[key] for key in q['ids']]
    (wd/'catalog.json').write_text(json.dumps([{k:x[k] for k in ('id','domain','difficulty')} for x in rows]))
    shutil.copy(cached/'study.py',wd)
    (wd/'probe.py').write_text("import json\nrows={x['id']:x for x in json.load(open('observations.json'))}\ndef probe(ids):return [rows[k] for k in ids]\n")
    subprocess.run([sys.executable,'study.py'],cwd=wd,stdout=subprocess.DEVNULL,check=True)
    summary = json.loads((wd/'results.json').read_text())
    assert summary == json.loads((cached/'results.json').read_text())
    assert summary['correct']==174 and len(queries)>0
    print('Cached study OK. Metered API cost estimate, CNY',round(budget,8))
