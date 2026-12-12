import sys,statistics as st,math
from pathlib import Path
from collections import defaultdict
A,B,C,O='root_dual detect emit official_matched'.split()
print('job panel docs misses shape hit build_ns A/B B/C A/C O/C p95A/C')
for path in sorted(Path(sys.argv[1]).glob('*/*.log')):
 t=defaultdict(dict); cnt=[0,0,0];docs=set();build=[]
 for line in path.open():
  r=line.strip().split(',')
  if r[0]=='SPLIT_BUILD':build=r[1:]
  if r[0]=='SPLIT_DOC':docs.add(r[-1])
  if r[0]=='HIT':
   cnt[0]+=1;cnt[1]+=int(r[2]);cnt[2]+=int(r[3])
  if r[0]=='Q_TIME':
   _,s,v,d,i,a,n=r
   assert a not in t[d,int(i)]
   t[d,int(i)][a]=int(n)
 assert docs and set(t)=={(d,i) for d in docs for i in range(9)}
 assert all(set(x)=={A,B,C,O} for x in t.values())
 def ratio(x,y):
  q=[st.median(t[d,i][x]/t[d,i][y] for i in range(9)) for d in docs]
  return f'{st.geometric_mean(q):.4f}({sum(v>1 for v in q)})'
 def p95(a):return sorted(x[a] for x in t.values())[math.ceil(.95*len(t))-1]
 print(path.parent.name,path.name,len(docs),*cnt,*build,*(ratio(x,y) for x,y in [(A,B),(B,C),(A,C),(O,C)]),round(p95(A)/p95(C),4))
