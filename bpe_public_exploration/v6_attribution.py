"""Diagnostic only: V6 regression corpus, no independent promotion claim.
A = matched native; P = piece native without old lex; B = recover old IDs
from existing blocks; C = same state plus bilateral repair; D = C with
native fallback at first incompatible seam (avoid repeated widening).
All modes return fresh complete IDs; all state costs timed. D is a
control, not a new general repair theorem.
"""
import argparse
from bisect import bisect_left,bisect_right
from collections import Counter,defaultdict
from functools import lru_cache
from array import array
import gc,json,os,random,statistics,time
from pathlib import Path
import tiktoken
import experiment as v5
import v6_confirm as v6
from v6_repair import Document,repair

MODES=("matched_native","piece_native","paper","bilateral","P","B","C","D")
tick=time.perf_counter_ns

class Meter:
    def __init__(self,enc):
        self.enc=enc
        self.counts=Counter()
    def __getattr__(self,k):
        return getattr(self.enc,k)
    def encode_ordinary(self,s):
        t=tick()
        x=self.enc.encode_ordinary(s)
        dt=tick()-t
        self.counts.update(ordinary_calls=1,ordinary_bytes=len(s.encode()),ordinary_ns=dt)
        return x
    def _encode_single_piece(self,b):
        t=tick()
        x=self.enc._encode_single_piece(b)
        dt=tick()-t
        self.counts.update(piece_calls=1,piece_bytes=len(b),piece_ns=dt)
        return x

def bounded(old,ids,new,k,stats):
    # Same initial token-aligned core as bilateral, one seam check.
    p=0
    n=min(len(old),len(new))
    while p<n and old[p]==new[p]: p+=1
    s=0
    while s<n-p and old[-s-1]==new[-s-1]: s+=1
    if not (p or s): return k.encode(new)
    offsets=[0]
    for t in ids: offsets.append(offsets[-1]+len(k.words(t)))
    lo=bisect_right(offsets,p)-1
    hi=bisect_left(offsets,len(old)-s)
    core=new[offsets[lo]:len(new)-(len(old)-offsets[hi])]
    mid=k.encode(core) if core else []
    if mid:
        a=lo>0 and not k.can_join(ids[lo-1],mid[0])
        b=hi<len(ids) and not k.can_join(mid[-1],ids[hi])
    else:
        a=b=lo>0 and hi<len(ids) and not k.can_join(ids[lo-1],ids[hi])
    if a or b:
        stats["first_conflict_fallback"]+=1
        return k.encode(new)
    return ids[:lo]+mid+ids[hi:]

class Reuse(Document):
    def __init__(self,enc,s,mode,profile=False):
        super().__init__(enc,s,mode)
        self.length=lru_cache(32768)(lambda t:len(self.kernel.words(t)))
        self.profile=profile

    def old_state(self,li,ri,p,q,a):
        # Extract exact old piece IDs by intersecting old lexer spans with
        # already-owned token spans. No call to native encoding.
        by_text={}
        left=right=None
        for j in range(li,ri):
            start,end=self.c[j:j+2]
            ids=self.blocks[j]
            raw=self.s[start:end]
            i=byte=0
            for m in self.pat.finditer(raw):
                s=m.group()
                size=len(s.encode())
                target=byte+size
                begin=i
                while byte<target and i<len(ids):
                    byte+=self.length(ids[i]); i+=1
                if byte!=target:
                    raise AssertionError(("old token crosses certified piece",j,m.span()))
                row=ids[begin:i]
                by_text[s]=row
                x,y=start+m.start(),start+m.end()
                if x<=p<y: left=(s,row)
                if x<q<=y: right=(s,row)
                self.stats["old_pieces"]+=1
                self.stats["old_ids_scanned"]+=len(row)
            assert i==len(ids)
            self.stats["old_lex_bytes"]+=len(raw.encode())
        return by_text,left,right

    def edit(self,edit):
        p,q,x=edit
        li=max(0,bisect_left(self.c,p)-1)
        ri=min(len(self.c)-1,bisect_right(self.c,q))
        a,b=self.c[li],self.c[ri]
        updated=v5.replace(self.s,edit)
        shift=len(x)-(q-p)
        window=updated[a:b+shift]
        cuts=v5.general_cuts(window)
        known={self.s[s:e]:row for s,e,row in zip(self.c[li:ri],self.c[li+1:ri+1],self.blocks[li:ri])}
        fresh=[]
        old=None
        for l,r in zip(cuts,cuts[1:]):
            text=window[l:r]
            ids=known.get(text)
            if ids is None: ids=self.cache.get(text)
            if ids is not None:
                self.stats["reused_blocks"]+=1
            else:
                if self.mode!="P" and old is None:
                    t=tick() if self.profile else 0
                    old=self.old_state(li,ri,p,q,a)
                    if self.profile:self.stats["old_state_ns"]+=tick()-t
                ids=[]
                self.stats["new_lex_bytes"]+=len(text.encode())
                for m in self.pat.finditer(text):
                    word=m.group()
                    s,e=a+l+m.start(),a+l+m.end()
                    part=word.encode()
                    if old is not None and word in old[0]:
                        piece=old[0][word]
                        self.stats["reused_old_pieces"]+=1
                    else:
                        original=None
                        if old is not None:
                            if s<=p<e: original=old[1]
                            if original is None and s<p+len(x)<=e: original=old[2]
                        if original is None or self.mode in ("P","B"):
                            piece=self.pieces_native(part)
                        else:
                            t=tick() if self.profile else 0
                            self.stats["repair_attempts"]+=1
                            if self.mode=="C":
                                piece=repair(original[0].encode(),original[1],part,self.kernel,"bilateral",self.stats)
                            else:
                                piece=bounded(original[0].encode(),original[1],part,self.kernel,self.stats)
                            if self.profile:self.stats["repair_ns_inclusive"]+=tick()-t
                    ids.extend(piece)
            self.cache[text]=ids
            self.cache.move_to_end(text)
            if len(self.cache)>4096:self.cache.popitem(last=False)
            fresh.append(ids)
        self.s=updated
        self.blocks[li:ri]=fresh
        self.c=self.c[:li]+[a+i for i in cuts]+[i+shift for i in self.c[ri+1:]]
        t=tick() if self.profile else 0
        result=self.output()
        if self.profile:self.stats["output_ns"]+=tick()-t
        return result

