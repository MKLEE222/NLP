"""Raw-byte BPE diagnostic, no performance or production end-to-end claim.
First-crossing ranks obtained by slow standalone pair encoding, not a fast index.
Known byte edit positions; minimality only for contiguous token-aligned repair
with untouched exterior tokens at aligned spans. No new GitHub changes.
"""
import base64, bisect, functools, json, pathlib, random, collections, sys, itertools

def probe(ranks, cases):
    words={r:b for b,r in ranks.items()}
    inf=max(ranks.values())+1
    @functools.lru_cache(maxsize=30000)
    def enc(b):
        seq=[(bytes([c]),i,i+1) for i,c in enumerate(b)];events=[]
        while len(seq)>1:
            r,i=min((ranks.get(a[0]+z[0],inf),i) for i,(a,z) in enumerate(zip(seq,seq[1:])))
            if r==inf:break
            a,z=seq[i:i+2];events.append((r,a[2]));seq[i:i+2]=[(a[0]+z[0],a[1],z[2])]
        assert all(a[0]<=b[0] for a,b in zip(events,events[1:])),events
        return tuple(ranks[b] for b,_,_ in seq),tuple(events)
    @functools.lru_cache(maxsize=30000)
    def Q(a,b):
        return next((r for r,c in enc(words[a]+words[b])[1] if c==len(words[a])),inf)
    stats=collections.defaultdict(collections.Counter);example=None
    for group,old,p,q,ins in cases:
        new=old[:p]+ins+old[q:];ids,_=enc(old);gold,events=enc(new)
        off=[0]
        for t in ids:off.append(off[-1]+len(words[t]))
        lo0=bisect.bisect_right(off,p)-1;hi0=bisect.bisect_left(off,q)
        delta=len(ins)-(q-p)
        pref=0
        while pref<lo0 and pref<len(gold) and ids[pref]==gold[pref]:pref+=1
        tail=0
        while tail<len(ids)-hi0 and tail<len(gold)-pref and ids[-tail-1]==gold[-tail-1]:tail+=1
        target=(pref,len(ids)-tail)
        def repair(order):
            lo,hi=lo0,hi0;queries=0;volume=0;loops=0
            while True:
                a,b=off[lo],off[hi]+delta;core=new[a:b];mid=enc(core)[0];volume+=len(core);loops+=1
                if mid:
                    l=Q(ids[lo-1],mid[0]) if lo else inf
                    r=Q(mid[-1],ids[hi]) if hi<len(ids) else inf
                    queries+=bool(lo)+bool(hi<len(ids))
                else:
                    l=r=Q(ids[lo-1],ids[hi]) if lo and hi<len(ids) else inf
                    queries+=bool(lo and hi<len(ids))
                if order:
                    actual=next(((v,j) for v,j in events if (lo and j==a) or (hi<len(ids) and j==b)),(inf,-1))
                    pred=(min(l,r),a if l<=r else b) if min(l,r)<inf else (inf,-1)
                    assert actual==pred,(old,p,q,ins,lo,hi,actual,pred)
                if l==r==inf:
                    assert ids[:lo]+mid+ids[hi:]==gold
                    return lo,hi,queries,volume,loops
                if not mid:
                    assert lo and hi<len(ids);lo-=1;hi+=1
                elif order:
                    if l<=r:lo-=1
                    else:hi+=1
                else:
                    lo-=l<inf;hi+=r<inf
        a=repair(True);b=repair(False)
        assert a[:2]==target,(old,p,q,ins,a,target,b)
        assert b[0]<=a[0] and b[1]>=a[1]
        st=stats[group];st.update(cases=1,ordered_exact_minimal=1,simultaneous_overshoot=int(a[:2]!=b[:2]),extra_tokens=a[0]-b[0]+b[1]-a[1],ordered_volume=a[3],simultaneous_volume=b[3],ordered_queries=a[2],simultaneous_queries=b[2],ordered_loops=a[4],simultaneous_loops=b[4],full_new_bytes=len(new),minimal_core_bytes=off[a[1]]+delta-off[a[0]])
        if example is None and a[:2]!=b[:2]:example=dict(old=old.hex(),p=p,q=q,insert=ins.hex(),ordered=a[:2],simultaneous=b[:2],oracle=target)
    return {'groups':stats,'first_overshoot_example':example}

def make_cases():
    from structure_lab import files,TEST,PAT
    rng=random.Random(481203)
    words=[w.encode() for _,s in files(TEST) for w in PAT.findall(s) if len(w)>=4]
    cases=[]
    def add(group,old):
        p=rng.randrange(len(old)+1);q=min(len(old),p+rng.randrange(0,5));ins=rng.choice([b'',b'a',b' ',b'ab',b'123',b'_',b'xyz',b'\xe6\xb1\x89']);cases.append((group,old,p,q,ins))
    for _ in range(1200):add('source_derived_raw_short',rng.choice(words))
    for _ in range(600):add('constructed_long_raw',b''.join(rng.choice(words) for _ in range(rng.randrange(8,20))))
    for pat in [b'a',b'ab',b'abc',b' ',b'0',b'=-',b'\xe6\xb1\x89',b'aaaaab']:
        for _ in range(30):add('repetitive_raw',pat*rng.randrange(16,65))
    return cases

if __name__=='__main__':
    tiny={bytes([i]):i for i in range(256)};tiny.update({b'bc':256,b'ab':257});print('toy',json.dumps(probe(tiny,[('toy',b'ac',1,1,b'b')])),flush=True)
    cases=make_cases();results={}
    for path in sys.argv[1:]:
        raw=pathlib.Path(path).read_bytes();ranks={base64.b64decode(b):int(i) for b,i in map(bytes.split,raw.splitlines())}
        result=probe(ranks,cases);results[pathlib.Path(path).stem]=result;print(pathlib.Path(path).stem,json.dumps(result),flush=True)
    pathlib.Path('/mnt/data/bpe_math/priority_repair_probe.json').write_text(json.dumps(results,indent=2))
