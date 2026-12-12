from pathlib import Path
import sys,statistics as st,math,re,collections
for p in sorted(Path(sys.argv[1]).glob('*/*.log')):
 t=collections.defaultdict(dict); rows=[]
 for l in p.open():
  if l.startswith("METER,"):rows.append(list(map(int,re.findall(r'\d+',l))))
  if l.startswith("Q_TIME,"):
   _,s,v,d,i,a,n=l.strip().split(',')
   t[d,int(i)][a]=int(n)
 docs=sorted({d for d,i in t})
 assert len(rows)==len(docs)>0 and len(t)==9*len(docs)
 A,B,P,O='root_dual a1_dual pristine_matched official_matched'.split()
 def rat(x,y):
  q=[st.median(t[d,i][x]/t[d,i][y] for i in range(9)) for d in docs]
  return f'{st.geometric_mean(q):.4f}({sum(z>1 for z in q)})'
 def tail(x):return sorted(z[x] for z in t.values())[math.ceil(.95*len(t))-1]
 print("TIME",p.parent.name,s,v,len(docs),*(rat(x,y) for x,y in [(P,A),(P,B),(B,A),(O,A),(O,B),('density_a1',A),('density_root3',A)]),round(tail(A)/tail(P),4),round(tail(B)/tail(P),4))
 if s=='transfer':
  print("CPU",p.parent.name,(p.parent/'cpu.txt').read_text().strip())
  print("STAGES",p.parent.name,v,*[sum(x) for x in zip(*rows)],len(rows))
  for d in docs:
   print("CELL",p.parent.name,v,d,*(round(st.median(math.log(t[d,i][P]/t[d,i][a]) for i in range(9)),6) for a in [A,B,O,'density_a1','density_root3']))
