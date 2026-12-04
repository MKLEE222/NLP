"""Exact interval geometry for canonical explicit BPE. No native tokenizer claim."""
import collections as C, bisect, random, time, json, argparse, pathlib, itertools
from structure_lab import train, files, TRAIN, TEST, PAT
from fringe_lab import run, fringe, predict
INF=10**12

def forest(tree, n, side):
    kids=[[] for _ in range(n)]
    for t,(a,b) in sorted(tree.items()): kids[(a,b)[side]].append(t)
    lo=[0]*n; pos=[0]*n; order=[]
    def dfs(t):
        lo[t]=len(order)
        for c in kids[t]: dfs(c)
        pos[t]=len(order);order.append(t)
    for t in range(n):
        if t not in tree: dfs(t)
    assert len(order)==n
    return kids,lo,pos,order

def rects(tree,n):
    lf=forest(tree,n,1);rf=forest(tree,n,0)
    def interval(f,t,r,strict):
        kids,lo,pos,_=f
        i=(bisect.bisect_right if strict else bisect.bisect_left)(kids[t],r)
        return (lo[kids[t][i]] if i<len(kids[t]) else pos[t],pos[t])
    return lf,rf,[(r,*interval(lf,a,r,True),*interval(rf,b,r,False)) for r,(a,b) in tree.items()]

class Index:
    # Decompose x interval into canonical segment-tree nodes. At each node all y
    # intervals must be disjoint. Sweep verifies global disjointness separately.
    def __init__(self,n,rect):
        self.N=1<<(n-1).bit_length(); buckets=C.defaultdict(list)
        for r,x0,x1,y0,y1 in rect:
            a=x0+self.N;b=x1+self.N+1
            while a<b:
                if a&1:buckets[a].append((y0,y1,r));a+=1
                if b&1:b-=1;buckets[b].append((y0,y1,r))
                a//=2;b//=2
        self.nodes={}
        for k,v in buckets.items():
            v.sort();assert all(a[1]<b[0] for a,b in zip(v,v[1:]));self.nodes[k]=([a[0] for a in v],v)
        self.entries=sum(len(v[1]) for v in self.nodes.values())
    def query(self,x,y):
        k=x+self.N
        while k:
            if k in self.nodes:
                starts,v=self.nodes[k];j=bisect.bisect_right(starts,y)-1
                if j>=0 and y<=v[j][1]:return v[j][2]
            k//=2
        return None

def global_overlap(n,rect):
    # Range-add segment tree, sweep x; max active coverage across all integer cells.
    events=C.defaultdict(list)
    for r,a,b,c,d in rect:events[a].append((c,d+1,1));events[b+1].append((c,d+1,-1))
    N=1<<(n-1).bit_length();mx=[0]*(2*N);lazy=[0]*(2*N)
    def add(k,l,h,a,b,v):
        if a<=l and h<=b:mx[k]+=v;lazy[k]+=v;return
        m=(l+h)//2
        if a<m:add(k*2,l,m,a,b,v)
        if b>m:add(k*2+1,m,h,a,b,v)
        mx[k]=lazy[k]+max(mx[k*2],mx[k*2+1])
    peak=0
    for x in sorted(events):
        for a,b,v in events[x]:add(1,0,N,a,b,v)
        peak=max(peak,mx[1])
    assert mx[1]==0
    return peak

def trie(vocab):
    root={}
    for t,b in enumerate(vocab):
        p=root
        for c in reversed(b):p=p.setdefault(c,{})
        p[-1]=t
    return root

def dp(b,root,compatible,stats=None):
    # Prefix DP: try longest matched suffix first, then compatibility with the
    # already solved prefix. No merge queue and no global candidate scheduling.
    last=[None]*(len(b)+1)
    for j in range(1,len(b)+1):
        p=root;candidates=[]
        for i in range(j-1,-1,-1):
            p=p.get(b[i]);
            if p is None:break
            if -1 in p:candidates.append((i,p[-1]))
        for i,t in reversed(candidates):
            if stats is not None:stats['candidate_tests']+=1
            if i==0 or compatible(last[i],t):last[j]=t;break
        else:raise AssertionError(('no valid prefix',b,j))
    out=[];j=len(b)
    while j:
        t=last[j];out.append(t);j-=LENGTHS[t]
    return tuple(reversed(out))

