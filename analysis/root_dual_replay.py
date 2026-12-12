"""python3 replay.py quotient-results-401.zip quotient-results-973.zip"""
import sys,zipfile,json,hashlib
from statistics import median,geometric_mean
from collections import Counter,defaultdict
A,B,C,D,O='density_a1 a1_dual density_root3 root_dual official_matched'.split()
pairs=[(B,D),(C,D),(O,D),(O,B),(A,B),(A,C),(B,C),(O,C)]
seen={}
rows=[]
def trace(k,s,r,h):
 n=len(s)
 assert len(r)==n+1 and not r[0]
 chain=[];p=n
 while p:
  chain.append(p)
  assert 0<s[p-1]<=p
  p-=s[p-1]
 dep=set(chain)
 for i in range(n,0,-1):
  assert all(0<j<i for j in r[i])
  if i in dep:dep.update(r[i])
 return chain,Counter(pieces=1,n=n,output=len(chain),closure=len(dep),outside=n-len(dep),
   outside_online=sum(i not in dep for i in range(k+1,n+1)),reads=sum(map(len,r)),search=len(h),seed=k)
def graph(k,s,r,chain,dual,forest):
 widths=Counter()
 def node(label,*parents):
  depth,counts=max(parents,key=lambda p:p[0],default=(0,Counter()))
  widths[depth+1]+=1
  return depth+1,counts+Counter({label:1})
 seed=node('S') if k else (0,Counter())
 f=[seed]*(k+1);ac=seed
 for i in range(k+1,len(s)+1):
  if not forest:ac=node('A',ac)
  f.append(node('F',ac,*(f[j] for j in r[i])))
 if not forest:
  if dual:f=[None]+[node('M',x) for x in f[1:]]
  out=(0,Counter())
  for i in chain:out=node('O',out,f[i])
 else:out=max(f,key=lambda p:p[0])
 d,c=out
 return Counter(W=sum(widths.values()),D=d,peak=max(widths.values()),**c)
for fn in sys.argv[1:]:
 z=zipfile.ZipFile(fn)
 print(fn,hashlib.sha256(open(fn,'rb').read()).hexdigest())
 for name in sorted(z.namelist()):
  if not name.endswith('.log') or 'calibration' in name:continue
  job,panel=name.split('/')
  data=z.read(name).decode().splitlines()
  times=defaultdict(dict);a=defaultdict(Counter);docs=set();ix=0;sig=hashlib.sha256()
  for line in data:
   if line.startswith('Q_TIME,'):
    _,suite,v,doc,i,arm,t=line.split(',')
    assert arm not in times[doc,int(i)]
    times[doc,int(i)][arm]=int(t)
   if line.startswith('DAG_DOC,'):
    assert ix%3==0
    cur=line.split(',')[-1];docs.add(cur)
   if line.startswith(('DAG_DOC,','DAG|')):sig.update((line+'\n').encode())
   if not line.startswith('DAG|') or panel in seen:continue
   _,m,k,s,r,h=line.split('|');k=int(k)
   assert int(m)==ix%3
   ix+=1
   s,r,h=map(json.loads,(s,r,h))
   if m=='0':ref=s
   assert s==ref
   chain,metrics=trace(k,s,r,h)
   a[m]+=metrics
   for mode in (['dual','forest'] if m=='0' else ['single','dual','forest']):
    a[m+mode]+=graph(k,s,r,chain,mode=='dual',mode=='forest')
  assert set(times)=={(d,i) for d in docs for i in range(9)}
  assert all(len(t)==13 for t in times.values())
  if panel in seen:assert seen[panel]==sig.digest()
  else:
   seen[panel]=sig.digest()
   for m,c in a.items():print('graph',panel,m,dict(c))
  for d in sorted(docs):
   rr=[times[d,i] for i in range(9)]
   rows.append((panel,job,d,[median(t[x]/t[y] for t in rr) for x,y in pairs],median((t[B]-t[D])-(t[A]-t[C]) for t in rr)))
assert len(rows)==4*(32+24+16+12)
print(pairs)
for panel,job in sorted(set((p,j) for p,j,*_ in rows)):
 sub=[x for x in rows if x[:2]==(panel,job)]
 print('time',panel,job,len(sub),*[f'{geometric_mean(col):.4f}({sum(t>1 for t in col)})' for col in zip(*(x[3] for x in sub))],median(x[4] for x in sub))
