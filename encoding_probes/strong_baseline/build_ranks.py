import base64
from pathlib import Path
import struct
import sys

from cut_program import Model

p=Path(sys.argv[1])
for name in ("cl100k_base","o200k_base"):
    d={base64.b64decode(key):int(rank) for key,rank in map(bytes.split,(p/name).read_bytes().splitlines())}
    m=Model(d)
    with (p/(name+".bin")).open("wb") as f:
        f.write(struct.pack("<I",len(d)))
        for rank,token in sorted((r,t) for t,r in d.items()):
            f.write(struct.pack("<III",rank,m.split.get(rank,0),len(token)))
            f.write(token)
