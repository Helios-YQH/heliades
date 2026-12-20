"""Archive the traces, not OpenCode credentials, node dependencies or full HOME."""
import json, os, sqlite3, sys, tarfile
from pathlib import Path
root=Path.cwd()
f=root/'fire-work'
run=Path(sys.argv[1])
out=Path(sys.argv[2])
key=Path(os.environ['R02_KEY_FILE']).read_bytes().strip()
assert key
def clean(b):
    if key in b: raise ValueError('Secret present; do not publish')
    return b
import io
with tarfile.open(out,'w:gz') as tar:
    def add_bytes(name,b):
        clean(b)
        info=tarfile.TarInfo(name); info.size=len(b)
        tar.addfile(info,io.BytesIO(b))
    def add_dir(src,prefix):
        for cur, dirs, files in os.walk(src):
            dirs[:]=[d for d in dirs if d not in {'node_modules','.git','__pycache__','.venv','venv','.cache'} and not (Path(cur)/d).is_symlink()]
            for file in sorted(files):
                p=Path(cur)/file
                if p.is_file() and not p.is_symlink() and p.suffix != '.pyc':
                    add_bytes(prefix+'/'+str(p.relative_to(src)),p.read_bytes())
    for name in ['probes.json','samples.json','probe-usage.jsonl','probe.log','proxy-probe.log']:
        add_bytes('probes/'+name,(f/'private'/name).read_bytes())
    add_dir(f/'private/seed-eval','seed-eval')
    for arm in ['native','v3']:
        add_dir(f/'log'/arm,arm+'/logs')
        db=sqlite3.connect(f'file:{f}/{arm}-home/.local/share/opencode/opencode.db?mode=ro',uri=True)
        db.row_factory=sqlite3.Row
        for t in ['message','part']:
            rows=[dict(r) for r in db.execute(f'SELECT * FROM {t} ORDER BY time_created,id')]
            add_bytes(arm+'/opencode_'+t+'.json',json.dumps(rows,ensure_ascii=False,indent=2).encode())
        db.close()
    add_dir(f/'native','native/workdir')
    add_dir(run,'v3/run')
