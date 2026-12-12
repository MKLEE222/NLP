"""Transfer primary; support panels separate. Ratios above one favor denominator.
C must beat A per vocabulary/job with full IDs, else keep A. D is plan replay only.
A scalar frozen; B detects then scalar; C detects then composes; D premarked.
One boolean optimization barrier in both B/C. Timing excludes audit and construction.
"""
import sys,statistics as st,math
from pathlib import Path
from collections import defaultdict
A,B,C,D,O='root_dual pair_b pair_c pair_d official_matched'.split()
print(__doc__)
seen={}
print('job panel docs online attempts hits mask_bytes build_ns A/B B/C A/C A/D O/C A_p95/C_p95')
for path in sorted(Path(sys.argv[1]).glob('*/*.log')):
 t=defaultdict(dict); cnt=[0,0,0];docs=set();build=[]
 for line in path.open():
  r=line.strip().split(',')
  if r[0]=='PAIR_BUILD':build=r[1:]
  if r[0]=='PAIR_DOC':docs.add(r[-1])
  if r[0]=='PAIR':
   for i,v in enumerate(r[1:]):cnt[i]+=int(v)
  if r[0]=='Q_TIME':
   _,s,v,d,i,a,n=r
   assert a not in t[d,int(i)]
   t[d,int(i)][a]=int(n)
 assert docs and set(t)=={(d,i) for d in docs for i in range(9)}
 assert all(set(x)=={A,B,C,D,O} for x in t.values())
 assert seen.setdefault(path.name,cnt)==cnt
 def med(d,x,y):return st.median(t[d,i][x]/t[d,i][y] for i in range(9))
 def ratio(x,y):
  q=[med(d,x,y) for d in docs]
  return f'{st.geometric_mean(q):.4f}({sum(v>1 for v in q)})'
 def p95(a):return sorted(x[a] for x in t.values())[math.ceil(.95*len(t))-1]
 print(path.parent.name,path.name,len(docs),*cnt,*build,*(ratio(x,y) for x,y in [(A,B),(B,C),(A,C),(A,D),(O,C)]),round(p95(A)/p95(C),4))
