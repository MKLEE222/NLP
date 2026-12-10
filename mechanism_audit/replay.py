import csv,gzip,sys,math
from collections import defaultdict
from statistics import median
T=defaultdict(lambda:defaultdict(lambda:defaultdict(list))); N={}; P={}
for r in csv.reader(gzip.open(sys.argv[1],"rt")):
 if r[0]=="FILE": proc=r[1]
 if r[0]=="DOC": N[tuple(r[1:3])]=int(r[3])
 if r[0]=="PROFILE": P[tuple(r[1:3])]=list(map(int,r[3:]))
 if r[0]=="TIME": T[tuple(r[1:3])][proc][r[4]].append(int(r[5]))
w=csv.writer(sys.stdout); w.writerow("vocab doc processes ids repeat_over_misses icml_over_flat best_over_flat stable".split())
pairs=defaultdict(list)
for k,procs in sorted(T.items()):
 s=[]; b=[]
 for p,a in procs.items():
  t={i:median(j) for i,j in a.items()}; s.append(t["icml"]/t["flat_fused"]); b.append(min(t[i] for i in ("tiktoken","rust_gems","direct","memo_vec","memo_span","all_map","icml"))/t["flat_fused"])
 stable=len(s)>=2 and (min(s)>1 or max(s)<1)
 w.writerow([*k,len(s),N[k],round(P[k][6]/max(1,P[k][2]),5),round(median(s),5),round(median(b),5),stable])
 if stable:pairs[k[0]].append((k[1],N[k],median(s)))
for v,rows in pairs.items():
 c=[(a.split("__")[:2]!=b.split("__")[:2],abs(math.log(n/m)),a,b,x,y) for a,n,x in rows for b,m,y in rows if x>1>y]
 if c: print(v,min(c),file=sys.stderr)
