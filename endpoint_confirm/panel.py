
"""Use new, predetermined windows of four parallel FLORES dev files."""
from hashlib import sha256
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bpe_router_loop"))
import runpy
cached=runpy.run_path(str(Path(__file__).resolve().parents[1]/"bpe_router_loop"/"panel.py"))["cached"]

cache,out,receipt=map(Path,sys.argv[1:4])
phase=sys.argv[4]
offsets=(64,288,512,736) if phase=='A' else (128,352,576,800)
out.mkdir(parents=True,exist_ok=True)
rows=[]
for lang in ("eng_Latn","zho_Hans","jpn_Jpan","arb_Arab"):
    source=f"https://huggingface.co/datasets/DGME/FLORES-200/resolve/3cb4c84/dev/{lang}.dev"
    lines=cached(cache,f"dev/{lang}",source,False).read_bytes().splitlines(keepends=True)
    for at in offsets:
        assert len(lines[at:at+32])==32
        data=b"".join(lines[at:at+32])
        name=f"{lang}__{at:03d}"
        (out/name).write_bytes(data)
        rows.append(dict(name=name,source=source,first=at+1,last=at+32,
                         source_sha256=sha256(b"".join(lines)).hexdigest(),sha256=sha256(data).hexdigest()))
receipt.write_text(json.dumps(rows,indent=2)+"\n")
