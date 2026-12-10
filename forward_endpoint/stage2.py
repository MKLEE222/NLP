import csv,sys
from pathlib import Path
from statistics import median as med
from collections import defaultdict
cells=defaultdict(list)
for f in Path(sys.argv[1]).glob('*.csv'):
 groups=defaultdict(lambda:defaultdict(list));check=False
 for r in csv.reader(f.open()):
  if r[0]=='CHECK': check=r[3]=='0'
  if r[0]=='TIME':groups[r[2]][r[4]].append(int(r[5]))
 assert check and len(groups)==16
 for n,a in groups.items():
  assert len(a)==11 and all(len(t)==5 for t in a.values())
  cells[f.name.split('.')[0],n].append({k:med(t) for k,t in a.items()})
for v in ['cl100k_base','o200k_base']:
 for ref,arm in [('icml','half_paper'),('flat_fused','half_flat'),('icml','half_flat'),('best','half_paper')]:
  u=defaultdict(list)
  for (vv,n),p in cells.items():
   if vv!=v: continue
   assert len(p)==3
   r=[(min(t[k] for k in t if not k.startswith('half')) if ref=='best' else t[ref])/t[arm] for t in p]
   u[n.split('__')[1]].append((med(r),min(r)>1))
  print(v,ref,arm,[(k, round(med(r for r,_ in a),3),sum(r>1 for r,_ in a),sum(z for _,z in a)) for k,a in sorted(u.items())])
