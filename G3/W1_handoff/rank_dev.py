"""DEV-only receipt validator and ranking calculator. No encoder or G3 input access."""
import csv,sys,hashlib,math,statistics
from pathlib import Path
from synthetic import arms,order,vs
def require(ok,label):
 if not ok: raise ValueError(label)
def rank(path):
 keys={r['doc']:r for r in csv.DictReader(open(Path(__file__).with_name('dev_panel.csv')))}
 require(len(keys)==80 and {x['group'] for x in keys.values()}==set('N1 N2 N3 N4 C1 C2'.split()),'panel')
 t={}
 with open(path) as h:
  rows=csv.DictReader(h)
  require(rows.fieldnames=='platform source group cluster doc vocab process round arm ns'.split(),'DEV header only')
  for p,v,d,i,aa in order(keys):
   for a in aa:
    r=next(rows);g=keys[d]['group']
    require([r[j] for j in rows.fieldnames[:-1]]==['DEV','S1' if g.startswith('N') else 'S2',g,keys[d]['cluster'],d,v,str(p),str(i),a],'missing row, duplicate, or order')
    n=int(r['ns']);require(0<n<=60000000000,'timeout');t[d,v,p,i,a]=n
  require(next(rows,None) is None,'extra row')
 require(len(t)==len(keys)*36*len(arms),'coverage')
 # Integer products at a common rational weight allow exact ties without float comparison.
 from fractions import Fraction as F
 weights={}
 for d,r in keys.items():
  g=r['group'];c=r['cluster']
  docs=[x for x in keys.values() if x['group']==g]
  weights[d]=F(1,(8 if g.startswith('N') else 4)*len(set(x['cluster'] for x in docs))*sum(x['cluster']==c for x in docs))
 require(sum(weights.values())==1,'weights')
 denom=math.lcm(*(w.denominator for w in weights.values()))
 score={}
 for a in arms:
  product=F(1)
  for d in keys:
   for v in vs:
    for p in (1,2):
     m=statistics.median(F(t[d,v,p,i,a],t[d,v,p,i,'D']) for i in range(1,10))
     product*=m**int(weights[d]*denom)
  score[a]=product
 for a in sorted(arms,key=lambda a:(score[a],a)):
  y=score[a];print(a,math.exp((math.log(y.numerator)-math.log(y.denominator))/(4*denom)))
 print('provisional external plus prior deployable controls, Mask3 internal only',min((score[a],a) for a in arms if a not in ['D','mask'])[1])
if __name__=='__main__':rank(sys.argv[1])
