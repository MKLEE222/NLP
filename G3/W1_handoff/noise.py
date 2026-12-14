# Only within-cell repeated noise. No missing-group imputation.
from pathlib import Path
import csv,sys,numpy as np,itertools as it
panel={r['doc']:r for r in csv.DictReader(open(Path(__file__).with_name('dev_panel.csv')))}
root=Path(sys.argv[1])
refs=['pristine_matched','mask3']
print('Paired log effects. Refs:',refs)
for v in ['cl100k_base','o200k_base']:
 panels=[]
 for p in [1973,2099,2341]:
  t={}
  for l in (root/f'{v}.{p}.log').read_text().splitlines():
   if not l.startswith('Q_TIME,'):continue
   _,_,vv,d,i,a,x=l.split(',')
   if d not in panel:continue
   assert vv==v and (d,int(i),a) not in t
   t[d,int(i),a]=int(x)
  docs=sorted({k[0] for k in t})
  panels.append({d:[np.median([np.log(t[d,i,a]/t[d,i,'d4']) for i in range(9)]) for a in refs] for d in docs})
 assert all(set(u)==set(docs) for u in panels)
 for g in ['N1','N2','N3','N4','C1','C2']:
  keys=[d for d in docs if panel[d]['group']==g]
  if not keys:print(v,g,'missing');continue
  x=np.array([[u[d] for d in keys] for u in panels])
  z=np.stack([x[i]-x[j] for i,j in it.combinations(range(3),2)])
  print(v,g,len(keys),'RMS log SD',np.sqrt((z**2).mean((0,1))/2))
# algebraic sensitivity only: 4*1/8^2 + 2*1/4^2 = 3/16
k=1.95996398454*np.sqrt(3/16/64)
print('max homogeneous SD for 5% half-width',np.log(1.05)/k)
for sd in [.2,.4,.5,.6]:print('assumed cluster log SD',sd,'half-width factor',np.exp(k*sd))
