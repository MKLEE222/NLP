import csv,sys
from collections import defaultdict
from statistics import median
from pathlib import Path
r=defaultdict(list)
for p in map(Path,sys.argv[1:]):
 for row in csv.reader(p.open()):
  trace,group,*values=row
  nums=list(map(int,values)); assert len(nums)==17,nums
  r[p.stem,group].append((trace,nums))
for key,raw in sorted(r.items()):
 rows=[n for _,n in raw]
 # txn, piece, old len, new len, shared, exact, actual, old0, new0,
 # old_cut, new_cut, suffix IDs, overlap, bilateral calls/bytes, eager ns, copy ns.
 win=[n for n in rows if 0<=n[5]<n[4]]
 outs=[n for n in rows if n[6]<n[4]]
 timed=[n for n in win if n[16]>0]
 print(*key,'pairs',len(rows),'traces',len({t for t,_ in raw}),
       'useful',len(win),'actual-useful',len(outs),
       'raw-suffix',sum(n[4] for n in rows),'saved-feeds',sum(n[4]-n[5] for n in win),
       'saved-ids-reused',sum(n[11] for n in win),
       'bilateral-calls',sum(n[13] for n in rows),'bilateral-read-bytes',sum(n[14] for n in rows),
       'bilateral-overlap-bytes',sum(n[12] for n in rows),'overlap-cases',sum(n[12]>0 for n in rows),
       'exact-lag-median',median(n[5]-n[6] for n in win) if win else '-',
       'saved-feeds-median',median(n[4]-n[5] for n in win) if win else '-',
       'speed-median',round(median(n[15]/n[16] for n in timed),3) if timed else '-')
