"""Post-hoc test: change only the derived flag for two off-menu answers."""
from pathlib import Path
import json, tempfile, shutil, subprocess, sys
root = Path(__file__).resolve().parent
rows = json.loads(Path('observations.json').read_text())
ids = [r['id'] for r in rows if r['status']=='not_offered' and r['choice'] in r['expected']]
assert ids == ['Logic-Q-17','Logic-Q-73']
for row in rows:
    if row['id'] in ids:
        assert not row['correct']
        row['correct'] = True
with tempfile.TemporaryDirectory() as tmp:
    dest = Path(tmp)
    (dest/'observations.json').write_text(json.dumps(rows))
    for arm in ('native','v3'):
        shutil.copy(root/arm/'program.py',dest)
        report = json.loads(subprocess.check_output([sys.executable,'-B','-c',
                'import json,program;print(json.dumps(program.solution()))'],cwd=dest))
        actual = sum(x['correct'] for x in report['groups'].values())
        print(arm, ids, 'reference_total', 174, 'reported_after_injection', actual)
