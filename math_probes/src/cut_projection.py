"""Independent prefix/suffix states -> full boundary rank vector."""
import collections as C, json, time, random, pathlib, argparse
from structure_lab import train, files, TRAIN, TEST, PAT
from fringe_lab import run
from interval_lab import rects,Index

def trie(vocab,reverse):
    root={}
    for t,b in enumerate(vocab):
        p=root
        for c in (reversed(b) if reverse else b):p=p.setdefault(c,{})
        p[-1]=t
    return root

def prefix_suffix(b,root,lookup,reverse):
    n=len(b);s=[None]*(n+1)
    for j in (range(1,n+1) if reverse else range(n-1,-1,-1)):
        p=root;matches=[]
        for i in (range(j-1,-1,-1) if reverse else range(j,n)):
            p=p.get(b[i])
            if p is None:break
            if -1 in p:matches.append((i if reverse else i+1,p[-1]))
        for i,t in reversed(matches):
            if (i==0 if reverse else i==n) or (lookup(s[i],t) if reverse else lookup(t,s[i])) is None:
                s[j]=t;break
        else:raise AssertionError((b,j,reverse))
    return s

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--merges',type=int,default=8192);ap.add_argument('--out',required=True);a=ap.parse_args();start=time.perf_counter();rules,vocab=train('\n'.join(s for _,s in files(TRAIN)),a.merges);tree={256+i:p for i,p in enumerate(rules)};rank={p:t for t,p in tree.items()};get=lambda a,b:rank.get((a,b));ranks={b:t for t,b in enumerate(vocab)};getrank=lambda a,b:ranks.get(vocab[a]+vocab[b]);lf,rf,rect=rects(tree,len(vocab));idx=Index(len(vocab),rect);lookup=lambda u,v:idx.query(lf[2][u],rf[2][v]);pr,sr=trie(vocab,True),trie(vocab,False)
    # All decompositions of every learned token: explicit vs rank-based.
    alt_splits=0;late_splits=0
    for r in tree:
        b=vocab[r]
        for k in range(1,len(b)):
            u=ranks.get(b[:k]);v=ranks.get(b[k:])
            if u is not None and v is not None and (u,v)!=tree[r]:
                alt_splits+=1;late_splits+=max(u,v)>=r
    words=list(C.Counter(w.encode() for _,s in files(TEST) for w in PAT.findall(s)));rng=random.Random(20261201)
    samples={'heldout':words,'random': [bytes(rng.choice(b' abcd012_') for _ in range(rng.randrange(1,70))) for _ in range(2000)],'repeat':[bytes([c])*k for c in b' a0-\n' for k in [33,129,513,1025]],'token_concats':[b''.join(rng.choices(vocab,k=rng.randrange(2,6))) for _ in range(10000)]}
    results={};example=None
    for group,items in samples.items():
        stat=C.Counter()
        for b in items:
            ids,e,_,_=run(b,get);ri,re,rev,_=run(b,getrank)
            stat.update(pieces=1,boundaries=len(e),rank_id_mismatch=ids!=ri,rank_history_mismatch=e!=re,rank_nonmonotone=any(x[0]>y[0] for x,y in zip(rev,rev[1:])))
            p=prefix_suffix(b,pr,lookup,True);s=prefix_suffix(b,sr,lookup,False);pred=tuple(lookup(p[j],s[j]) for j in range(1,len(b)))
            stat['projection_mismatch']+=pred!=e
            stat['projection_boundary_errors']+=sum(x!=y for x,y in zip(pred,e))
            if (pred!=e or ids!=ri or e!=re) and example is None:example={'group':group,'b':b.hex(),'ref':ids,'rank':ri,'expected':e,'predicted':pred,'rank_history':re}
        results[group]=dict(stat)
    result={'rules':len(tree),'alternative_splits':alt_splits,'late_alternative_splits':late_splits,'groups':results,'first_error':example,'elapsed_s':time.perf_counter()-start};pathlib.Path(a.out).write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
