"""Prior-knowledge diagnostics. Never compare an oracle as a deployable encoder."""
from array import array
from collections import defaultdict
from pathlib import Path
import json, random, statistics, time
import tiktoken
from cursor_replay import Replay, windows

clock=time.perf_counter_ns
modes=('scan1','split64','scan64','B','C')

def plan(enc, doc, event, new_ids):
    p,q,x=event
    i,j,a,b,t,u=doc.index.span(p,q)
    L,R=doc.text[a:p],doc.text[q:b]
    outer=L+x+R
    # Whole-window IDs must splice into the reference even in multi-byte scripts.
    end=len(new_ids)-(len(doc.ids)-u)
    gold=new_ids[t:end]
    old=doc.ids[t:u]
    assert enc.encode_ordinary(outer)==gold
    data=outer.encode()
    l=0; lb=0; r=0; rb=0
    def size(v): return len(enc.decode_single_token_bytes(v))
    def aligned(k): return k==len(data) or data[k]&192!=128
    for k,(v,w) in enumerate(zip(old,gold)):
        if v!=w: break
        lb+=size(v)
        if lb>len(L.encode()): break
        if aligned(lb): l=k+1
    for k,(v,w) in enumerate(zip(reversed(old),reversed(gold))):
        if v!=w or k+l>=min(len(old),len(gold)): break
        rb+=size(v)
        if rb>len(R.encode()): break
        if aligned(len(data)-rb): r=k+1
    beg=sum(map(size,gold[:l])); stop=len(data)-sum(map(size,gold[len(gold)-r:]))
    mid=data[beg:stop].decode()
    ids=gold[l:len(gold)-r]
    fallback=enc.encode_ordinary(mid)!=ids
    if fallback: l=r=0; mid=outer; ids=gold; beg=0; stop=len(data)
    profile=doc.index.profile_window(doc.kernel,outer)
    return (l,r,len(data[:beg].decode()),len(data[:stop].decode()),ids), (*profile,len(data),len(mid.encode()),fallback)

def execute(doc,event,hint,mode):
    if mode not in ('B','C'): return doc.edit(event)
    p,q,x=event
    i,j,a,b,t,u=doc.index.span(p,q)
    outer=doc.text[a:p]+x+doc.text[q:b]
    l,r,lo,hi,answer=hint
    mid=doc.index.full_ids(doc.kernel,outer[lo:hi]) if mode=='B' else answer
    window=doc.ids[t:t+l]+mid+doc.ids[u-r:u]
    doc.index.reindex_oracle(doc.kernel,i,j,outer,window)
    doc.ids[t:u]=window
    doc.text=doc.text[:p]+x+doc.text[q:]
    return doc.output()

def panel(enc,name):
    sessions=[]; diag=[]
    for initial,events in windows(Path('editing-traces/sequential_traces')/(name+'.json.gz')):
        doc=Replay(enc,initial,'scan64'); ds={m:Replay(enc,initial,'scan64' if m in ('B','C') else m) for m in modes}
        entries=[]
        for e in events:
            p,q,x=e
            gold=enc.encode_ordinary(doc.text[:p]+x+doc.text[q:])
            hint,row=plan(enc,doc,e,gold)
            assert doc.edit(e)==gold
            for m,d in ds.items():
                assert execute(d,e,hint,m)==gold
                if m in ('B','C'): assert d.index.checkpoints()==doc.index.checkpoints()
            entries.append((e,hint)); diag.append(row)
        sessions.append((initial,entries,doc.ids))
    def run(m,sample):
        out=[]; total=0
        for initial,entries,final in sessions:
            start=clock()
            d=Replay(enc,initial,'scan64' if m in ('B','C') else m)
            ids=d.output()
            for e,h in entries:
                if sample: tick=clock()
                ids=execute(d,e,h,m)
                if sample: out.append(clock()-tick)
            total+=clock()-start
            assert ids==final
        return out if sample else total
    rng=random.Random(764); times=defaultdict(list)
    order=list(modes)
    for _ in range(5):
        rng.shuffle(order)
        for m in order: times[m].append(run(m,False))
    ms={m:statistics.median(v)/1e6 for m,v in times.items()}
    details={m:run(m,True) for m in modes}
    print('ABC_RESULT',name,enc.name,json.dumps(ms),flush=True)
    return dict(trace=name,vocab=enc.name,ms=ms,round_ns=times,edits_profile=diag,edit_ns=details)

if __name__=='__main__':
    rows=[]
    for n in ('rustcode','sveltecomponent','seph-blog1'):
        for v in ('cl100k_base','o200k_base'):
            rows.append(panel(tiktoken.get_encoding(v),n))
            Path('bpe-output/results.json').write_text(json.dumps(rows))
