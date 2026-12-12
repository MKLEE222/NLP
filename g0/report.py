from pathlib import Path
from collections import defaultdict
from statistics import median
import csv,sys
arms='tiktoken rust_gems byte_eager dense_a_eager q123_sentinel density_a1 density_root3 official_tokenize official_reuse official_matched official_flat pristine_matched pristine_tokenize'.split()
print('Time(ref)/time(density_root3); '+str(arms))
for path in sorted(Path(sys.argv[1]).glob('*/*.log')):
 t=defaultdict(dict)
 for r in csv.reader(path.open()):
  if r and r[0]=='Q_TIME':
   _,suite,v,doc,i,arm,ns=r
   assert arm not in t[doc,i]
   t[doc,i][arm]=int(ns)
 assert t and all(set(z)==set(arms) for z in t.values())
 g=defaultdict(list)
 for d in sorted({k[0] for k in t}):
  rr=[t[d,str(i)] for i in range(7 if suite=='calibration' else 9)]
  g[d.split('__')[0]].append([median(z[a]/z['density_root3'] for z in rr) for a in arms])
 for k,vv in g.items():print(path.parent.name,suite,v,k,len(vv),*[round(median(c),4) for c in zip(*vv)])
