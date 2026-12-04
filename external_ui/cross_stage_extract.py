"""Replay code-point edits exactly, create transient public-trace snapshots."""
import gzip,json
from pathlib import Path
names=("friendsforever_flat","json-crdt-blog-post","json-crdt-patch")
root=Path("editing-traces/sequential_traces")
out={}
for name in names:
    with gzip.open(root/(name+".json.gz"),"rt",encoding="utf8") as f:
        d=json.load(f)
    events=[p for t in d["txns"] for p in t["patches"]]
    starts=[len(events)*i//4 for i in (1,2,3)]
    sessions=[[] for _ in starts]
    s=d["startContent"]
    for j,(p,n,x) in enumerate(events):
        for i,start in enumerate(starts):
            if j==start:sessions[i].append(s)
        assert 0<=p<=p+n<=len(s)
        s=s[:p]+x+s[p+n:]
        for i,start in enumerate(starts):
            if start<=j<start+16:sessions[i].append(s)
    assert s==d["endContent"],name
    assert all(len(r)==17 for r in sessions)
    out[name]=sessions
Path("external_ui/cross_stage_inputs.json").write_text(json.dumps(out,ensure_ascii=True))
