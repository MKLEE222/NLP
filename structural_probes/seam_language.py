"""Raw BPE as paths, then certify local seams over all admissible boundary states."""
import argparse, ast, collections, functools, hashlib, itertools, json, random, sysconfig
from pathlib import Path

def enumerate_tokens(x,ranks,maxlen):
    spans=[]; starts=[[] for _ in range(len(x)+1)]
    for a in range(len(x)):
        for b in range(a+1,min(len(x),a+maxlen)+1):
            data=x[a:b]
            if data in ranks: starts[a].append(len(spans));spans.append((a,b,data))
    return spans,starts

def graph(x,ranks,maxlen,allowed):
    spans,starts=enumerate_tokens(x,ranks,maxlen)
    edges=[[j for j in starts[b] if allowed(u,spans[j][2])] for a,b,u in spans]
    return spans,starts,edges

def canonical_from_graph(x,spans,starts,edges):
    # Count feasible paths (saturate at 2); solve with a backward DAG pass,
    # not the BPE merge scheduler. The exact native encoder is used only for validation.
    paths=[0]*len(spans)
    for i in reversed(range(len(spans))):
        paths[i]=1 if spans[i][1]==len(x) else min(2,sum(paths[j] for j in edges[i]))
    assert sum(paths[i] for i in starts[0])==1
    i=next(i for i in starts[0] if paths[i]);out=[]
    while True:
        a,b,u=spans[i];out.append(u)
        if b==len(x):return out
        i=next(j for j in edges[i] if paths[j])

def supported_seam(spans,edges,lo,hi,cut):
    # Treat every token spanning the window's first byte as a possible
    # entry state, and every token spanning its last byte as an exit state.
    f=set();back=set();crossing=False;split=False
    for i,(a,b,u) in enumerate(spans):
        if a>=hi:break
        if a<=lo<b:f.add(i)
        if i in f and b<hi:f.update(edges[i])
    for i in reversed(range(len(spans))):
        if i not in f:continue
        a,b,u=spans[i]
        if b>=hi or any(j in back for j in edges[i]):
            back.add(i)
            crossing|=a<cut<b
            split|=b==cut
    assert back and (crossing or split)
    return split,crossing

def sample():
    root=Path(sysconfig.get_path('stdlib'))
    rng=random.Random(624187)
    paths=[root/x for x in ('tokenize.py','inspect.py','asyncio/base_events.py','http/client.py')]
    source=[p.read_bytes() for p in paths]
    hashes={str(p.relative_to(root)):hashlib.sha256(x).hexdigest() for p,x in zip(paths,source)}
    def chunks(seq,n):
        a=[]
        for _ in range(n):
            x=rng.choice(seq)
            k=rng.randrange(len(x)-256+1)
            a.append(x[k:k+256])
        return a
    docs=[]
    for x in source:
        for node in ast.walk(ast.parse(x)):
            if isinstance(node,(ast.Module,ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                s=ast.get_docstring(node)
                if s and len(s.encode())>=256:docs.append(s.encode())
    pairs=(b'a',b'ab',b'aaaab',b'123',b' ',b'ababa','日本語'.encode(),b'\n ')
    return dict(code=chunks(source,100),prose=chunks(docs,100),
                periodic=[(p*300)[:256] for p in pairs]),hashes

def probe(name,groups):
    import tiktoken
    enc=tiktoken.get_encoding(name)
    ranks=enc._mergeable_ranks;maxlen=max(map(len,ranks))
    raw=enc._core_bpe.encode_single_piece
    @functools.lru_cache(maxsize=200000)
    def allowed(a,b):
        return raw(a+b)==[ranks[a],ranks[b]]
    report={}
    for group,examples in groups.items():
        results={str(w):collections.Counter() for w in (1,4,16,32,64)}
        for x in examples:
            spans,starts,edges=graph(x,ranks,maxlen,allowed)
            output=canonical_from_graph(x,spans,starts,edges)
            assert [ranks[u] for u in output]==raw(x)
            gold=set();p=0
            for u in output[:-1]:p+=len(u);gold.add(p)
            for cut in range(64,len(x)-63,8):
                no_vocab_cross=not any(a<cut<b for a,b,_ in spans)
                for w in (1,4,16,32,64):
                    split,cross=supported_seam(spans,edges,cut-w,cut+w,cut)
                    assert (cut in gold and split) or (cut not in gold and cross)
                    r=results[str(w)]
                    r.update(seams=1,split=split and not cross,crossed=cross and not split,
                             ambiguous=cross and split,no_vocab_cross=no_vocab_cross,
                             extra_safe_split=split and not cross and not no_vocab_cross)
        report[group]={'pieces':len(examples),'window_radii':results}
    return {'max_token_bytes':maxlen,'groups':report}

def priority_swap():
    # Raw byte-rank model, leftmost tie. Let ab and bc exchange priority.
    # The added abc rule can rejoin the critical pair: final outputs coincide,
    # even though the first merge and the erased-cut history may differ.
    def run(x,r):
        front=[bytes([c]) for c in x];history=[]
        while len(front)>1:
            v,i=min((r.get(a+b,999),i) for i,(a,b) in enumerate(zip(front,front[1:])))
            if v==999:break
            z=front[i]+front[i+1];history.append((sum(map(len,front[:i])),z));front[i:i+2]=[z]
        return front,history
    stats={}
    for reconverge in (False,True):
        left={b'ab':0,b'bc':1};right={b'ab':1,b'bc':0}
        if reconverge:left[b'abc']=right[b'abc']=2
        total=split=hist=0
        for n in range(10):
            for xs in itertools.product(b'abc',repeat=n):
                a,h=run(bytes(xs),left);b,j=run(bytes(xs),right)
                total+=1;split+=a!=b;hist+=h!=j
        stats[str(reconverge)]={'strings':total,'output_changes':split,'history_changes':hist}
    return stats

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    groups,hashes=sample()
    result={'stdlib_sha256':hashes,'raw_bpe':{n:probe(n,groups) for n in ('cl100k_base','o200k_base')},
            'priority_swap':priority_swap()}
    a.out.write_text(json.dumps(result,indent=2)+'\n')
