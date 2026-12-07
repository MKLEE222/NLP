"""State-first one-byte guard, as a work-count experiment only.

Place next to the archived lazy_cut.py and cut_program.py from a7cd5918.
Usage: python cold_guard_probe.py /path/cl100k /path/o200k
"""
import base64, collections, hashlib, json, pathlib, random, string, sys, sysconfig
import regex
from cut_program import Model, INF, VOCABS, PAT, FILES
from lazy_cut import Index, Solver

def make_guard(m):
    table=collections.defaultdict(dict)
    for w,r in m.rank.items():
        if len(w)==1:
            continue
        j=m.split[r]
        row=table[w[:j]]
        c=w[j]
        row[c]=min(row.get(c,r),r)
    rows={}
    for w,r in m.rank.items():
        bits=0
        if len(w)>1:
            for j in range(len(w)):
                for c,min_rank in table.get(w[j:],{}).items():
                    if min_rank<r:
                        bits|=1<<c
        rows[r]=bits
    return rows

class Guard(Solver):
    def __init__(self,idx,x,mask,mode):
        super().__init__(idx,x)
        self.mask,self.mode=mask,mode
    def output(self):
        ids=[];a=0
        while a<self.n:
            candidates=[(a+1,self.m.rank[self.x[a:a+1]])]
            for b in range(a+2,min(self.n,a+self.m.L)+1):
                self.s["output_prefix_probes"]+=1
                w=self.x[a:b]
                if w not in self.m.prefix:
                    break
                r=self.m.rank.get(w)
                if r is not None:
                    candidates.append((b,r))
            for b,r in reversed(candidates):
                self.s["output_tests"]+=1
                if b==a+1 or b==self.n:
                    ok=True
                else:
                    warm=self.death[b]!=INF or b in self.heaps
                    self.s["outer_warm" if warm else "outer_cold"]+=1
                    use=(self.mode=="all" or (self.mode=="cold" and not warm))
                    if use:
                        self.s["mask_checks"]+=1
                    if use and not (self.mask[r]>>self.x[b])&1:
                        self.s["mask_clear"]+=1
                        self.s["mask_clear_warm" if warm else "mask_clear_cold"]+=1
                        ok=True
                    else:
                        ok=not self.before(b,(r,a))
                if ok:
                    ids.append(r);a=b;break
        return tuple(ids)

def run(path,name):
    raw=path.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==VOCABS[name]
    m=Model({base64.b64decode(w):int(r) for w,r in map(bytes.split,raw.splitlines())})
    idx=Index(m);mask=make_guard(m);sets=len(set(mask.values()));rank_slots=max(mask)+1
    sizes={"unique_rows":sets,"rank_slots":rank_slots,"zero_rows":sum(v==0 for v in mask.values()),
           "raw_bytes":32*rank_slots,"interned_bytes_upper":32*sets+rank_slots*(2 if sets<=65536 else 4)}
    root=pathlib.Path(sysconfig.get_path("stdlib"));inputs=[(root/f).read_text() for f in FILES]
    pat=regex.compile(PAT[name]);rng=random.Random(70613);ident=[]
    for txt in inputs:
        pieces=pat.findall(txt)
        assert "".join(pieces)==txt
        ident.extend(p.encode() for p in pieces if p.isascii() and p.strip().isidentifier() and p.encode() not in m.rank)
    ident=sorted(set(ident))
    groups={"regex_identifiers":rng.sample(ident,min(128,len(ident))),
            "raw_code":[data[a:a+256] for data in map(str.encode,inputs) for a in rng.sample(range(len(data)-256),4)],
            "periodic":[(w*128)[:n] for w in (b" ",b"a",b"ab",b"-") for n in (32,64,128)]}
    results={}
    for group,inputs in groups.items():
        totals=collections.defaultdict(collections.Counter)
        for x in inputs:
            reference,death,_=m.reference(x)
            for mode in ("off","all","cold"):
                s=Guard(idx,x,mask,mode)
                assert s.output()==reference,(name,mode,x)
                assert all(q==INF or q==death[i] for i,q in enumerate(s.death))
                totals[mode].update({k:s.s[k] for k in ("left_probes","right_probes","heap_pop","center_open","tested","queries","outer_warm","outer_cold","mask_checks","mask_clear","mask_clear_warm","mask_clear_cold")})
        results[group]={"inputs":len(inputs),"arms":totals}
    return {"vocabulary":name,"mask_layout":sizes,"groups":results}

if __name__=="__main__":
    sys.setrecursionlimit(100000)
    for name,arg in zip(VOCABS,sys.argv[1:],strict=True):
        print(json.dumps(run(pathlib.Path(arg),name)),flush=True)