def build(enc,s,m,profile=False):
    return Reuse(enc,s,m,profile) if m in ("P","B","C","D") else Document(enc,s,m)

def one(enc,prepared,m,profile=False):
    agg=Counter()
    init=edits=0
    for name,src,es,ref in prepared:
        meter=Meter(enc) if profile else enc
        t=tick()
        st=build(meter,src,m,profile)
        out=st.output()
        init+=tick()-t
        assert array("I",out)==ref[0],(name,m,"init")
        for i,e in enumerate(es):
            t=tick()
            out=st.edit(e)
            edits+=tick()-t
            assert array("I",out)==ref[i+1],(name,m,i)
        agg.update(st.stats)
        if profile: agg.update(meter.counts)
    return init,edits,dict(agg)

def ownership(enc):
    n=0
    for seed,s in enumerate(("","a","abc7\n"*400," "*4096,"中文编辑 ไทย🙂 "*200)):
        old,es=v5.synthetic(s,190231+seed,30)
        for m in ("P","B","C","D"):
            st=build(enc,old,m)
            cur=old
            previous=st.output()
            for e in es:
                saved=previous.copy()
                cur=v5.replace(cur,e)
                got=st.edit(e)
                assert previous==saved and got==enc.encode_ordinary(cur)
                got.append(-1)
                previous=st.output()
                assert previous==enc.encode_ordinary(cur)
                n+=1
    return n

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    groups=v6.workload()
    out={"protocol":"v6-attribution-diagnostic","independent_confirmation":False,
         "replica":os.getenv("PYTHONHASHSEED"),"modes":MODES,"vocabs":{}}
    def save():args.output.write_text(json.dumps(out,indent=2)+"\n")
    save()
    for name in v6.VOCABS:
        enc=tiktoken.get_encoding(name)
        assert v5.sha(enc._pat_str)==v5.PAT_HASH[name]
        voc={"ownership_checks":ownership(enc),"groups":{}}
        out["vocabs"][name]=voc
        save()
        for group,sessions in groups.items():
            prepared=[(p,t,e,v5.oracle(enc,t,e)) for p,t,e in sessions]
            trials=defaultdict(list)
            rng=random.Random(11703)
            for r in range(5):
                order=list(MODES);rng.shuffle(order)
                for m in order:
                    gc.collect()
                    i,e,_=one(enc,prepared,m)
                    trials[m].append([i,e])
            med={m:statistics.median(i+e for i,e in ts)/1e6 for m,ts in trials.items()}
            profiles={}
            for m in MODES:
                i,e,c=one(enc,prepared,m,True)
                total=i+e
                native=c.get("ordinary_ns",0)+c.get("piece_ns",0)
                profiles[m]={"total_ns":total,"counters":c,
                             "native_api_fraction":native/total,
                             "optimistic_native_api_zero_bound":total/max(1,total-native)}
            row={"median_total_ms":med,"trials_ns":trials,"profiles":profiles}
            voc["groups"][group]=row
            save()
            print("ATTRIBUTION",json.dumps({"vocab":name,"group":group,"med_ms":med,
                  "profiles":{m:{k:v for k,v in a.items() if k!="counters"} for m,a in profiles.items()},
                  "counts":{m:{k:v for k,v in a["counters"].items() if not k.endswith("_ns")} for m,a in profiles.items()}}),flush=True)
if __name__=="__main__":main()
