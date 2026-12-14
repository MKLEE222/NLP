"""One platform, warm primary receipts only."""
import csv, sys, statistics
from pathlib import Path
import numpy as np

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

path, a, b = sys.argv[1:]
refs = list(dict.fromkeys([a,b]))
check('D' not in refs and all(refs), 'bad arms')
with Path(__file__).with_name('groups.csv').open(encoding='utf-8-sig') as h:
    groups = {(r['source'],r['group']):set() for r in csv.DictReader(h)}
voc = ['cl100k_base','o200k_base']
times, platforms = {}, set()
with open(path,encoding='utf-8-sig') as h:
    for r in csv.DictReader(h):
        g = r['source'],r['group']
        c,v,p,i,t = r['cluster'],r['vocab'],int(r['process']),int(r['round']),int(r['ns'])
        platforms.add(r['platform'])
        check(c and v in voc and p in (1,2) and 1<=i<=9 and t>0,'invalid row')
        groups[g].add(c)
        key = c,v,p,i,r['arm']
        check(key not in times,'duplicate')
        times[key] = t
check(len(platforms)==1 and all(platforms),'platform')
check(all(len(s)==64 for s in groups.values()) and len(set.union(*groups.values()))==384,'clusters')
rng = np.random.default_rng(20261214)
point, boot, docs = [], [], []
for (source,group),cs in groups.items():
    def effect(c,v,arm):
        return np.mean([statistics.median(np.log(times[c,v,p,i,arm]/times[c,v,p,i,'D'])
                        for i in range(1,10)) for p in (1,2)])
    x = np.array([[[effect(c,v,r) for r in refs] for v in voc] for c in sorted(cs)])
    docs.extend(x)
    weight = 1/(4 if source=='S1' else 2)/2
    point.append(weight*x.mean(0))
    boot.append(weight*x[rng.integers(64,size=(10000,64))].mean((1,2)))
    print(group, refs, np.exp(x.mean(0)))
per_vocab = np.exp(sum(point))
gm = np.exp(sum(point).mean(0))
ci = np.exp(np.quantile(sum(boot),[.025,.975],axis=0))
p95 = np.quantile(np.exp(-np.array(docs)),.95,axis=0)
print(platforms,refs,voc,'GM',gm,'CI',ci,'by vocab',per_vocab,'P95',p95)
print('statistical criteria',bool((ci[0]>1).all() and (per_vocab>1).all()))
print('time budgets only; RSS checked separately',bool((gm>=1.05).all() and (p95<=1.10).all()))
