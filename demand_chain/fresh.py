"""Four disjoint 32-line windows per language, same FLORES devtest source as calibration."""
import json,hashlib,sys
from pathlib import Path
cache,out,manifest=map(Path,sys.argv[1:])
old={r['sha256'] for phase in ('calibration','confirmation') for r in json.loads((Path(__file__).resolve().parents[1]/'bpe_router_loop'/f'{phase}.json').read_text())}
out.mkdir(parents=True,exist_ok=True);rows=[]
for lang in ('eng_Latn','zho_Hans','jpn_Jpan','arb_Arab'):
 lines=(cache/'old'/lang).read_bytes().splitlines(True)
 for start in (64,288,512,736):
    selected=lines[start:start+32];assert len(selected)==32
    name=f'{lang}__{start:03d}';b=b''.join(selected);h=hashlib.sha256(b).hexdigest();assert h not in old
    (out/name).write_bytes(b);rows.append(dict(name=name,sha256=h,bytes=len(b),lines=[start+1,start+32]))
manifest.write_text(json.dumps(rows,indent=2)+'\n')
