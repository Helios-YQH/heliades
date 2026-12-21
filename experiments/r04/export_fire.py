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
