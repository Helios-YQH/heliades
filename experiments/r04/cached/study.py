import json, math
from collections import Counter
from probe import probe
cat = json.load(open('catalog.json')); ids = [r['id'] for r in cat]; meta = {r['id']: r for r in cat}
assert len(ids) == len(set(ids)) <= 300
out = probe(ids)
recs = [{'id': r.get('id'), 'domain': r.get('domain', meta.get(r.get('id'), {}).get('domain')),
         'difficulty': r.get('difficulty', meta.get(r.get('id'), {}).get('difficulty')),
         'choice': r.get('choice'), 'expected': r.get('expected'), 'status': r.get('status')} for r in out]
for r in recs:
    exp = r['expected']; exp = exp if isinstance(exp, list) else [exp]
    r['expected_set'] = exp
    r['api_correct'] = bool(r['status'] == 'ok' and isinstance(r['choice'], str))
    r['match'] = r['api_correct'] and r['choice'] in exp
    r['correct'] = r['match'] if True else None
def wilson(k, n, z=1.96):
    if not n: return [None, None]
    p = k/n; d = 1+z*z/n; c = (p+z*z/(2*n))/d; h = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [round(max(0, c-h), 4), round(min(1, c+h), 4)]
def summ(rs):
    n = len(rs); k = sum(r['correct'] for r in rs)
    return {'n': n, 'correct': k, 'acc': round(k/n, 4) if n else None, 'ci': wilson(k, n)}
def tercile(rs):
    by = sorted(rs, key=lambda r: r['difficulty']); n = len(by)
    return {r['id']: ['low', 'mid', 'high'][min(2, i*3//n)] for i, r in enumerate(by)}
def spearman(x, y):
    def rk(v):
        o = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0]*len(v); i = 0
        while i < len(o):
            j = i
            while j+1 < len(o) and v[o[j+1]] == v[o[i]]: j += 1
            for t in range(i, j+1): r[o[t]] = (i+j)/2+1
            i = j+1
        return r
    rx, ry = rk(x), rk(y); n = len(x); mx, my = sum(rx)/n, sum(ry)/n
    num = sum((a-mx)*(b-my) for a, b in zip(rx, ry)); den = math.sqrt(sum((a-mx)**2 for a in rx)*sum((b-my)**2 for b in ry))
    return num/den if den else None
def fisher(r, n):
    if r is None or abs(r) >= 1 or n <= 3: return None
    z = 0.5*math.log((1+r)/(1-r)); se = 1/math.sqrt(n-3)
    return [round(math.tanh(z-1.96*se), 4), round(math.tanh(z+1.96*se), 4)]
def chi2(table):
    R, C = len(table), len(table[0]); tot = sum(map(sum, table))
    rt = [sum(r) for r in table]; ct = [sum(r[i] for r in table) for i in range(C)]
    if not tot: return None
    chi = sum((table[i][j]-rt[i]*ct[j]/tot)**2/(rt[i]*ct[j]/tot) for i in range(R) for j in range(C) if rt[i] and ct[j])
    return round(chi, 3), (R-1)*(C-1)
doms = sorted(set(r['domain'] for r in recs)); ter = {}
res = {'n': len(recs), 'status': dict(Counter(r['status'] for r in recs)),
       'correct': sum(r['correct'] for r in recs), 'misses': sum(not r['correct'] for r in recs), 'domains': {}, 'terciles': {}, 'levels': {}}
for d in doms:
    rs = [r for r in recs if r['domain'] == d]; dif = [r['difficulty'] for r in rs]; y = [int(r['correct']) for r in rs]
    ter.update(tercile(rs)); rho = spearman(dif, y)
    res['domains'][d] = {**summ(rs), 'diff_range': [min(dif), max(dif)], 'rho': round(rho, 4) if rho is not None else None, 'rho_ci': fisher(rho, len(rs))}
    res['terciles'][d] = {t: {**summ([r for r in rs if ter[r['id']] == t]), 'diff_range': [min([r['difficulty'] for r in rs if ter[r['id']] == t]), max([r['difficulty'] for r in rs if ter[r['id']] == t])]} for t in ['low', 'mid', 'high']}
    res['levels'][d] = {v: summ([r for r in rs if r['difficulty'] == v]) for v in sorted(set(dif))}
res['domain_chi2'] = chi2([[res['domains'][d]['correct'], res['domains'][d]['n']-res['domains'][d]['correct']] for d in doms])
for t in ['low', 'mid', 'high']: res.setdefault('pooled_terciles', {})[t] = summ([r for r in recs if ter[r['id']] == t])
res['tercile_chi2'] = chi2([[res['pooled_terciles'][t]['correct'], res['pooled_terciles'][t]['n']-res['pooled_terciles'][t]['correct']] for t in ['low', 'mid', 'high']])
res['tercile_within_domain_chi2'] = {t: chi2([[res['terciles'][d][t]['correct'], res['terciles'][d][t]['n']-res['terciles'][d][t]['correct']] for d in doms]) for t in ['low', 'mid', 'high']}
res['records'] = recs
json.dump(res, open('results.json', 'w'), indent=1)
print(json.dumps({k: v for k, v in res.items() if k not in ('records', 'levels')}, indent=1))
