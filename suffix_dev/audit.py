import sys,base64,json,random,collections
from pathlib import Path
def audit(name,log):
    V={base64.b64decode(k):int(v) for k,v in map(bytes.split,Path(name).read_bytes().splitlines())}
    inf=10**10
    def run(x,events=None):
        a=[x[i:i+1] for i in range(len(x))]
        peak=-1
        while len(a)>1:
            r,i=min((V.get(a[i]+a[i+1],inf),i) for i in range(len(a)-1))
            if r==inf: break
            peak=max(peak,r)
            if i==0:
                if events is not None: events.append((a[0],peak))
                peak=-1
            a[i:i+2]=[a[i]+a[i+1]]
        return a
    # right fragment -> last byte on left -> minimum crossing rank
    cross=collections.defaultdict(dict)
    for x,r in V.items():
        for i in range(1,len(x)):
            if x[:i] in V and x[i:] in V:
                d=cross[x[i:]]
                d[x[i-1]]=min(r,d.get(x[i-1],inf))
    masks={}
    for x in V:
        events=[]
        if run(x,events)!=[x]: continue
        mask=0
        for y,deadline in events:
            for b,r in cross[y].items():
                if r<=deadline: mask|=1<<b
        masks[x]=mask
    # Whole-piece reverse decoding with an ordinary greedy fallback.
    L=max(map(len,V))
    def decode(x,c):
        tail=[]
        while x:
            for i in range(max(0,len(x)-L),len(x)):
                c['probes']+=1
                t=x[i:]
                if t in V: break
            if t not in masks or (i and masks[t]>>x[i-1]&1):
                c['fallback']+=1
                c['remaining']+=len(x)
                return run(x)+tail[::-1]
            c['direct']+=1
            tail.append(t)
            x=x[:i]
        return tail[::-1]
    tokens=sorted(V,key=V.get)
    rng=random.Random(123)
    c=collections.Counter()
    for _ in range(50000):
        z=rng.choice(tokens)+rng.choice(tokens)
        a=run(z)
        for i in range(len(z)):
            t=z[i:]
            if t in V: break
        if i==0 or len(t)<2: continue
        c['eligible']+=1
        ok=a[-1]==t
        c['true']+=ok
        if t in masks and not (masks[t]>>z[i-1])&1:
            assert ok and a==run(z[:i])+[t]
            c['cert']+=1
    for pool in (tokens,tokens[:1024]):
        rng=random.Random(456)
        stats=collections.Counter()
        for _ in range(10000):
            z=b''.join(rng.choices(pool,k=5))
            stats['bytes']+=len(z)
            assert [V[t] for t in decode(z,stats)]==[V[t] for t in run(z)]
        print(name,len(pool),stats)
    print(name,len(V),len(masks),len(set(masks.values())),c)
    sums=collections.Counter()
    for line in open(log):
        if not line.startswith('DAG|2|'): continue
        _,_,k,s,p,_=line.split('|')
        k=int(k)
        s=json.loads(s)
        p=json.loads(p)
        n=len(s)
        chain=set()
        i=n
        while i:
            chain.add(i)
            i-=s[i-1]
        active=set(chain)
        for i in range(n,0,-1):
            if i in active: active.update(j for j in p[i] if j)
        sums.update(n=n,D=len(chain),C=len(active),online=n-k,out=sum(i not in active for i in range(k+1,n+1)))
        # Counterfactual only: delete reads for multi-byte nodes with <=1 read
        reduced=set(chain)
        for i in range(n,k,-1):
            if i in reduced and (s[i-1]==1 or len(p[i])>1):
                reduced.update(j for j in p[i] if j)
        sums['delta']+=len([i for i in active-reduced if i>k])
    print(sums)
if __name__=='__main__': audit(*sys.argv[1:])
