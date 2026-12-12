# Exact prefix recovery: exploratory paired full-ID results
[Run](https://github.com/MKLEE222/NLP/actions/runs/48943753958) at 21e445269689fd1593bd55b159e1ed77f253d144. 124 documents incl 24 calibration, 2 vocabularies, 2 jobs. No independent selection. All benchmark assertion checks passed. 768 KiB pair + 1024 KiB triple, both resident; build not timed in warm request.

Post-calibration aggregate below (confirmation label alone = project files; language rows pool confirmation, fresh, disjoint). Median round ratios per runner/document, median runners then documents; after slash documents winning in BOTH jobs. Columns: Q123/root2, Q123/root3, root2/root3, fixed Moore/root2-Moore, fixed Moore/root3-Moore, density_a1/root3-Q. Last is system comparison, not a matched kernel. Larger than one favors denominator. Three-byte option beats two on all 64 Chinese/Japanese document-vocab cells in both jobs under Q. Fixed Moore transfer mixed; no density + root3 test yet. English/Arabic swings may include compiler effects. No default change.
```
4272
('cl100k_base', 'arb') 16 1.032/14 1.036/15 1.002/5 1.072/14 1.073/16 0.995/0
('cl100k_base', 'confirmation') 8 1.026/6 1.021/8 0.997/1 0.993/1 0.992/0 0.896/0
('cl100k_base', 'eng') 16 1.014/7 1.024/14 1.004/4 0.950/1 1.003/4 0.738/0
('cl100k_base', 'gutenberg') 16 1.033/15 1.046/15 1.005/8 0.988/1 0.977/0 0.736/0
('cl100k_base', 'jpn') 16 0.995/0 1.014/15 1.019/16 0.990/1 1.011/9 0.830/0
('cl100k_base', 'wtq_tables') 12 1.031/10 1.033/10 1.004/4 1.007/3 1.012/5 0.898/0
('cl100k_base', 'zho') 16 0.999/4 1.026/16 1.026/16 0.979/0 1.023/16 0.889/0
('o200k_base', 'arb') 16 1.042/14 1.036/11 0.992/0 1.011/8 1.044/11 0.958/0
('o200k_base', 'confirmation') 8 1.022/6 1.019/8 0.996/0 0.989/0 0.993/0 0.893/0
('o200k_base', 'eng') 16 1.024/11 1.026/15 1.001/2 0.965/0 0.999/4 0.753/0
('o200k_base', 'gutenberg') 16 1.039/16 1.034/15 1.000/5 0.966/0 0.995/4 0.769/0
('o200k_base', 'jpn') 16 0.997/0 1.014/16 1.020/16 0.994/0 1.012/12 0.853/0
('o200k_base', 'wtq_tables') 12 1.035/10 1.030/12 1.013/6 1.024/7 1.027/7 0.898/0
('o200k_base', 'zho') 16 1.002/7 1.019/16 1.015/16 0.984/0 1.016/14 0.899/0

```
Recompute on both unzipped-per-job artifact ZIP files (pass the ZIPs directly): 
```python
from zipfile import ZipFile
from statistics import median as m
from collections import defaultdict
import sys
t=defaultdict(dict)
for f in sys.argv[1:]:
 z=ZipFile(f)
 for path in z.namelist():
  if not path.endswith('.log'): continue
  for row in z.read(path).decode().splitlines():
   if not row.startswith('Q_TIME,'):continue
   _,s,v,n,r,a,ns=row.split(',')
   t[s,v,n,f,r][a]=int(ns)
print(len(t))
groups=defaultdict(list)
for s,v,n in sorted({k[:3] for k in t}):
 if s=='calibration':continue
 g=next((i for i in ['eng','jpn','arb','zho'] if n.startswith(i)),s)
 vals=[]
 for a,b in [('q123_sentinel','root2'),('q123_sentinel','root3'),('root2','root3'),('a1_moore_only','moore_root2'),('a1_moore_only','moore_root3'),('density_a1','root3')]:
  rr=[]
  for f in sys.argv[1:]:
   ps=[t[s,v,n,f,str(i)] for i in range(9)]
   assert all(len(p)==18 for p in ps)
   rr.append(m(p[a]/p[b] for p in ps))
  vals.append((m(rr),min(rr)>1))
 groups[v,g].append(vals)
for k,rows in sorted(groups.items()): print(k,len(rows),*[f'{m(x for x,w in c):.3f}/{sum(w for x,w in c)}' for c in zip(*rows)])

```
