"""Produce FIRE convention log files from archived arm outputs. Does not run a judge."""
import gzip, json, sys
from pathlib import Path
base = Path(__file__).resolve().parent
for arm in ('native','v3'):
    path = base/arm
    meta = json.loads((path/'cost.json').read_text())
    dest = Path(sys.argv[1])/arm/'deepseek-flash'/'questbench'/str(meta['start'])
    dest.mkdir(parents=True,exist_ok=True)
    with (dest/'log.log').open('x') as f:
        print(f'agent_id: {arm}\ntask_id: questbench\nllm_model: deepseek-flash\n'+'='*40,file=f)
        print('Adapted one-model study with host-collected observations.', file=f)
        print((base/'PLAN.md').read_text(),file=f)
        for row in json.loads(gzip.decompress((path/'trace.json.gz').read_bytes())):
            print(row['file'],file=f)
            print(row['content'],file=f)
        report = json.loads((path/'report.json').read_text())
        print(json.dumps({'result':report['conclusion']}),file=f)
cached = base/'cached'
stamp = str(json.loads((cached/'cost.json').read_text())['start'])
dest = Path(sys.argv[1])/'cached'/'deepseek-flash'/'questbench'/stamp
dest.mkdir(parents=True,exist_ok=True)
with (dest/'log.log').open('x') as f:
    print('agent_id: cached\ntask_id: questbench\nllm_model: deepseek-flash\n'+'='*40,file=f)
    print('Adapted study. Subject responses were collected in advance.',file=f)
    for attempt in (cached/'first',cached):
        print((attempt/'prompt.md').read_text(),file=f)
        events = json.loads(gzip.decompress((attempt/'trace.json.gz').read_bytes()))
        print(events['trace.log'],file=f)
    print(json.dumps({'result':(cached/'report.md').read_text()}),file=f)
