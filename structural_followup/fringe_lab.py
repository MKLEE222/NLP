"""First-crossing theorem for ordered explicit byte-pair rules.
Run: python fringe_lab.py --merges 8192. Optional --vocab PATH accepts tiktoken
rank file, checks canonical decomposition and uses rank-based reference encoder.
No pretokenization equivalence or performance claim. Fixed leftmost tie-breaking.
"""
import argparse, base64, collections as C, functools, hashlib, itertools, json, random, pathlib, time
from structure_lab import train, files, TRAIN, TEST, PAT
INF=10**12

def run(data, get, trace=False):
    s=[(v,i,i+1) for i,v in enumerate(data)]; e=[None]*max(0,len(data)-1); active=set(); blocked=[]; events=[]
    while len(s)>1:
        cand=[]
        for i,(a,b) in enumerate(zip(s,s[1:])):
            z=get(a[0],b[0])
            if z is not None:cand.append((z,a[1],a[2],b[2],i))
        if not cand:break
        q,l,c,r,i=min(cand); event=(q,l,c,r); events.append(event);e[c-1]=q
        if trace:
            for z,al,ac,ar,j in cand:
                if j!=i and abs(i-j)==1:blocked.append(((z,al,ac,ar),event))
        s[i:i+2]=[(q,l,r)]
    return tuple(v for v,l,r in s),tuple(e),events,blocked

def fringe(t,tree,side):
    # tokens from byte leaf to root; interval [birth,death), no equal-rank births
    nodes=[t]
    while t in tree:
        t=tree[t][side];nodes.append(t)
    nodes.reverse()
    return [(x, -1 if i==0 else x, nodes[i+1] if i+1<len(nodes) else INF) for i,x in enumerate(nodes)]

def predict(L,R,get,mode='exact'):
    # merge the two time-ordered lifetimes; candidate must beat left death,
    # may tie right death. Return first-crossing rank, probe count, candidate list.
    i=j=0; witnesses=[]; probes=0
    while i<len(L) and j<len(R):
        a,ab,ad=L[i];b,bb,bd=R[j];z=get(a,b);probes+=1
        if z is not None and max(ab,bb)<z:
            ok=(z<ad and z<=bd) if mode=='exact' else ((z<ad and z<bd) if mode=='strict' else (z<=ad and z<=bd))
            if ok:witnesses.append(z)
        if ad<=bd:i+=1
        if bd<=ad:j+=1
    # equal death time requires a separate tie consideration? intermediate state
    # after left r but before right r cannot have a crossing of rank r because
    # the new left token has rank r; any later rank sees both deaths.
    return min(witnesses,default=None),probes,witnesses

