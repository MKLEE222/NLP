from collections import defaultdict
import csv,io,statistics,math,sys,zipfile
from pathlib import Path
from hashlib import sha256
m=statistics.median
for file in sys.argv[1:]:
 z=zipfile.ZipFile(file)
 print(sha256(Path(file).read_bytes()).hexdigest())
 t=defaultdict(dict)
 for name in z.namelist():
  if name.endswith("cpu.txt"):print(name,z.read(name).decode().strip())
  if not name.endswith('.log'):continue
  for row in csv.reader(io.TextIOWrapper(z.open(name))):
   if row and row[0]=='Q_TIME':
    _,s,v,d,i,a,ns=row
    assert a not in t[s,v,d,int(i)]
    t[s,v,d,int(i)][a]=int(ns)
 arms=set(next(iter(t.values())))
 assert all(set(row)==arms for row in t.values())
 for v in ['cl100k_base','o200k_base']:
  cal=sorted({d for s,w,d,i in t if w==v and s=='calibration'})
  assert len(cal)==24
  print(v, sorted((round(statistics.geometric_mean(m(t['calibration',v,d,i][a] for i in range(7)) for d in cal)),a) for a in arms if a.startswith(('official','pristine'))))
  for a in ['official_flat','official_matched','density_a1','pristine_tokenize','pristine_matched','official_matched/pristine_matched','pristine_matched/density_a1','official_matched/density_a1']:
   ref,_,new=a.partition('/')
   if ref not in arms or (new and new not in arms):continue
   vals=defaultdict(list)
   for d in sorted({d for s,w,d,i in t if w==v and s=='transfer'}):
    rows=[t['transfer',v,d,i] for i in range(9)]
    vals[d[:3]].append(m(row[ref]/row[new or 'density_root3'] for row in rows))
   assert len(vals)==4 and all(len(y)==8 for y in vals.values())
   xs=sum(vals.values(),[])
   print(a,sum(x>1 for x in xs),round(statistics.geometric_mean(xs),4),*[f'{k}={m(y):.4f}' for k,y in vals.items()])