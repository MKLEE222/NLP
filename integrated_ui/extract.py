"""Disjoint session positions from the previous quartile development panel."""
import gzip,json
from pathlib import Path
out={}
for name in ("rustcode","seph-blog1","json-crdt-blog-post","json-crdt-patch"):
    with gzip.open(Path("editing-traces/sequential_traces")/(name+".json.gz"),"rt",encoding="utf8") as f:d=json.load(f)
    events=[p for t in d["txns"] for p in t["patches"]]
    starts=[len(events)*i//5 for i in (2,3)]
    sessions=[[] for _ in starts]
    s=d["startContent"]
    for j,(p,n,x) in enumerate(events):
        for i,start in enumerate(starts):
            if j==start:sessions[i].append(s)
        assert 0<=p<=p+n<=len(s)
        s=s[:p]+x+s[p+n:]
        for i,start in enumerate(starts):
            if start<=j<start+16:sessions[i].append(s)
    assert s==d["endContent"] and all(len(r)==17 for r in sessions),name
    out[name]=sessions
Path("integrated_ui/inputs.json").write_text(json.dumps(out,ensure_ascii=True))
