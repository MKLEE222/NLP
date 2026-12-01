"""V5: exact dual-coordinate output splicing.

A certified character partition c induces token offsets t_i = sum_{j<i}|B_j|,
where B_j = T(s[c_j:c_{j+1}]). An edit replaces a consecutive certified
window [c_l,c_r) and therefore precisely the contiguous token interval
[t_l,t_r). All external token IDs survive unchanged, and suffix token offsets
shift by the change in token count (not the change in character count).
The invariant follows from the same pinned V4 reset certificates.

Hypothesis: a private contiguous token list, updated by slice replacement and
copied for every caller-owned result, may reduce output reconstruction cost.
This does not remove the Omega(output length) bound for a fresh explicit list.
Compare the unchanged V4 algorithm, a C-iterator flatten baseline and direct
splicing without offset metadata. Include all initialization, index, copy,
cache and materialization costs. No parameters are fitted to the holdout.
"""
import argparse
from array import array
from bisect import bisect_left, bisect_right
from collections import Counter
import difflib
import functools
import hashlib
import itertools
import json
import os
import pathlib
import random
import re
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
REFS = {
    "psf/requests": ("147c8511ddbfa5e8f71bbf5c18ede0c4ceb3bba4",
                     "0e322af87745eff34caffe4df68456ebc20d9068"),
    "BurntSushi/ripgrep": ("af6b6c543b224d348a8876f0c06245d9ea7929c5",
                          "e50df40a1967708b9781486b1c017e48040bceb0"),
}
PAT_HASH = {
    "r50k_base": "bf51d578af57187876ec1c8a34fb0ee2fb3025c50ce663ac154b633ae39de092",
    "cl100k_base": "f021c3d976978e62ee64cdad150cc3405c2e3d6e3b40407850bb9e8d9eb65899",
    "o200k_base": "2d1b8dc11e89af71459b36004f698ab3693f59fd84f63e8ec2b49564ab857420",
}
BASELINES = ("native_full", "piece_lru", "sparse_anchor_lru",
             "dense_anchor_lru", "indexed_anchor",
             "general_sparse_lru", "general_dense_lru", "indexed_general",
             "indexed_lf_cached", "indexed_general_cached",
             "indexed_general_chain_cached", "indexed_general_direct_cached")
ABLATIONS = ()
CANDIDATE = "indexed_general_offsets_cached"
METHODS = BASELINES + (CANDIDATE,)
GENERAL_CUT = re.compile(r"[A-Za-z0-9](?=[ \t\r\n])|[A-Za-z](?=[0-9])|[0-9](?=[A-Za-z])")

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

def general_cuts(s, stride=STRIDE):
    result = [0]
    pos = stride - 1
    while pos < len(s) - 1:
        match = GENERAL_CUT.search(s, pos)
        if match is None:
            break
        i = match.end()
        result.append(i)
        pos = i + stride - 1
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
    def __init__(self, enc, s, method="indexed_anchor"):
        self.enc, self.s = enc, s
        self.cut = general_cuts if "general" in method else cuts
        self.encode = enc.encode_ordinary
        if method.endswith("_cached"):
            self.encode = functools.lru_cache(maxsize=4096)(self.encode)
        self.c = self.cut(s)
        self.blocks = self.encode_blocks(s, self.c)
        self.stats = Counter(initial_chars=len(s), initial_blocks=len(self.blocks))

    def encode_blocks(self, s, c):
        return [self.encode(s[a:b]) for a,b in zip(c,c[1:])]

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
        local = self.cut(window)
        blocks = self.encode_blocks(window,local)
        self.c = self.c[:li] + [a+z for z in local] + [z+delta for z in self.c[ri+1:]]
        self.blocks = self.blocks[:li] + blocks + self.blocks[ri:]
        self.s = new
        self.stats.update(edits=1, window_chars=len(window), full_chars=len(new),
                          replaced_blocks=ri-li, retained_blocks=len(self.blocks)-len(blocks))
        self.stats["max_window_chars"] = max(self.stats["max_window_chars"],len(window))
        assert len(self.c)==len(self.blocks)+1 and self.c[-1]==len(new)
        return self.output()

