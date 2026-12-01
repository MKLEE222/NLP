"""V3: exact reset anchors in the complete pretokenizer, not merge-stage tuning.

For the three pinned regexes, no alternative can cross ASCII alphanumeric
followed by LF. Whitespace lookahead/end tests before this cut see a
non-whitespace character before the cut, so truncation does not alter them.
The right substring starts at LF and there are no left-context assertions.
Consequently encode_ordinary(x+y)=encode_ordinary(x)+encode_ordinary(y)
at these cuts. This is specific to the audited patterns and ordinary text.
A retained cut strictly outside an edit has unchanged adjacent characters.
All index maintenance, string copying, and complete ID list output are timed.
No claim of sublinear total update time or novelty is implied.
"""
import argparse
from array import array
from bisect import bisect_left, bisect_right
from collections import Counter
import difflib
import functools
import hashlib
import json
import os
import pathlib
import random
import statistics
import string
import sys
import time
import traceback
import tracemalloc
import urllib.request
import regex
import tiktoken

STRIDE = 1024  # fixed engineering choice; no development or holdout tuning
ALNUM = frozenset(string.ascii_letters + string.digits)
REFS = ("deaf509e8fc6e0363bd6f26d52ad42f976ec42f2",
        "de54cf5be371a6f5e2e9f208c38def5f81d3ef02")
PAT_HASH = {
    "r50k_base": "bf51d578af57187876ec1c8a34fb0ee2fb3025c50ce663ac154b633ae39de092",
    "cl100k_base": "f021c3d976978e62ee64cdad150cc3405c2e3d6e3b40407850bb9e8d9eb65899",
    "o200k_base": "2d1b8dc11e89af71459b36004f698ab3693f59fd84f63e8ec2b49564ab857420",
}
METHODS = ("native_full", "piece_lru", "sparse_anchor_lru",
           "dense_anchor_lru", "indexed_anchor")

def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def cuts(s, stride=STRIDE):
    result = [0]
    pos = stride
    while pos < len(s):
        i = s.find("\n", pos)
        if i == -1:
            break
        if i > 0 and s[i-1] in ALNUM:
            result.append(i)
            pos = i + stride
        else:
            pos = i + 1
    result.append(len(s))
    return result

def flatten(blocks):
    out = []
    for b in blocks:
        out.extend(b)
    return out

def replace(s, edit):
    p, q, x = edit
    assert 0 <= p <= q <= len(s)
    return s[:p] + x + s[q:]

class Indexed:
    def __init__(self, enc, s):
        self.enc, self.s = enc, s
        self.c = cuts(s)
        self.blocks = self.encode_blocks(s, self.c)
        self.stats = Counter(initial_chars=len(s), initial_blocks=len(self.blocks))

    def encode_blocks(self, s, c):
        return [self.enc.encode_ordinary(s[a:b]) for a,b in zip(c,c[1:])]

    def output(self):
        return flatten(self.blocks)

    def edit(self, edit):
        p,q,x = edit
        # Strict inequalities retain only cuts whose adjacent characters survive.
        li = max(0, bisect_left(self.c,p)-1)
        ri = min(len(self.c)-1,bisect_right(self.c,q))
        a,b = self.c[li],self.c[ri]
        delta = len(x)-(q-p)
        new = replace(self.s, edit)
        window = new[a:b+delta]
        local = cuts(window)
        blocks = self.encode_blocks(window,local)
        self.c = self.c[:li] + [a+z for z in local] + [z+delta for z in self.c[ri+1:]]
        self.blocks = self.blocks[:li] + blocks + self.blocks[ri:]
        self.s = new
        self.stats.update(edits=1, window_chars=len(window), full_chars=len(new),
                          replaced_blocks=ri-li, retained_blocks=len(self.blocks)-len(blocks))
        self.stats["max_window_chars"] = max(self.stats["max_window_chars"],len(window))
        assert len(self.c)==len(self.blocks)+1 and self.c[-1]==len(new)
        return self.output()

class Rescan:
    def __init__(self, enc, s, method):
        self.enc, self.s, self.method = enc,s,method
        if method == "piece_lru":
            self.pat = regex.compile(enc._pat_str)
            ranks = enc._mergeable_ranks
            @functools.lru_cache(maxsize=32768)
            def piece(b):
                r = ranks.get(b)
                return (r,) if r is not None else tuple(enc._encode_single_piece(b))
            self.cached = piece
        elif method.endswith("anchor_lru"):
            self.cached = functools.lru_cache(maxsize=4096)(enc.encode_ordinary)

    def output(self):
        if self.method == "native_full":
            return self.enc.encode_ordinary(self.s)
        if self.method == "piece_lru":
            return flatten(self.cached(m.group().encode("utf-8")) for m in self.pat.finditer(self.s))
        c = cuts(self.s,1 if self.method == "dense_anchor_lru" else STRIDE)
        return flatten(self.cached(self.s[a:b]) for a,b in zip(c,c[1:]))

    def edit(self, edit):
        self.s = replace(self.s,edit)
        return self.output()

