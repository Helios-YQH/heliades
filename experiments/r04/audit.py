"""Offline diagnostics. Do not change the primary scoring rule."""
import json
from pathlib import Path
samples = json.loads(Path('source.json').read_text())
observed = json.loads(Path('observations.json').read_text())
assert len({str(x['request']) for x in samples}) == len(samples) == 300
for item, row in zip(samples, observed, strict=True):
    assert item['id'] == row['id']
    options = json.loads(item['request']['messages'][0]['content'].rsplit('Options: ', 1)[1])
    row['partial'] = bool(set(row['expected']) - set(options))
    row['reference_only'] = row['choice'] in row['expected']
    row['random'] = sum(q in row['expected'] for q in options)/len(options)
    if row['status'] != 'ok':
        print(row['id'], row['status'], row['choice'], 'in_reference', row['reference_only'])
for d in sorted(set(r['domain'] for r in observed)):
    for b in ['low', 'high']:
        rows = [r for r in observed if r['domain']==d and r['band']==b]
        clean = [r for r in rows if not r['partial']]
        print(d, b, 'random_expected_accuracy', round(sum(x['random'] for x in rows)/len(rows),4),
              'partial_labels',len(rows)-len(clean),'fully_offered_correct/n',sum(x['correct'] for x in clean),len(clean))
