"""One platform, warm primary receipts only."""
import csv, sys, statistics
from pathlib import Path
import numpy as np

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

import hashlib, json
from decimal import Decimal as D, getcontext
getcontext().prec=70
path, lock, digest = sys.argv[1:]
raw=Path(lock).read_bytes()
check(hashlib.sha256(raw).hexdigest()==digest,"wrong preregistered lock")
cfg=json.loads(raw)
a,b=cfg["A"],cfg["B"]
arms=cfg["arms"]
check(len(set(arms))==len(arms) and all(isinstance(k,str) and k.strip() for k in arms)
      and {"D",a,b}<=set(arms) and b=="pristine_matched","arm binding")
refs = list(dict.fromkeys([a,b]))
check('D' not in refs and all(refs), 'bad arms')
with Path(__file__).with_name('groups.csv').open(encoding='utf-8-sig') as h:
    groups = {(r['source'],r['group']):set() for r in csv.DictReader(h)}
voc = ['cl100k_base','o200k_base']
times, platforms = {}, set()
with open(path,encoding='utf-8-sig') as h:
    for r in csv.DictReader(h):
        check(r["platform"]==cfg["platform"] and r["platform"].strip() and r["arm"] in arms,"platform/arm")
        check(None not in r,"extra fields")
        g = r['source'],r['group']
        c,v,p,i,t = r['cluster'],r['vocab'],int(r['process']),int(r['round']),int(r['ns'])
        platforms.add(r['platform'])
        check(c and v in voc and p in (1,2) and 1<=i<=9 and 0<t<=60000000000,'invalid row')
        groups[g].add(c)
        key = c,v,p,i,r['arm']
        check(key not in times,'duplicate')
        times[key] = t
check(len(platforms)==1 and all(platforms),'platform')
check(all(len(s)==64 for s in groups.values()) and len(set.union(*groups.values()))==384,'clusters')
check(len(times)==13824*len(arms),"incomplete panel")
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

# Signed log comparisons in 70-digit arithmetic for critical boundaries.
def verify(j):
    from fractions import Fraction
    rng2=np.random.default_rng(20261214)
    draws=[D(0)]*10000
    totals=[D(0),D(0)]
    slow=[[],[]]
    for (src,_),cs in groups.items():
        den=512 if src=="S1" else 256
        vals=[]
        for c in sorted(cs):
            pair=[]
            for k,v in enumerate(voc):
                z=sum((D(q.numerator)/q.denominator).ln() for q in (
                    statistics.median(Fraction(times[c,v,p,i,refs[j]],times[c,v,p,i,"D"])
                                      for i in range(1,10)) for p in (1,2)))/2
                totals[k]+=z/den
                slow[k].append((-z).exp())
                pair.append(z)
            vals.append(sum(pair)/(2*den))
        ix=rng2.integers(64,size=(10000,64))
        for n,row in enumerate(ix.tolist()):
            draws[n]+=sum(vals[i] for i in row)
    draws.sort()
    lower=draws[249]/40+draws[250]*39/40
    tail=max(sorted(x)[363]*D(".15")+sorted(x)[364]*D(".85") for x in slow)
    print("critical review",refs[j],lower,totals,tail)
    # Unresolved strict ties cannot pass. Inclusive ambiguous cases need review.
    eps=D("1e-60")
    gain=sum(totals)/2-D("1.05").ln()
    margin=D("1.10")-tail
    return min(lower,*totals)>eps, min(gain,margin)>=-eps

decisions=[]
for j in range(len(refs)):
    margins=[ci[0,j]-1,*(per_vocab[:,j]-1),gm[j]-1.05,*(1.10-p95[:,j])]
    if min(map(abs,margins))<1e-11:
        decisions.append(verify(j))
    else:
        decisions.append((min(margins[:3])>0,min(margins[3:])>=0))
print("statistical criteria",all(x for x,y in decisions))
print("time budgets only; RSS checked separately",all(y for x,y in decisions))