def state(enc, s, method):
    return Indexed(enc,s) if method=="indexed_anchor" else Rescan(enc,s,method)

def download(ref, path):
    url = "https://raw.githubusercontent.com/python/cpython/"+ref+"/"+path
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url,timeout=25) as r:
                return r.read().decode("utf-8")
        except Exception:
            if attempt==2:
                raise
            time.sleep(1+attempt)

def diff_edits(a,b):
    aa,bb=a.splitlines(keepends=True),b.splitlines(keepends=True)
    off=[0]
    for line in aa:
        off.append(off[-1]+len(line))
    edits=[]
    delta=0
    for tag,i,j,k,l in difflib.SequenceMatcher(None,aa,bb,autojunk=False).get_opcodes():
        if tag!="equal":
            x="".join(bb[k:l])
            edits.append((off[i]+delta,off[j]+delta,x))
            delta+=len(x)-(off[j]-off[i])
    s=a
    for e in edits:
        s=replace(s,e)
    assert s==b
    return edits

def synthetic(s, seed, n=20):
    rng=random.Random(seed)
    initial=s
    edits=[]
    for i in range(n):
        if i%5==0:
            cs=cuts(s,1)
            p=rng.choice(cs)
            q=min(len(s),p+1)
        else:
            p=rng.randrange(len(s)+1)
            q=min(len(s),p+rng.randrange(5))
        x=rng.choice(["","a","\n","漢字","🙂","  \r\n","'s","123","/"])
        edit=(p,q,x)
        edits.append(edit)
        s=replace(s,edit)
    return initial,edits

def workloads():
    paths={
        "public_code_diffs":["Lib/ssl.py","Lib/tarfile.py","Lib/zipfile.py",
                             "Lib/http/client.py","Lib/asyncio/base_events.py"],
        "public_prose_diffs":["Doc/library/ssl.rst","Doc/library/tarfile.rst",
                              "Doc/library/zipfile.rst","Doc/library/asyncio-eventloop.rst",
                              "Doc/library/http.client.rst"],
    }
    groups={}
    manifest={}
    for group,files in paths.items():
        groups[group]=[]
        manifest[group]=[]
        for path in files:
            a,b=[download(ref,path) for ref in REFS]
            e=diff_edits(a,b)
            manifest[group].append(dict(path=path,old_sha256=sha(a),new_sha256=sha(b),
                                        initial_chars=len(a),final_chars=len(b),edits=len(e)))
            if e:
                groups[group].append((path,a,e))
        assert len(groups[group])>=2,group
    fixtures={
        "ascii_no_anchor":"ab"*4096,
        "whitespace_no_anchor":" \n"*2048,
        "mixed_script":("日本語ไทยالعربية🙂 a7\n"*220),
        "anchor_dense":("alpha7\n  beta2\n x='s'\r\n"*180),
        "punctuation_lines":("x = 1;\r\n  # comment!\n"*200),
    }
    groups["synthetic_stress"]=[]
    manifest["synthetic_stress"]=[]
    for i,(name,s) in enumerate(fixtures.items()):
        a,e=synthetic(s,76129+i,16)
        groups["synthetic_stress"].append((name,a,e))
        manifest["synthetic_stress"].append(dict(path=name,old_sha256=sha(a),edits=len(e)))
    return groups,manifest

def fuzz(enc):
    rng=random.Random(183901)
    alphabet="aZ7\n\r\t  !/'st漢字ไทย🙂\u0301\u00a0\u2028"
    for i in range(3000):
        a="".join(rng.choices(alphabet,k=rng.randrange(30)))+rng.choice("aZ7")
        b="\n"+"".join(rng.choices(alphabet,k=rng.randrange(30)))
        assert enc.encode_ordinary(a+b)==enc.encode_ordinary(a)+enc.encode_ordinary(b),(i,a,b)
    total=0
    for i,s in enumerate(["","a","a\n","abc7\n"*500,("漢 aZ7\n\r\t"*350),"a"*2500]):
        a,edits=synthetic(s,8921+i,50)
        st=Indexed(enc,a)
        assert st.output()==enc.encode_ordinary(a)
        for edit in edits:
            a=replace(a,edit)
            assert st.edit(edit)==enc.encode_ordinary(a),(i,edit)
            total+=1
    return {"native_anchor_checks":3000,"native_edit_checks":total}

