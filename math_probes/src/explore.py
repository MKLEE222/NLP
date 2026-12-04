import collections as C,itertools as I, pathlib,sysconfig,regex,heapq

def M(s,r):
 a,b=r; out=[]; i=0
 while i<len(s):
  if i+1<len(s) and s[i]==a and s[i+1]==b:out.append(a+b);i+=2
  else:out.append(s[i]);i+=1
 return tuple(out)
def rel(r,s):
 a,b=r;c,d=s
 return b==c or d==a, a+b in s or c+d in r
V=['a','b','aa','ab','ba','bb'];seqs=[p for n in range(1,4) for p in I.product(V,repeat=n)];counts=C.Counter()
for r,s in I.combinations(I.product(V,repeat=2),2):
 predicted=not any(rel(r,s));actual=all(M(M(x,r),s)==M(M(x,s),r) for x in seqs);counts[predicted,actual]+=1
print('small',counts,flush=True)
root=pathlib.Path(sysconfig.get_path('stdlib')); names=['argparse.py','ast.py','inspect.py','difflib.py','functools.py','typing.py','dataclasses.py','enum.py','statistics.py'];files=[root/n for n in names];pat=regex.compile(r"'(?:[sdmt]|ll|ve|re)| ?\p{L}+| ?\p{N}+| ?[^\s\p{L}\p{N}]+|\s+(?!\S)|\s+")
train='\n'.join(f.read_text() for f in files[:4]); freq=C.Counter(tuple(bytes([b]) for b in w.encode()) for w in pat.findall(train));rules=[];outputs=set(bytes([i]) for i in range(256))
for _ in range(512):
 pairs=C.Counter()
 for s,n in freq.items():
  for r in zip(s,s[1:]):
   if r[0]+r[1] not in outputs:pairs[r]+=n
 r,n=pairs.most_common(1)[0];rules.append(r);outputs.add(r[0]+r[1]);new=C.Counter()
 for s,n in freq.items():new[M(s,r)]+=n
 freq=new
n=len(rules);adj=[[] for _ in rules];indeg=[0]*n;depth=[1]*n;stats=C.Counter()
for i,r in enumerate(rules):
 for j in range(i+1,n):
  ov,gen=rel(r,rules[j]);stats[ov,gen]+=1
  if ov or gen:adj[i].append(j);indeg[j]+=1;depth[j]=max(depth[j],depth[i]+1)
h=[-i for i in range(n) if not indeg[i]];heapq.heapify(h);order=[]
while h:
 i=-heapq.heappop(h);order.append(i)
 for j in adj[i]:
  indeg[j]-=1
  if not indeg[j]:heapq.heappush(h,-j)
print('graph',n,stats,'depth',max(depth),'moved',sum(i!=j for i,j in enumerate(order)),'train bytes',len(train.encode()),flush=True)
rank={r:i for i,r in enumerate(rules)};alt={rules[i]:j for j,i in enumerate(order)}
def enc(w,rank):
 s=tuple(bytes([b]) for b in w.encode())
 while len(s)>1:
  candidates=[r for r in zip(s,s[1:]) if r in rank]
  if not candidates:break
  s=M(s,min(candidates,key=rank.__getitem__))
 return s
words=C.Counter(w for f in files[4:] for w in pat.findall(f.read_text()));bad=[w for w in words if enc(w,rank)!=enc(w,alt)]
print('holdout pieces',sum(words.values()),'unique',len(words),'bytes',sum(len(w.encode())*k for w,k in words.items()),'bad',len(bad),flush=True)
