"""Fixed-context real-edit probe. Run: python probes/barrier_interval.py PATH_TO_EDITING_TRACES"""
import sys,gzip,json,bisect
from collections import Counter
from functools import lru_cache
from pathlib import Path
import regex,tiktoken

def events(path):
    with gzip.open(path,'rt') as f: d=json.load(f)
    seq=[item for txn in d['txns'] for item in txn['patches']]
    starts=[len(seq)*i//4 for i in (1,2,3)]
    txt=d['startContent']
    for i,(p,n,x) in enumerate(seq):
        if any(k<=i<k+320 for k in starts):
            a=max(0,p-96); b=p+n+96
            yield txt[a:b],p-a,p+n-a,x
        txt=txt[:p]+x+txt[p+n:]
    assert txt==d['endContent']

def probe(vocab,root):
    enc=tiktoken.get_encoding(vocab); pat=regex.compile(enc._pat_str)
    raw=lambda s: enc._core_bpe.encode_single_piece(s) if s else []; dec=lru_cache(None)(enc.decode_single_token_bytes)
    @lru_cache(None)
    def incompatible(u,v):return raw(dec(u)+dec(v))!=[u,v]
    def check(ids,P):
        bounds=set(); essential=set(); k=0
        for u,v in zip(ids,ids[1:]):
            k+=len(dec(u)); bounds.add(k)
            if incompatible(u,v):essential.add(k)
        return P<=bounds,essential<=P,essential
    out={}
    for name in ('rustcode','sveltecomponent','seph-blog1'):
        c=Counter(); ex=[]
        for old,p,q,x in events(root/'sequential_traces'/(name+'.json.gz')):
            new=old[:p]+x+old[q:]; dat=new.encode()
            parts=[m.group().encode() for m in pat.finditer(new)]
            assert b''.join(parts)==dat
            P=set(); k=0
            for s in parts[:-1]:k+=len(s);P.add(k)
            gold=enc.encode_ordinary(new)
            assert [i for s in parts for i in raw(s)]==gold
            good1,good2,K=check(gold,P)
            assert good1 and good2
            blocks=[0,*sorted(K),len(dat)]
            sparse=[i for a,b in zip(blocks,blocks[1:]) for i in raw(dat[a:b])]
            c['sparse_mismatch']+=sparse!=gold
            # Independently vary the partition while keeping target IDs fixed.
            token_cuts=set(); k=0
            for u in gold[:-1]: k+=len(dec(u));token_cuts.add(k)
            for stage,Z in enumerate((K | {i for i in token_cuts if i%3==1},K-{min(K)} if K else K,
                                      P | {next((i for i in range(1,len(dat)) if i not in token_cuts),0)})):
                Z=Z-{0}; cuts=[0,*sorted(Z),len(dat)]
                result=[u for a,b in zip(cuts,cuts[1:]) for u in raw(dat[a:b])]
                pred=K<=Z<=token_cuts
                c['partition_trials']+=1;c['partition_negative']+=not pred
                c['partition_mismatch']+=pred!=(result==gold)
            c['regex_cuts']+=len(P); c['necessary_cuts']+=len(K)
            oldids=enc.encode_ordinary(old); off=[0]
            for u in oldids:off.append(off[-1]+len(dec(u)))
            l=bisect.bisect_right(off,len(old[:p].encode()))-1; r=bisect.bisect_left(off,len(old[:q].encode()))
            shift=len(dat)-off[-1]
            anyok=False
            for extra in (0,1,2):
                i=max(0,l-extra);j=min(len(oldids),r+extra)
                trial=oldids[:i]+raw(dat[off[i]:off[j]+shift])+oldids[j:]
                assert b''.join(map(dec,trial))==dat
                ok1,ok2,_=check(trial,P); ok=ok1 and ok2
                c['false_accept']+=ok and trial!=gold
                c['false_reject']+=not ok and trial==gold
                c['both_fail']+=not ok1 and not ok2
                c['crosses_regex_only']+=not ok1 and ok2
                c['unshielded_only']+=ok1 and not ok2
                c['accept_radius_'+str(extra)]+=ok; anyok|=ok
                c['candidates']+=1
                if not ok and len(ex)<4: ex.append(dict(i=c['edits'],radius=extra,cross=not ok1,unshielded=not ok2))
            c['any_accept']+=anyok;c['edits']+=1
        out[name]=dict(c);print(vocab,name,dict(c),file=sys.stderr,flush=True)
    return out
if __name__=='__main__':
    print(json.dumps({v:probe(v,Path(sys.argv[1])) for v in ('cl100k_base','o200k_base')},indent=2))
