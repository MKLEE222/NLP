import csv,sys,statistics as st
from pathlib import Path
from collections import defaultdict
d=Path(sys.argv[1]); cells=defaultdict(list)
for f in sorted(d.glob('*base.*.csv')):
 t=defaultdict(lambda:defaultdict(list)); checked=False
 for row in csv.reader(f.open()):
  if row[0]=='CHECK': checked=int(row[3])==0
  if row[0]=='TIME':t[row[2]][row[4]].append(int(row[5]))
 assert checked and len(t)==16
 for name,arms in t.items():
  assert len(arms)==4 and all(len(vals)==5 for vals in arms.values())
  cells[f.name.split('.')[0],name].append({m:st.median(vals) for m,vals in arms.items()})
for v in sorted({v for v,n in cells}):
 for mode in ['flat_fused','half_paper','forward_paper']:
  by=defaultdict(list)
  for (vv,n),p in cells.items():
   if vv!=v:continue
   r=[s['icml']/s[mode] for s in p];by[n.split('__')[1]].append((st.median(r),min(r)>1))
  print(v,mode,[(k,round(st.median(s for s,_ in a),3),sum(x for _,x in a)) for k,a in by.items()])
