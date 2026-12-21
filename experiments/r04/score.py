"""Offline exact-match replay. Never executes candidate code."""
import json, collections
from pathlib import Path
def lines(path):
    return [json.loads(s) for s in Path(path).read_text().splitlines()]
def cost(path):
    data=lines(path)
    usage=collections.Counter()
    for x in data:
        u=x.get('usage') or {}
        for k in ('prompt_cache_hit_tokens','prompt_cache_miss_tokens','completion_tokens','prompt_tokens'):
            usage[k]+=u.get(k,0)
    usage.update(dict(calls=sum(x['event']=='request' for x in data),
                      metered=sum(bool(x.get('usage')) for x in data)))
    usage['estimate_cny']=(.02*usage['prompt_cache_hit_tokens']+usage['prompt_cache_miss_tokens']+4*usage['completion_tokens'])/1e6
    return dict(usage)
if __name__=='__main__':
    samples=json.loads(Path('source.json').read_text())
    results=lines('responses.jsonl')
    lookup={x['id']:x for x in results}
    assert len(lookup)==len(samples)==len(results)==300
    out=[]
    for x in samples:
        a=lookup[x['id']]
        assert a['request']==x['request']
        opts=json.loads(a['request']['messages'][0]['content'].rsplit('Options: ',1)[1])
        assert set(opts)&set(x['expected'])
        try:
            choice=json.loads(a['response']['choices'][0]['message']['content'])['choice']
            status='ok' if choice in opts else 'not_offered'
        except (ValueError,TypeError,KeyError,IndexError):
            choice=None
            status='parse' if 'response' in a else 'transport'
        out.append(dict(id=x['id'],domain=x['id'].rsplit('-',1)[0],difficulty=x['difficulty'],
                        band=x['band'],expected=x['expected'],choice=choice,status=status,
                        correct=status=='ok' and choice in x['expected']))
    Path('observations.json').write_text(json.dumps(out,indent=2))
    totals=[]
    for domain in sorted(set(x['domain'] for x in out)):
        sub=[x for x in out if x['domain']==domain]
        totals.append(sum(x['correct'] for x in sub)/len(sub))
        for band in ('low','high','all'):
            rows=[x for x in sub if band=='all' or x['band']==band]
            print(domain,band,sum(x['correct'] for x in rows),len(rows))
    print('micro',sum(x['correct'] for x in out),'macro',sum(totals)/3,collections.Counter(x['status'] for x in out))
    print('elapsed_s',max(x['end'] for x in results)-min(x['start'] for x in results),cost('usage.jsonl'))
