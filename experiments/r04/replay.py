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
    print('Estimated API cost, CNY', round(budget,8))
