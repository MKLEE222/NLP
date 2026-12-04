"""Certified eventual periodicity of first-token tables for periodic raw bytes."""
import argparse, functools, json, random
from collections import Counter
from pathlib import Path

def primitive(w):
    return next(w[:q] for q in range(1,len(w)+1) if len(w)%q==0 and w[:q]*(len(w)//q)==w)

def take(w,phase,n):
    return (w*((phase+n+len(w)-1)//len(w)+1))[phase:phase+n]

class CycleTable:
    def __init__(self,w,ranks,by_id,compatible,limit):
        self.w=primitive(w); self.p=len(self.w); self.by_id=by_id
        D=max(map(len,ranks))
        matches=[]
        for p in range(self.p):
            probe=take(self.w,p,D)
            matches.append([(d,ranks[probe[:d]]) for d in range(1,D+1) if probe[:d] in ranks])
        self.M=max(d for row in matches for d,t in row)
        self.table=[(None,)*self.p];self.seen={};self.period=None;self.start=None
        for n in range(1,limit+1):
            row=[]
            for p in range(self.p):
                possible=[]
                for d,t in matches[p]:
                    if d>n:break
                    if d==n or compatible(t,self.table[n-d][(p+d)%self.p]):possible.append(t)
                assert len(possible)==1,(self.w,p,n,possible)
                row.append(possible[0])
            self.table.append(tuple(row))
            if n>=self.M:
                state=tuple(self.table[n-self.M+1:n+1])
                old=self.seen.get(state)
                if old is not None:
                    self.start=old-self.M+1;self.period=n-old
                    break
                self.seen[state]=n
    def first(self,p,n):
        if n>=len(self.table):
            if self.period is None:raise ValueError('no repeated recurrence state within budget')
            n=self.start+(n-self.start)%self.period
        return self.table[n][p]
    def compressed(self,p,n):
        if n>=len(self.table) and self.period is None:raise ValueError('cycle not detected')
        chunks=[];out=[];seen={};steps=0
        accelerate=self.period is not None
        while n>0:
            if accelerate and n>=self.start:
                key=(p,n%self.period)
                old=seen.get(key)
                if old is not None:
                    prev,i=old;span=prev-n
                    assert span>0 and span%self.period==0 and span%self.p==0
                    k=(n-self.start)//span
                    if k:
                        if i:chunks.append((tuple(out[:i]),1))
                        chunks.append((tuple(out[i:]),1+k))
                        n-=k*span;out=[];accelerate=False
                        continue
                else:seen[key]=(n,len(out))
            t=self.first(p,n);out.append(t)
            d=len(self.by_id[t]);p=(p+d)%self.p;n-=d;steps+=1
        if out:chunks.append((tuple(out),1))
        return chunks,steps
    def words(self,chunks):
        return [t for w,count in chunks for _ in range(count) for t in w]
    def audit_stream(self,chunks,p,n):
        pos=0
        for ids,count in chunks:
            data=b''.join(self.by_id[t] for t in ids)
            assert count>0 and data==take(self.w,(p+pos)%self.p,len(data))
            assert count==1 or len(data)%self.p==0
            pos+=len(data)*count
        assert pos==n

CASES={
 'space':b' ', 'a':b'a', 'newline':b'\n', 'indent':b'\n  ',
 'binary':b'ab','shifted_repeat':b'aaaab','digits':b'123','alphanum':b'a1b02x',
 'phrase':b'hello ', 'code':b'::<T>();','json':b'{"x":0},','punctuation':b'::=><-',
 'jp':'日本語'.encode(),'combining':'e\u0301'.encode(),'emoji':'👩‍💻'.encode(),
 'random_ascii':bytes(random.Random(28671).sample(range(33,126),19)),
}

def study(enc,cap):
    r=enc._mergeable_ranks;by_id={i:b for b,i in r.items()}
    raw=enc._core_bpe.encode_single_piece
    @functools.lru_cache(maxsize=200000)
    def compatible(a,b):
        return raw(by_id[a]+by_id[b])==[a,b]
    out={}
    for name,w in CASES.items():
        tab=CycleTable(w,r,by_id,compatible,cap)
        checks=0;skipped=0
        for p in range(tab.p):
            for n in sorted(set(range(0,2*tab.M+10,9))|{257,511,1024,2048}):
                if tab.period is None and n>=len(tab.table):
                    skipped+=1;continue
                chunks,_=tab.compressed(p,n);tab.audit_stream(chunks,p,n)
                expected=raw(take(tab.w,p,n)) if n else []
                assert tab.words(chunks)==expected,(enc.name,name,p,n)
                checks+=1
        big=[]
        if tab.period:
            for p in sorted({0,tab.p//2,tab.p-1}):
                n=10**12+17
                chunks,steps=tab.compressed(p,n);tab.audit_stream(chunks,p,n)
                tokens=sum(len(ids)*count for ids,count in chunks)
                stored=sum(map(lambda t:len(t[0]),chunks))
                assert tokens>0 and stored<=steps
                big.append(dict(phase=p,length=n,tokens=tokens,stored_ids=stored,emit_steps=steps,chunks=chunks))
        out[name]={'motif_hex':w.hex(),'primitive_bytes':tab.p,'max_matching_token_bytes':tab.M,
                   'state_history_through':len(tab.table)-1,'period_start':tab.start,
                   'certified_period':tab.period,'native_checks':checks,'skipped_native_checks':skipped,'symbolic_queries':big}
    return out

if __name__=='__main__':
    import tiktoken
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--cap',type=int,default=8192);args=ap.parse_args()
    data={name:study(tiktoken.get_encoding(name),args.cap) for name in ('cl100k_base','o200k_base')}
    args.out.write_text(json.dumps(data,indent=2)+'\n')
