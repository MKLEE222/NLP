from pathlib import Path
import csv,hashlib,sys
from collections import Counter
base=Path(sys.argv[1])
panel={r['doc']:r for r in csv.DictReader(open(Path(__file__).with_name('dev_panel.csv')))}
assert __debug__
expected=set([0,1,5,6,13,23,28,29,34,35,36,37,62,105,106,113,123,128,134,136,137])
for v in ('cl100k_base','o200k_base'):
 for i in ('','2','3'):
  for prefix in ['','batch.']+(['unicode.'] if not i else []):
   f=base/('evidence'+i)/(prefix+v+'.log')
   lines=f.read_text().splitlines()
   assert lines[0]=='READY' and all(l.startswith(('PASS,','BATCH,','STAGE,')) for l in lines[1:])
   seen={};dct={}
   for l in lines:
    if not l.startswith('PASS,'):continue
    _,v1,d,a,n,m,y=l.split(',');a=int(a)
    assert v1==v and (d,a) not in seen
    assert dct.setdefault(d,(n,m,y))==(n,m,y)
    seen[d,a]=int(y)
   keys=set(panel) if prefix!='unicode.' else {'0','1','2'}|{'u%06x'%j for j in range(0,0x110000,65536)}
   assert set(seen)=={(d,a) for d in keys for a in expected}
   if prefix!='unicode.':assert all(int(dct[d][0])==int(panel[d]['bytes']) for d in keys)
   print(f.name,'process',i or 1,'PASS',len(seen),'toks',len(keys),'ordered IDs',sum(seen[d,62] for d in keys))
