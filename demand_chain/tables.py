"""Select 12 complete unchanged WTQ CSV files by name hash, four per size band."""
import hashlib,json,re,sys,tarfile
from pathlib import Path
archive,out,manifest=map(Path,sys.argv[1:])
out.mkdir(parents=True,exist_ok=True)
bands=[(512,4096),(4096,16384),(16384,65536)]
bins=[[] for _ in bands]; sha=lambda b:hashlib.sha256(b).hexdigest()
with tarfile.open(archive,'r|gz') as t:
 for m in t:
    path=m.name.partition('/')[2]
    if not m.isfile() or not re.fullmatch(r'csv/\d+-csv/\d+\.csv',path): continue
    for i,(l,r) in enumerate(bands):
     if l<=m.size<r:
      key=sha(('block-pilot-v1/'+path).encode())
      if len(bins[i])==4 and key>=bins[i][-1][0]:continue
      b=t.extractfile(m).read(); b.decode('utf-8')
      bins[i]=(sorted(bins[i]+[(key,path,b)])[:4])
rows=[]
for i,bag in enumerate(bins):
 assert len(bag)==4
 for j,(_,path,b) in enumerate(bag):
    name=f'table__{i}_{j}';(out/name).write_bytes(b);rows.append(dict(name=name,source=path,sha256=sha(b),bytes=len(b)))
manifest.write_text(json.dumps(rows,indent=2)+'\n')