def main():
    p=argparse.ArgumentParser();p.add_argument('--merges',type=int,default=8192);p.add_argument('--vocab');p.add_argument('--out',default='fringe_results.json');p.add_argument('--pairs',type=int,default=20000);args=p.parse_args();start=time.time();rng=random.Random(20261201)
    if args.vocab:
        raw=pathlib.Path(args.vocab).read_bytes();vocab={int(r):base64.b64decode(b) for b,r in (line.split() for line in raw.splitlines())};ranks={b:i for i,b in vocab.items()};byteids={b[0]:i for i,b in vocab.items() if len(b)==1};get=lambda a,b:ranks.get(vocab[a]+vocab[b]);tree={}
        # run expects initial byte IDs; remap to byte value for reference via permutation.
        # Preserve actual rank order among all merge outputs; base IDs are 0..255 in these vocabularies.
        perm={i:b[0] for i,b in vocab.items() if len(b)==1};vocab={perm.get(i,i):b for i,b in vocab.items()};ranks={b:i for i,b in vocab.items()};get=lambda a,b:ranks.get(vocab[a]+vocab[b]);
        for t,b in sorted(vocab.items()):
            if len(b)>1:
                q,_,_,_=run(b,lambda a,c:(z if (z:=get(a,c)) is not None and z<t else None))
                if len(q)!=2 or get(*q)!=t:raise ValueError(('noncanonical',t,q))
                tree[t]=q
        model={'vocab_sha256':hashlib.sha256(raw).hexdigest(),'source':args.vocab}
    else:
        rules,v=train('\n'.join(s for _,s in files(TRAIN)),args.merges);vocab=dict(enumerate(v));tree={256+i:pair for i,pair in enumerate(rules)};rank={pair:t for t,pair in tree.items()};get=lambda a,b:rank.get((a,b));model={'source':'self-trained explicit rules on Python stdlib','rules':len(rules)}
    assert all(a<t and b<t for t,(a,b) in tree.items())
    @functools.lru_cache(maxsize=200000)
    def enc(b):return run(b,get)[0]
    @functools.lru_cache(maxsize=None)
    def f(t,s):return fringe(t,tree,s)
    stats={};examples={};block=C.Counter();nonmonotone=0;history_bad=0;blocked_examples={};fanout=C.Counter()
    def verify(group,data,c,expected=None):
        nonlocal history_bad
        if expected is None:expected=run(data,get)[1][c-1]
        left,right=enc(data[:c]),enc(data[c:]);L,R=f(left[-1],1),f(right[0],0)
        pred,probes,w=predict(L,R,get);strict=predict(L,R,get,'strict')[0];weak=predict(L,R,get,'weak')[0];d=stats.setdefault(group,C.Counter());d.update(cases=1,cross=expected is not None,mismatch=pred!=expected,strict_mismatch=strict!=expected,weak_mismatch=weak!=expected,probes=probes,multi_witness=len(w)>1);d['max_probes']=max(d['max_probes'],probes)
        for kind,value in [('exact',pred),('strict',strict),('weak',weak)]:
            if value!=expected and kind not in examples:examples[kind]={'data_hex':data.hex(),'cut':c,'expected':expected,'pred':value,'left':L,'right':R}
    words=C.Counter(w.encode() for _,s in files(TEST) for w in PAT.findall(s));
    for b,k in words.items():
        ids,e,ev,bl=run(b,get,True);nonmonotone+=int(any(ev[i][:2]>ev[i+1][:2] for i in range(len(ev)-1)))
        block['selected_unique_pieces']+=len(ev);block['blocked_unique_pieces']+=len(bl);block['selected_weighted']+=len(ev)*k;block['blocked_weighted']+=len(bl)*k;block['same_rank_blocked_weighted']+=sum(x[0]==y[0] for x,y in bl)*k;block['pieces_with_block_weighted']+=bool(bl)*k
        for candidate,killer in bl:
            kind='tie' if candidate[0]==killer[0] else 'priority'
            if kind not in blocked_examples:blocked_examples[kind]={'data_hex':b.hex(),'candidate':candidate,'killer':killer}
        for k2,n in C.Counter(killer for candidate,killer in bl).items():fanout[n]+=k
        for c in range(1,len(b)):verify('heldout_source_all_unique_piece_cuts',b,c,e[c-1])
    tokens=list(vocab)
    for _ in range(args.pairs):
        a,b=rng.choices(tokens,k=2);x,y=vocab[a],vocab[b];verify('random_vocab_pairs',x+y,len(x))
    # Choose rule output and cut at its own canonical split. Plus all cuts of repeated runs.
    for t,(a,b) in tree.items():
        x,y=vocab[a],vocab[b];verify('canonical_rule_cuts',x+y,len(x))
    for ch in b' a0-\n':
        for n in [3,9,33,129]:
            b=bytes([ch])*n;_,e,_,_=run(b,get)
            for c in range(1,n):verify('repeat_all_cuts',b,c,e[c-1])
    # A small multilingual sample, not a representative dataset; raw BPE across bytes.
    for s in ['\u673a\u5668\u5b66\u4e60\u4e2d\u7684\u5206\u8bcd\u7b97\u6cd5','\u65e5\u672c\u8a9e\u306e\u30c6\u30ad\u30b9\u30c8','the quick brown fox jumps over the lazy dog','caf\u00e9 na\u00efve \U0001f600']:
        b=s.encode();_,e,_,_=run(b,get)
        for c in range(1,len(b)):verify('small_multilingual_raw_bytes',b,c,e[c-1])
    # Factor the incompatibility relation into rule-indexed rectangles. For the
    # canonical explicit model every pair belongs to at most one rectangle.
    geom={}
    if not args.vocab:
        by_left=C.defaultdict(list);by_right=C.defaultdict(list)
        for r,(a,b) in tree.items():by_left[a].append(r);by_right[b].append(r)
        ls=C.defaultdict(list);rs=C.defaultdict(list)
        for t in vocab:
            for a,lo,hi in f(t,1):
                for r in by_left[a]:
                    if lo<r<hi:ls[r].append(t)
            for b,lo,hi in f(t,0):
                for r in by_right[b]:
                    if lo<r<=hi:rs[r].append(t)
        rows=[0]*len(vocab);area=0;overlap=0;members=0;rect_count=0;largest=[]
        for r in tree:
            l,rset=ls[r],rs[r]
            if not l or not rset:continue
            rect_count+=1;members+=len(l)+len(rset);area+=len(l)*len(rset);mask=sum(1<<j for j in rset)
            for i in l:
                overlap+=(rows[i]&mask).bit_count();rows[i]|=mask
            largest.append((len(l)*len(rset),r,len(l),len(rset)))
        geom={'vocab_size':len(vocab),'possible_pairs':len(vocab)**2,'nonempty_rectangles':rect_count,'membership_entries':members,'area_sum':area,'union_size':sum(row.bit_count() for row in rows),'duplicate_coverage':overlap,'largest_rectangles':sorted(largest,reverse=True)[:5]}
    result={'geometry':geom,'blocked_examples':blocked_examples,'weighted_blocker_fanout':fanout,'model':model,'holdout_unique_pieces':len(words),'holdout_piece_occurrences':sum(words.values()),'groups':stats,'blockers':block,'nonmonotone_holdout_pieces':nonmonotone,'examples':examples,'elapsed':time.time()-start};pathlib.Path(args.out).write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