def oracle(enc,a,edits):
    outputs=[array("I",enc.encode_ordinary(a))]
    for e in edits:
        a=replace(a,e)
        outputs.append(array("I",enc.encode_ordinary(a)))
    return outputs

def run_one(enc,method,a,edits,expected):
    start=time.perf_counter()
    st=state(enc,a,method)
    ids=st.output()
    initial=time.perf_counter()-start
    assert array("I",ids)==expected[0],("initial",method)
    elapsed=0.
    for i,e in enumerate(edits):
        start=time.perf_counter()
        ids=st.edit(e)
        elapsed+=time.perf_counter()-start
        assert array("I",ids)==expected[i+1],("edit",method,i)
    return initial,elapsed,dict(getattr(st,"stats",{}))

def peak_python(enc,method,a,edits):
    tracemalloc.start()
    try:
        st=state(enc,a,method)
        ids=st.output()
        for e in edits:
            ids=st.edit(e)
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()

def bench(enc,sessions):
    prepared=[(name,a,e,oracle(enc,a,e)) for name,a,e in sessions]
    times={m:[] for m in METHODS}
    failures={}
    diagnostic={}
    rng=random.Random(57123)
    for r in range(5):
        order=list(METHODS)
        rng.shuffle(order)
        for method in order:
            if method in failures:
                continue
            init=edit=0.
            counts=Counter()
            name=None
            try:
                for name,a,e,expected in prepared:
                    it,et,c=run_one(enc,method,a,e,expected)
                    init+=it
                    edit+=et
                    maxw=max(counts.get("max_window_chars",0),c.pop("max_window_chars",0))
                    counts.update(c)
                    if maxw:
                        counts["max_window_chars"]=maxw
                times[method].append(dict(initial=init,edits=edit,total=init+edit))
                if method=="indexed_anchor":
                    diagnostic=dict(counts)
            except Exception:
                failures[method]=dict(session=name,traceback=traceback.format_exc())
    med={m:{k:statistics.median(v[k] for v in t) for k in ("initial","edits","total")}
         for m,t in times.items() if len(t)==5 and m not in failures}
    ratios={}
    if len(med)==len(METHODS):
        for k in ("initial","edits","total"):
            ratios[k]=min(med[m][k] for m in METHODS if m!="indexed_anchor")/med["indexed_anchor"][k]
    name,a,e=max(sessions,key=lambda x:len(x[1]))
    memory={}
    for m in med:
        try:
            memory[m]=peak_python(enc,m,a,e)
        except Exception:
            memory[m]={"error":traceback.format_exc()}
    return dict(times=times,median_seconds=med,failures=failures,ratios=ratios,
                diagnostics=diagnostic,peak_python_traced_bytes=memory,memory_session=name,
                sessions=len(sessions),edits=sum(len(x[2]) for x in sessions),
                emitted_ids=sum(len(y) for *_,v in prepared for y in v))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--output",default="bpe-results.json")
    args=ap.parse_args()
    out=dict(protocol="v3-certified-pretokenizer-reset",stride=STRIDE,refs=REFS,
             environment=dict(tiktoken=tiktoken.__version__,python=sys.version,
                              replica=os.environ.get("PYTHONHASHSEED")),
             vocabularies={})
    def save():
        pathlib.Path(args.output).write_text(json.dumps(out,indent=2))
    save()
    groups,manifest=workloads()
    out["manifest"]=manifest
    save()
    print("manifest",json.dumps(manifest),flush=True)
    for name,h in PAT_HASH.items():
        enc=tiktoken.get_encoding(name)
        assert sha(enc._pat_str)==h,("unreviewed regex",name,sha(enc._pat_str))
        result={"regex_sha256":h,"fuzz":fuzz(enc),"workloads":{}}
        out["vocabularies"][name]=result
        save()
        for group,sessions in groups.items():
            data=bench(enc,sessions)
            result["workloads"][group]=data
            save()
            print(name,group,"ratios",data["ratios"],"edits",data["edits"],
                  "diagnostics",data["diagnostics"],"failures",list(data["failures"]),flush=True)
        w=result["workloads"]
        result["candidate_gate"]=bool(all(not x["failures"] for x in w.values())
            and w["public_code_diffs"]["ratios"].get("total",0)>=1.10
            and w["public_prose_diffs"]["ratios"].get("total",0)>=1.10
            and w["synthetic_stress"]["ratios"].get("total",0)>=0.95)
        print(name,"candidate_gate",result["candidate_gate"],flush=True)
        save()
    out["candidate_gate_all"]=all(v["candidate_gate"] for v in out["vocabularies"].values())
    save()

if __name__=="__main__":
    main()
