"""Export canonical production vocabularies and deterministic benchmark cases."""
import argparse
import base64
import hashlib
import json
import pathlib
import random
import struct
import sys
import sysconfig

import regex
from cut_program import FILES, PAT, VOCABS, Model

U32=struct.Struct("<I")

def put(f,n): f.write(U32.pack(n))
def chunk(f,x):
    put(f,len(x));f.write(x)
def record_group(f,xs,m):
    put(f,len(xs))
    total=0
    refs={}
    for x in xs:
        chunk(f,x)
        ids=refs.get(x)
        if ids is None:
            ids,_,_=m.reference(x)
            refs[x]=ids
        put(f,len(ids))
        f.write(struct.pack("<"+"I"*len(ids),*ids))
        total+=len(ids)
    return {"cases":len(xs),"bytes":sum(map(len,xs)),"output_ids":total}

def export(p,name,out,modules):
    x=p.read_bytes();assert hashlib.sha256(x).hexdigest()==VOCABS[name]
    m=Model({base64.b64decode(w):int(r) for w,r in map(bytes.split,x.splitlines())})
    print(name,"canonical dictionary checked",flush=True)
    pat=regex.compile(PAT[name])
    files=[pathlib.Path(sysconfig.get_path("stdlib"))/f for f in modules]
    raw=[p.read_bytes() for p in files]
    pieces=[]
    for data in raw:
        s=data.decode(); ps=pat.findall(s);assert "".join(ps)==s
        pieces.extend(w.encode() for w in ps if w)
    ident=sorted({w for w in pieces if w.isascii() and w.decode().strip().isidentifier() and w not in m.rank})
    rng=random.Random(1831401)
    arms={
        "all_regex_pieces":pieces,
        "nonlookup_identifiers":rng.sample(ident,min(512,len(ident))),
        "raw_code_chunks":[data[i:i+256] for data in raw for i in rng.sample(range(len(data)-256),16)],
        "periodic":[(w*384)[:n] for w in (b" ",b"-",b"a",b"ab",b"abc",b"0",b"\t ",b"\n") for n in (32,64,128,256)],
    }
    with (out/(name+".bin")).open("wb") as f:
        words=sorted((r,w) for w,r in m.rank.items())
        put(f,len(words))
        for r,w in words:
            put(f,r);put(f,m.split.get(r,0));chunk(f,w)
        put(f,len(arms))
        sums={}
        for g,xs in arms.items():
            chunk(f,g.encode());sums[g]=record_group(f,xs,m)
    print(json.dumps({"vocab":name,"python":sys.version,"regex":regex.__version__,
                       "files":dict(zip(modules,(hashlib.sha256(d).hexdigest() for d in raw))),
                       "groups":sums}),flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("cl",type=pathlib.Path);parser.add_argument("o",type=pathlib.Path)
    parser.add_argument("out",type=pathlib.Path)
    parser.add_argument("--panel",choices=("development","new_modules"),default="development")
    a=parser.parse_args()
    modules=FILES if a.panel=="development" else (
        "asyncio/base_events.py","html/__init__.py","statistics.py","ast.py")
    a.out.mkdir(parents=True,exist_ok=True)
    for p,name in zip((a.cl,a.o),VOCABS,strict=True):export(p,name,a.out,modules)