def main():
    global LENGTHS
    ap=argparse.ArgumentParser();ap.add_argument('--merges',type=int,default=8192);ap.add_argument('--out',required=True);a=ap.parse_args();start=time.perf_counter();rng=random.Random(20261202)
    rules,vocab=train('\n'.join(s for _,s in files(TRAIN)),a.merges);n=len(vocab);tree={256+i:p for i,p in enumerate(rules)};rank={p:t for t,p in tree.items()};get=lambda a,b:rank.get((a,b));LENGTHS=list(map(len,vocab))
    # Certify canonicality by independent reference encoding of every token.
    assert all(run(b,get)[0]==(t,) for t,b in enumerate(vocab))
    fr=[(fringe(t,tree,1),fringe(t,tree,0)) for t in range(n)]
    lf,rf,rect=rects(tree,n);X,Y=lf[2],rf[2];idx=Index(n,rect);peak=global_overlap(n,rect)
    assert peak==1
    # Independently expand membership via old fringe definition. Compare exact
    # sets to interval representation without relying on shared forest traversal.
    byleft=C.defaultdict(list);byright=C.defaultdict(list)
    for r,(u,v) in tree.items():byleft[u].append(r);byright[v].append(r)
    ls=C.defaultdict(set);rs=C.defaultdict(set)
    for t,(L,R) in enumerate(fr):
        for u,b,d in L:
            for r in byleft[u]:
                if b<r<d:ls[r].add(t)
        for v,b,d in R:
            for r in byright[v]:
                if b<r<=d:rs[r].add(t)
    for r,a0,a1,b0,b1 in rect:assert ls[r]==set(lf[3][a0:a1+1]) and rs[r]==set(rf[3][b0:b1+1])
    # Stratified pair query: uniform and rectangle-positive (harder test).
    pairs=[(rng.randrange(n),rng.randrange(n)) for _ in range(20000)]
    for r,x0,x1,y0,y1 in rect:pairs.append((lf[3][rng.randint(x0,x1)],rf[3][rng.randint(y0,y1)]))
    geom=lambda u,v:idx.query(X[u],Y[v]);fquery=lambda u,v:predict(fr[u][0],fr[v][1],get)[0]
    for u,v in pairs:
        ref=run(vocab[u]+vocab[v],get)[1][len(vocab[u])-1]
        assert geom(u,v)==fquery(u,v)==ref
    # Time identical query workload; includes coordinate lookup, no pair cache.
    def bench(fn):
        ts=[]; checksum=0
        for _ in range(5):
            t=time.perf_counter();checksum=sum((fn(u,v) or 0) for u,v in pairs);ts.append(time.perf_counter()-t)
        return {'median_ms':sorted(ts)[2]*1000,'checksum':checksum}
    qtimes={k:bench(f) for k,f in [('fringe',fquery),('interval_index',geom)]}
    root=trie(vocab);words=C.Counter(w.encode() for _,s in files(TEST) for w in PAT.findall(s));raw=list(words)
    stress=[bytes([c])*n for c in b' a0-\n' for n in [33,129,513,1025]]
    stress += [s.encode() for s in ['机器学习分词算法','日本語のテキスト','cafe\u0301 😀 alpha','aabaaaab']]
    workloads=raw+stress; stats=C.Counter();refids=[run(b,get)[0] for b in workloads]
    for b,ref in zip(workloads,refids):
        assert dp(b,root,lambda u,v:geom(u,v) is None,stats)==ref
        assert dp(b,root,lambda u,v:fquery(u,v) is None)==ref
    def encbench(fn,items):
        times=[];checksum=0
        for _ in range(5):
            t=time.perf_counter();checksum=sum(len(fn(b)) for b in items);times.append(time.perf_counter()-t)
        return {'median_ms':sorted(times)[2]*1000,'checksum':checksum}
    # Stronger local heap baseline rather than repeated full scans.
    import heapq
    def heapenc(b):
        k=len(b);s=list(b);prev=list(range(-1,k-1));nxt=list(range(1,k+1));alive=[True]*k;h=[]
        def push(i):
            if i>=0 and nxt[i]<k:
                j=nxt[i];r=get(s[i],s[j]);
                if r is not None:heapq.heappush(h,(r,i,j,s[i],s[j]))
        for i in range(k-1):push(i)
        while h:
            r,i,j,u,v=heapq.heappop(h)
            if not alive[i] or not alive[j] or nxt[i]!=j or s[i]!=u or s[j]!=v:continue
            s[i]=r;alive[j]=False;nxt[i]=nxt[j]
            if nxt[j]<k:prev[nxt[j]]=i
            push(prev[i]);push(i)
        return tuple(v for i,v in enumerate(s) if alive[i])
    for b,ref in zip(workloads,refids):assert heapenc(b)==ref
    fns={'heap':heapenc,'fringe_dp':lambda b:dp(b,root,lambda u,v:fquery(u,v) is None),'geometry_dp':lambda b:dp(b,root,lambda u,v:geom(u,v) is None)}
    times={group:{name:encbench(fn,items) for name,fn in fns.items()} for group,items in [('unique_heldout_pieces',raw),('stress',stress)]}
    result={'rules':len(tree),'vocab':n,'rectangles':len(rect),'all_pairs':n*n,'area':sum((b-a+1)*(d-c+1) for r,a,b,c,d in rect),'max_overlap':peak,'explicit_memberships':sum(len(ls[r])+len(rs[r]) for r in tree),'interval_endpoints':4*len(rect),'index_entries':idx.entries,'index_nodes':len(idx.nodes),'pair_checks':len(pairs),'pair_errors':0,'pair_times':qtimes,'heldout_unique_pieces':len(raw),'heldout_piece_occurrences':sum(words.values()),'stress_pieces':len(stress),'encoding_errors':0,'dp_candidate_tests':stats['candidate_tests'],'encoding_times':times,'elapsed_s':time.perf_counter()-start}
    pathlib.Path(a.out).write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
