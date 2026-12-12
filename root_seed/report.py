from statistics import median
from pathlib import Path
from collections import defaultdict
import csv
for p in sorted(Path('logs').glob('*/*.log')):
 t=defaultdict(dict)
 for r in csv.reader(p.open()):
  if r and r[0]=='Q_TIME':
   _,suite,v,doc,rnd,arm,ns=r
   t[doc,int(rnd)][arm]=int(ns)
 assert t
 groups=defaultdict(list)
 for doc in sorted({d for d,i in t}):
  rows=[a for (d,i),a in t.items() if d==doc]
  assert len(rows)==(7 if suite=='calibration' else 9) and all(len(a)==18 for a in rows)
  groups[doc.split('__')[0]].append([median(a[b]/a[c] for a in rows) for b,c in [('q123_sentinel','root2'),('q123_sentinel','root3'),('root2','root3'),('a1_moore_only','moore_root2'),('a1_moore_only','moore_root3')]])
 for k,g in groups.items(): print(p.parent.name,suite,v,k,len(g),*[round(median(z),4) for z in zip(*g)])
