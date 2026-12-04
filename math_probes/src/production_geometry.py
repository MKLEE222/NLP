import base64,collections as C,hashlib,json,pathlib,random,time,sys
from fringe_lab import run
from interval_lab import rects,Index,global_overlap
from cut_projection import trie,prefix_suffix
from structure_lab import files,TEST,PAT

def audit(path):
    start=time.monotonic();raw=path.read_bytes();orig={base64.b64decode(b):int(i) for b,i in map(bytes.split,raw.splitlines())};n=len(orig)
    assert set(orig.values())==set(range(n));assert all(orig[bytes([i])]<256 for i in range(256))
    vocab=[bytes([i]) for i in range(256)]+[None]*(n-256)
    for b,i in orig.items():
        if len(b)>1:vocab[i]=b
    ranks={b:i for i,b in enumerate(vocab)};get=lambda a,b:ranks.get(vocab[a]+vocab[b]);tree={};alt=late=0
    for t in range(256,n):
        b=vocab[t];q,_,_,_=run(b,lambda a,c:(z if (z:=get(a,c)) is not None and z<t else None))
        assert len(q)==2 and get(*q)==t,(t,b,q)
        tree[t]=q
        for k in range(1,len(b)):
            u=ranks.get(b[:k]);v=ranks.get(b[k:])
            if u is not None and v is not None and (u,v)!=q:alt+=1;late+=max(u,v)>=t
    print(path.stem,'canonical',len(tree),flush=True)
    lf,rf,rect=rects(tree,n);peak=global_overlap(n,rect);assert peak==1
    idx=Index(n,rect);lookup=lambda u,v:idx.query(lf[2][u],rf[2][v]);explicit={p:t for t,p in tree.items()};ex=lambda a,b:explicit.get((a,b))
    rng=random.Random(20261201);stat=C.Counter()
    def check(u,v):
        b=vocab[u]+vocab[v];ids,e,ev,_=run(b,get);p=lookup(u,v);r=e[len(vocab[u])-1];stat['pairs']+=1;stat['pair_errors']+=p!=r;stat['positive_pairs']+=r is not None
        if p!=r:raise AssertionError((u,v,p,r,b.hex()))
    for _ in range(10000):check(rng.randrange(n),rng.randrange(n))
    for r,x0,x1,y0,y1 in rect:check(lf[3][rng.randint(x0,x1)],rf[3][rng.randint(y0,y1)])
    print(path.stem,'pairs',dict(stat),flush=True)
    rawpieces=C.Counter(w.encode() for _,s in files(TEST) for w in PAT.findall(s));pr,sr=trie(vocab,True),trie(vocab,False)
    stress=[bytes([c])*k for c in b' a0-\n' for k in [33,129,513]]+[s.encode() for s in ['\u673a\u5668\u5b66\u4e60\u5206\u8bcd\u7b97\u6cd5','\u65e5\u672c\u8a9e\u306e\u30c6\u30ad\u30b9\u30c8','cafe\u0301 \U0001f600 alpha','aabaaaab']]
    concat=[b''.join(rng.choices(vocab,k=rng.randrange(2,5))) for _ in range(1000)]
    groups={}
    for group,items in [('heldout_common_pieces',rawpieces),('stress_raw',stress),('token_concat_raw',concat)]:
        s=C.Counter()
        for b in items:
            ids,e,ev,_=run(b,get);eids,ee,_,_=run(b,ex);p=prefix_suffix(b,pr,lookup,True);q=prefix_suffix(b,sr,lookup,False);pred=tuple(lookup(p[j],q[j]) for j in range(1,len(b)));s.update(pieces=1,boundaries=len(e),projection_errors=sum(a!=b for a,b in zip(pred,e)),explicit_id_errors=ids!=eids,explicit_history_errors=e!=ee,nonmonotone=any(a[0]>b[0] for a,b in zip(ev,ev[1:])))
            if pred!=e or ids!=eids or e!=ee:raise AssertionError((group,b.hex(),e,pred,ids,eids))
        groups[group]=dict(s)
    area=sum((b-a+1)*(d-c+1) for r,a,b,c,d in rect)
    return dict(vocab=path.stem,sha256=hashlib.sha256(raw).hexdigest(),tokens=n,rules=len(tree),alternative_splits=alt,late_alternative_splits=late,max_overlap=peak,rectangles=len(rect),all_pairs=n*n,incompatible_pairs=area,endpoint_records=4*len(rect),coordinate_records=2*n,index_entries=idx.entries,pair_tests=dict(stat),groups=groups,heldout_occurrences=sum(rawpieces.values()),elapsed_s=time.monotonic()-start)
if __name__=='__main__':
    for p in sys.argv[1:]:
        path=pathlib.Path(p);r=audit(path);out=pathlib.Path(__file__).with_name('geometry_'+path.stem+'.json');out.write_text(json.dumps(r,indent=2));print(json.dumps(r),flush=True)