class ChainIndexed(Indexed):
    def output(self):
        return list(itertools.chain.from_iterable(self.blocks))


class SpliceIndexed(Indexed):
    def __init__(self, enc, s, method):
        super().__init__(enc, s, "indexed_general_cached")
        self.flat = flatten(self.blocks)
        self.use_offsets = method == CANDIDATE
        self.t = list(itertools.accumulate(map(len, self.blocks), initial=0)) if self.use_offsets else None

    def output(self):
        # Never expose or reuse the mutable private list as caller-owned output.
        return self.flat.copy()

    def edit(self, edit):
        p,q,x = edit
        li = max(0,bisect_left(self.c,p)-1)
        ri = min(len(self.c)-1,bisect_right(self.c,q))
        a,b = self.c[li],self.c[ri]
        if self.use_offsets:
            tl,tr = self.t[li],self.t[ri]
        else:
            tl = sum(map(len,self.blocks[:li]))
            tr = tl + sum(map(len,self.blocks[li:ri]))
        delta = len(x)-(q-p)
        new = replace(self.s,edit)
        window = new[a:b+delta]
        local = self.cut(window)
        blocks = self.encode_blocks(window,local)
        middle = flatten(blocks)
        shift = len(middle)-(tr-tl)
        if self.use_offsets:
            prefix = list(itertools.accumulate(map(len,blocks),initial=tl))
            self.t = self.t[:li] + prefix + [z+shift for z in self.t[ri+1:]]
        # Slice update preserves the two external ID intervals exactly.
        self.flat[tl:tr] = middle
        self.c = self.c[:li] + [a+z for z in local] + [z+delta for z in self.c[ri+1:]]
        self.blocks = self.blocks[:li] + blocks + self.blocks[ri:]
        self.s = new
        self.stats.update(edits=1,window_chars=len(window),full_chars=len(new),
                          replaced_blocks=ri-li,retained_blocks=len(self.blocks)-len(blocks),
                          replaced_ids=tr-tl,new_ids=len(middle),
                          suffix_ids_shifted=(len(self.flat)-tl-len(middle)) if shift else 0,
                          output_ids=len(self.flat))
        self.stats["max_window_chars"] = max(self.stats["max_window_chars"],len(window))
        assert len(self.c)==len(self.blocks)+1 and self.c[-1]==len(new)
        if self.use_offsets:
            assert len(self.t)==len(self.c) and self.t[-1]==len(self.flat)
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
        elif method.endswith("_lru"):
            self.cached = functools.lru_cache(maxsize=4096)(enc.encode_ordinary)

    def output(self):
        if self.method == "native_full":
            return self.enc.encode_ordinary(self.s)
        if self.method == "piece_lru":
            return flatten(self.cached(m.group().encode("utf-8")) for m in self.pat.finditer(self.s))
        cut = general_cuts if self.method.startswith("general_") else cuts
        c = cut(self.s,1 if "dense" in self.method else STRIDE)
        return flatten(self.cached(self.s[a:b]) for a,b in zip(c,c[1:]))

    def edit(self, edit):
        self.s = replace(self.s,edit)
        return self.output()

def state(enc, s, method):
    if method in (CANDIDATE,"indexed_general_direct_cached"):
        return SpliceIndexed(enc,s,method)
    if method == "indexed_general_chain_cached":
        return ChainIndexed(enc,s,method)
    return Indexed(enc,s,method) if method.startswith("indexed_") else Rescan(enc,s,method)

