"""Oracle contraction diagnostic, raw bytes and previous constructed edit panel.
New exact history identifies seeds: not a deployable algorithm or time bound.
"""
import base64, collections, functools, hashlib, json, pathlib, sys, time, heapq
from priority_repair_probe import make_cases

def audit(path, cases):
    raw=path.read_bytes()
    ranks={base64.b64decode(b):int(i) for b,i in map(bytes.split,raw.splitlines())}
    words={i:b for b,i in ranks.items()}; inf=max(words)+1
    def merge(seq, guarded=False, explicit=False):
        seq=list(seq); hist=[]
        while len(seq)>1:
            best=(inf,0)
            for i,(a,b) in enumerate(zip(seq,seq[1:])):
                r=ranks.get(words[a[2]]+words[b[2]],inf)
                if r>=best[0]:continue
                if guarded and r<=max(a[2],b[2]):continue
                if explicit and canonical(r)!=(a[2],b[2]):continue
                best=(r,i)
            r,i=best
            if r==inf:break
            a,b=seq[i:i+2]; z=(a[0],b[1],r);hist.append((z,a,b));seq[i:i+2]=[z]
        return tuple(seq),tuple(hist)
    def leaves(b):return tuple((i,i+1,ranks[bytes([c])]) for i,c in enumerate(b))
    @functools.lru_cache(maxsize=40000)
    def canonical(t):
        s=list(leaves(words[t]))
        while len(s)>2:
            r,i=min((ranks.get(words[a[2]]+words[z[2]],inf),i) for i,(a,z) in enumerate(zip(s,s[1:])))
            assert r<t,(t,r)
            a,z=s[i:i+2];s[i:i+2]=[(a[0],z[1],r)]
        assert len(s)==2 and ranks[words[s[0][2]]+words[s[1][2]]]==t
        return s[0][2],s[1][2]
    @functools.lru_cache(maxsize=12000)
    def enc(b):
        ls=leaves(b); roots,hist=merge(ls)
        assert all(x[0][2]<=y[0][2] for x,y in zip(hist,hist[1:]))
        return ls,roots,hist
    # First-crossing witness using the two canonical edge paths. No new full
    # encoding is consulted by the following frontier algorithm.
    @functools.lru_cache(maxsize=50000)
    def fringe(t,side):
        out=[t]
        while len(words[t])>1:
            t=canonical(t)[side];out.append(t)
        return tuple(reversed(out))
    @functools.lru_cache(maxsize=50000)
    def witness(u,v):
        a,b=fringe(u,1),fringe(v,0);i=j=0;probes=0;result=None
        while True:
            ld=a[i+1] if i+1<len(a) else inf
            rd=b[j+1] if j+1<len(b) else inf
            r=ranks.get(words[a[i]]+words[b[j]],inf);probes+=1
            if max(a[i],b[j])<r<ld and r<=rd and r<inf and canonical(r)==(a[i],b[j]):
                assert result is None
                result=(r,a[i],b[j])
            if ld==rd==inf:break
            if ld<=rd:i+=1
            if rd<=ld:j+=1
        return result,probes
    def children_of(z):
        a,b=canonical(z[2]);mid=z[0]+len(words[a]);return (z[0],mid,a),(mid,z[1],b)
    def fracture(z,target,side):
        rest=[];removed=[]
        while z[2]!=target:
            removed.append(z);a,b=children_of(z)
            if side==1:rest.append(a);z=b
            else:rest.append(b);z=a
        return (rest if side==1 else list(reversed(rest))),z,removed
    def frontier_repair(old_roots,p,q,ins):
        delta=len(ins)-(q-p);left=[];right=[]
        def retain(z):
            a,b,t=z
            if b<=p:left.append(z)
            elif a>=q:right.append((a+delta,b+delta,t))
            elif a>=p and b<=q:return
            elif b-a>1:
                for ch in children_of(z):retain(ch)
            else:raise AssertionError((z,p,q))
        for z in old_roots:retain(z)
        seq=left+[(p+i,p+i+1,ranks[bytes([c])]) for i,c in enumerate(ins)]+right
        # No witness query for consecutive intact old roots on the same flank.
        old_index={z:i for i,z in enumerate(old_roots)}
        original={z:old_index[z] for z in left if z in old_index}
        original.update({z:old_index[(z[0]-delta,z[1]-delta,z[2])] for z in right if (z[0]-delta,z[1]-delta,z[2]) in old_index})
        class Cell:
            def __init__(self,z):self.z=z;self.prev=None;self.next=None;self.alive=True
        cells=[Cell(z) for z in seq];head=cells[0] if cells else None
        for u,v in zip(cells,cells[1:]):u.next=v;v.prev=u
        heap=[];serial=0;calls=probes=skipped=pops=stale=0;events=[];removed=[]
        def offer(u,v):
            nonlocal serial,calls,probes
            if u is None or v is None:return
            hit,n=witness(u.z[2],v.z[2]);calls+=1;probes+=n
            if hit:
                r,a,b=hit;serial+=1
                heapq.heappush(heap,(r,u.z[1],serial,u,v,a,b))
        for u,v in zip(cells,cells[1:]):
            if u.z in original and v.z in original and original[u.z]+1==original[v.z] and (u.z[1]<=p and v.z[1]<=p or u.z[0]>=p+len(ins) and v.z[0]>=p+len(ins)):
                skipped+=1
            else:offer(u,v)
        initial_calls=calls
        while heap:
            r,cut,_,u,v,a,b=heapq.heappop(heap);pops+=1
            if not u.alive or not v.alive or u.next is not v:stale+=1;continue
            l,x,dl=fracture(u.z,a,1);rr,y,dr=fracture(v.z,b,0)
            assert x[1]==y[0]==cut
            z=(x[0],y[1],r);events.append(z);removed.extend(dl+dr)
            pre,post=u.prev,v.next
            newcells=[Cell(w) for w in l+[z]+rr]
            chain=[pre]+newcells+[post]
            for c,d in zip(chain,chain[1:]):
                if c is not None:c.next=d
                if d is not None:d.prev=c
                offer(c,d)
            if pre is None:head=newcells[0]
            u.alive=v.alive=False
        result=[];cur=head
        while cur is not None:result.append(cur.z);cur=cur.next
        assert calls<=initial_calls+2*len(events)+len(removed)
        return tuple(result),tuple(events),removed,len(seq),calls,probes,initial_calls,skipped,pops,stale
    stats=collections.defaultdict(collections.Counter);examples={}
    for group,old,p,q,ins in cases:
        new=old[:p]+ins+old[q:];d=len(ins)-(q-p)
        ol,orr,oh=enc(old);nl,nrr,nh=enc(new)
        old_nodes=set(ol)|{z for z,a,b in oh};new_nodes=set(nl)|{z for z,a,b in nh}
        aligned={(a,b,t) for a,b,t in old_nodes if b<=p}|{(a+d,b+d,t) for a,b,t in old_nodes if a>=q}
        shared=aligned&new_nodes
        old_roots_aligned={(a,b,t) for a,b,t in orr if b<=p}|{(a+d,b+d,t) for a,b,t in orr if a>=q}
        exterior=old_roots_aligned&set(nrr)
        children={z:(a,b) for z,a,b in nh}
        def frontier(z):
            if z in shared or z not in children:return [z]
            a,b=children[z];return frontier(a)+frontier(b)
        seeds=tuple(z for root in nrr for z in frontier(root))
        assert b''.join(words[z[2]] for z in seeds)==new
        skip=sum(b-a-1 for a,b,t in seeds)
        assert skip==sum(b-a>1 for a,b,t in shared)
        root_skip=sum(b-a-1 for a,b,t in exterior);assert skip>=root_skip
        res=collections.Counter(cases=1,new_bytes=len(new),new_merges=len(nh),old_merges=len(oh),aligned_old_merges=sum(b-a>1 for a,b,t in aligned),shared_merges=skip,old_final_root_skipped_merges=root_skip,extra_internal_skipped_merges=skip-root_skip,residual_merges=len(nh)-skip,seed_count=len(seeds),final_tokens=len(nrr),changed_case=bool(old!=new),cases_extra_internal=skip>root_skip,cases_any_residual=len(nh)>skip)
        for mode,kwargs in [('naive',{}),('rank_guard',{'guarded':True}),('canonical',{'explicit':True})]:
            got,gh=merge(seeds,**kwargs)
            remaining=tuple(z for z,a,b in nh if z not in shared)
            valid=got==nrr; same_history=tuple(z for z,a,b in gh)==remaining
            res[mode+'_output_errors']+=not valid;res[mode+'_history_errors']+=not same_history;res[mode+'_performed_merges']+=len(gh)
            if not valid or not same_history:examples.setdefault(mode,{'old_hex':old.hex(),'p':p,'q':q,'insert_hex':ins.hex(),'seeds':seeds,'got':got,'expected':nrr,'remaining':remaining,'actual_events':tuple(z for z,a,b in gh)})
        # Independently test the two-boundary node-survival criterion.
        deaths={a[1]:z[2] for z,a,b in nh}
        for a,b,t in aligned:
            if b-a==1:continue
            pred=t<min(deaths.get(a,inf),deaths.get(b,inf))
            res['survival_checks']+=1
            res['survival_errors']+=pred!=((a,b,t) in shared)
        before=witness.cache_info()
        got,actual,removed,initial,calls,probes,initial_calls,skipped,pops,stale=frontier_repair(orr,p,q,ins)
        after=witness.cache_info()
        remaining=tuple(z for z,a,b in nh if z not in shared)
        res.update(frontier_output_errors=got!=nrr,frontier_history_errors=actual!=remaining,
                   frontier_removed_valid_nodes=sum(z in new_nodes for z in removed),
                   frontier_selected_merges=len(actual),frontier_fractures=len(removed),
                   frontier_initial_blocks=initial,frontier_witness_calls=calls,
                   frontier_nominal_probes=probes,frontier_cache_misses=after.misses-before.misses, initial_witness_calls=initial_calls, untouched_seams_skipped=skipped, heap_pops=pops, stale_pops=stale, query_bound=initial_calls+2*len(actual)+len(removed))
        if got!=nrr or actual!=remaining or any(z in new_nodes for z in removed):
            examples.setdefault('frontier',dict(old_hex=old.hex(),p=p,q=q,insert_hex=ins.hex(),got=got,expected=nrr,actual=actual,remaining=remaining,removed=removed))
            raise AssertionError(examples['frontier'])
        stats[group].update(res)
    return {'sha256':hashlib.sha256(raw).hexdigest(),'groups':{g:dict(c) for g,c in stats.items()},'examples':examples}

if __name__=='__main__':
    cases=make_cases();results={}
    for p in sys.argv[1:]:
        start=time.monotonic();path=pathlib.Path(p);r=audit(path,cases);r['elapsed_s']=time.monotonic()-start;results[path.stem]=r
        print(path.stem,json.dumps(r),flush=True)
        pathlib.Path(__file__).with_name('sparse_frontier_probe.json').write_text(json.dumps(results,indent=2))
