"""All source tables referenced by official unseen-table questions, no quality filtering."""
import csv,hashlib,json,sys,tarfile
from pathlib import Path
archive,tsv,out,manifest=map(Path,sys.argv[1:])
with tsv.open() as f: paths={r['context'] for r in csv.DictReader(f,delimiter='\t',quoting=csv.QUOTE_NONE)}
out.mkdir(parents=True,exist_ok=True); rows=[]
with tarfile.open(archive,'r|gz') as t:
 for m in t:
    path=m.name.partition('/')[2]
    if m.isfile() and path in paths:
        b=t.extractfile(m).read();name=path.replace('/','_');(out/name).write_bytes(b)
        rows.append(dict(name=name,source=path,sha256=hashlib.sha256(b).hexdigest()))
assert len(rows)==len(paths)==len(list(out.iterdir()))
manifest.write_text(json.dumps(sorted(rows,key=lambda r:r['name']),indent=2)+'\n')