def download(repo, ref, path):
    url = "https://raw.githubusercontent.com/"+repo+"/"+ref+"/"+path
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
    # Frozen external projects, not the CPython files used for V3/V4.
    # Requests moved its sources from requests/ to src/requests/.
    paths={
        "public_code_diffs":[
            ("psf/requests","requests/"+f,"src/requests/"+f)
            for f in ("sessions.py","models.py","adapters.py","utils.py")
        ] + [("BurntSushi/ripgrep","crates/core/main.rs","crates/core/main.rs")],
        "public_prose_diffs":[
            ("psf/requests",f,f) for f in ("docs/user/advanced.rst","docs/user/quickstart.rst")
        ] + [("BurntSushi/ripgrep",f,f) for f in ("GUIDE.md","FAQ.md","README.md")],
    }
    groups={}
    manifest={}
    for group,files in paths.items():
        groups[group]=[]
        manifest[group]=[]
        for repo,old_path,new_path in files:
            old_ref,new_ref=REFS[repo]
            a=download(repo,old_ref,old_path)
            b=download(repo,new_ref,new_path)
            e=diff_edits(a,b)
            name=repo+"/"+new_path
            manifest[group].append(dict(path=name,old_path=old_path,old_ref=old_ref,new_ref=new_ref,
                                        old_sha256=sha(a),new_sha256=sha(b),
                                        initial_chars=len(a),final_chars=len(b),edits=len(e)))
            if e:
                groups[group].append((name,a,e))
        assert len(groups[group])>=2,group
    # Preserve original edit positions; replace LF by one space everywhere.
    # This is a transformed public workload, not a second independent corpus.
    groups["reflowed_prose"] = [
        (name,a.replace("\n"," "),[(p,q,x.replace("\n"," ")) for p,q,x in e])
        for name,a,e in groups["public_prose_diffs"]]
    manifest["reflowed_prose"] = [
        dict(path=name,old_sha256=sha(a),edits=len(e))
        for name,a,e in groups["reflowed_prose"]]
    fixtures={
        "ascii_no_anchor":"mnop"*1501,
        "whitespace_no_anchor":" \r\t"*1397,
        "mixed_script":("中文한국어Ελληνικάالعربية🙂 k9 "*173),
        "anchor_dense":("delta5 epsilon7 p2 x='m' "*193),
        "punctuation_lines":("z = 8;\r\n  # changed!\n"*217),
        "long_word_line":("another phrase with numbers 987 and text "*193),
    }
    groups["synthetic_stress"]=[]
    manifest["synthetic_stress"]=[]
    for i,(name,s) in enumerate(fixtures.items()):
        a,e=synthetic(s,731927+i,16)
        groups["synthetic_stress"].append((name,a,e))
        manifest["synthetic_stress"].append(dict(path=name,old_sha256=sha(a),edits=len(e)))
    # Undo/revisit trace: exact content recurrence, clearly synthetic.
    a = "q" * 4099 + " " + ("sigma8 omega7 " * 143)
    e = []
    for i in range(12):
        p = 10 + i * 17
        old = a[p:p+1]
        e.extend([(p,p+1,"Q"),(p,p+1,old)])
    groups["synthetic_stress"].append(("undo_revisit",a,e))
    manifest["synthetic_stress"].append(dict(path="undo_revisit",old_sha256=sha(a),edits=len(e)))
    # Position-stratified growth/shrinkage: force token-coordinate shifts.
    a=("alpha7 beta19 word42\n" * 1800)
    text=a
    e=[]
    for i in range(24):
        p=(0 if i%3==0 else len(text)//2 if i%3==1 else len(text))
        q=min(len(text),p+(19 if i%2 else 0))
        edit=(p,q,("XYZ 123 中文 " if i%2==0 else ""))
        e.append(edit)
        text=replace(text,edit)
    groups["synthetic_stress"].append(("front_middle_tail",a,e))
    manifest["synthetic_stress"].append(dict(path="front_middle_tail",old_sha256=sha(a),edits=len(e)))
    return groups,manifest

def fuzz(enc):
    rng=random.Random(519307)
    alphabet="aZ7\n\r\t  !/'st漢字ไทย🙂\u0301\u00a0\u2028"
    for i in range(6000):
        left,right=rng.choice([("a"," "),("7","\t"),("Z","\r"),("a","\n"),
                               ("a","7"),("7","Z"),("9","a"),("Z","0")])
        a="".join(rng.choices(alphabet,k=rng.randrange(40)))+left
        b=right+"".join(rng.choices(alphabet,k=rng.randrange(40)))
        assert len(general_cuts(a+b,1))>=3 and len(a) in general_cuts(a+b,1)
        assert enc.encode_ordinary(a+b)==enc.encode_ordinary(a)+enc.encode_ordinary(b),(i,a,b)
    total=0
    for i,s in enumerate(["","a","a\n","abc7\n"*500,("漢 aZ7\n\r\t"*350),"a"*2500]):
        a,edits=synthetic(s,8921+i,50)
        for method in ("indexed_general_cached","indexed_general_chain_cached",
                       "indexed_general_direct_cached",CANDIDATE):
            text=a
            st=state(enc,text,method)
            ids=st.output()
            assert ids==enc.encode_ordinary(text)
            ids.append(-1)
            assert st.output()==enc.encode_ordinary(text),("ownership",method)
            for edit in edits:
                before=st.output()
                expected_before=enc.encode_ordinary(text)
                text=replace(text,edit)
                ids=st.edit(edit)
                expected=enc.encode_ordinary(text)
                assert ids==expected,(i,method,edit)
                assert before==expected_before,("retained output mutated",method)
                ids.append(-1)
                assert st.output()==expected,("caller mutation leaked",method)
                if isinstance(st,SpliceIndexed):
                    assert st.flat==flatten(st.blocks)
                    if st.use_offsets:
                        assert st.t==list(itertools.accumulate(map(len,st.blocks),initial=0))
                total+=1
    return {"native_anchor_checks":6000,"native_edit_and_ownership_checks":total}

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
    stats=dict(getattr(st,"stats",{}))
    if hasattr(getattr(st,"encode",None),"cache_info"):
        ci=st.encode.cache_info()
        stats.update(cache_hits=ci.hits,cache_misses=ci.misses,cache_entries=ci.currsize)
    return initial,elapsed,stats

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
                if method.startswith("indexed_"):
                    diagnostic[method]=dict(counts)
            except Exception:
                failures[method]=dict(session=name,traceback=traceback.format_exc())
    med={m:{k:statistics.median(v[k] for v in t) for k in ("initial","edits","total")}
         for m,t in times.items() if len(t)==5 and m not in failures}
    ratios={}
    if len(med)==len(METHODS):
        for k in ("initial","edits","total"):
            ratios[k]=min(med[m][k] for m in BASELINES)/med[CANDIDATE][k]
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
    out=dict(protocol="v5-dual-coordinate-output-splice",baselines=BASELINES,ablations=ABLATIONS,candidate=CANDIDATE,stride=STRIDE,refs=REFS,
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
                  "median_seconds",data["median_seconds"],"diagnostics",data["diagnostics"],
                  "peak_python_traced_bytes",data["peak_python_traced_bytes"],
                  "failures",list(data["failures"]),flush=True)
        w=result["workloads"]
        result["candidate_gate"]=bool(all(not x["failures"] for x in w.values())
            and w["public_code_diffs"]["ratios"].get("total",0)>=1.10
            and w["public_prose_diffs"]["ratios"].get("total",0)>=1.10
            and w["reflowed_prose"]["ratios"].get("total",0)>=0.95
            and w["synthetic_stress"]["ratios"].get("total",0)>=0.95)
        print(name,"candidate_gate",result["candidate_gate"],flush=True)
        save()
    out["candidate_gate_all"]=all(v["candidate_gate"] for v in out["vocabularies"].values())
    save()
    if any(w["failures"] for v in out["vocabularies"].values() for w in v["workloads"].values()):
        raise SystemExit("Correctness or execution failure; inspect preserved JSON")

if __name__=="__main__":
    if os.getenv("BPE_RUN_V5") == "1":
        main()
    else:
        from v6_confirm import main as confirm_bilateral
        confirm_bilateral()
