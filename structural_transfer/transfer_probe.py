"""Fixed-text residual transfers. An ID is emitted on the byte that starts a token."""
import argparse,ast,functools,hashlib,json,random,sys,sysconfig
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'structural_probes'))
from seam_language import graph

KEYS=('code','prose','periodic')

def sample():
    root=Path(sysconfig.get_path('stdlib'));rng=random.Random(325482)
    paths=('json/decoder.py','email/message.py','xml/etree/ElementTree.py')
    texts=[(root/p).read_bytes() for p in paths]
    def chunks(xs):
        out=[]
        for _ in range(4):
            x=rng.choice(xs);i=rng.randrange(len(x)-127);out.append(x[i:i+128])
        return out
    docs=[s.encode() for x in texts for z in ast.walk(ast.parse(x))
          if isinstance(z,(ast.Module,ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))
          and (s:=ast.get_docstring(z)) and len(s.encode())>=128]
    periodic=[(p*128)[:128] for p in (b'a',b'ab',b'aaaab',b'123',b' ',b'ababa','日本語'.encode(),b'\n ')]
    hashes={p:hashlib.sha256(x).hexdigest() for p,x in zip(paths,texts)}
    return {'code':chunks(texts),'prose':chunks(docs),'periodic':periodic},hashes

def make_leaves(x,ranks,L,ok):
    nodes,starts,succ=graph(x,ranks,L,ok)
    # A placed occurrence i is live at cut j if a_i<j<=b_i. At j=b_i
    # it is the finished previous token. End position suffices for the
    # remaining bytes only because x is fixed and prefiltered.
    live=[[] for _ in range(len(x)+1)]
    for i,(a,b,t) in enumerate(nodes):
        for j in range(a+1,b+1):live[j].append(i)
    key=[(b,tuple(succ[i])) for i,(a,b,t) in enumerate(nodes)]
    ids={k:n for n,k in enumerate(dict.fromkeys(key))}
    q=[ids[k] for k in key]
    BOS=-1
    def step(j,i):
        if i>=0 and j<nodes[i][1]:return {q[i]:()}
        follow=starts[0] if i==BOS else succ[i]
        out={q[k]:(ranks[nodes[k][2]],) for k in follow}
        assert len(out)==len(follow)
        return out
    leaves=[]
    for j in range(len(x)):
        tab={}
        for i in (live[j] if j else [BOS]):
            label=q[i] if j else BOS
            new=step(j,i)
            if label in tab:assert new==tab[label],(j,label)
            else:tab[label]=new
        leaves.append(tab)
    # Stronger quotient for a *different* question: accept specifically
    # at EOF. Derive canonical suffixes from right to left, independently
    # of transfer-product output witnesses.
    suffix=[() for _ in range(len(x)+1)];first=[None]*(len(x)+1)
    for j in reversed(range(len(x))):
        choices=[i for i in starts[j] if nodes[i][1]==len(x) or first[nodes[i][1]] in succ[i]]
        assert len(choices)==1,(j,choices)
        i=choices[0]; _,b,t=nodes[i];first[j]=i
        suffix[j]=(ranks[t],)+suffix[b]
    accepted={q[i]:() for i in live[-1]}
    final_classes=[0]*(len(x)+1)
    for j in reversed(range(1,len(x))):
        prev={}
        for a,row in leaves[j].items():
            w=[e+accepted[b] for b,e in row.items() if b in accepted]
            assert len(w)<=1
            if w:prev[a]=w[0]
        for i in live[j]:
            b=nodes[i][1]
            feasible=b==len(x) or first[b] in succ[i]
            assert (q[i] in prev)==feasible
            if feasible:assert prev[q[i]]==suffix[b]
        final_classes[j]=len({nodes[i][1] for i in live[j] if q[i] in prev})
        accepted=prev
    final_classes[-1]=1
    counts=[]
    for j in range(1,len(x)+1):
        concrete=len(live[j]); quotient=len({q[i] for i in live[j]})
        tails=len({nodes[i][1] for i in live[j]})
        counts.append((concrete,quotient,tails,final_classes[j]))
    return leaves,counts

def compose(u,v):
    out={}; triples=0
    for a,row in u.items():
        r={}
        for b,w in row.items():
            for c,z in v.get(b,{}).items():
                # Even after quotienting, a fixed starting state and a
                # fixed ending state cannot admit multiple histories.
                assert c not in r,(a,b,c,r.get(c),w+z)
                r[c]=w+z;triples+=1
        out[a]=r
    return out,triples

def solved(leaves,lo,hi,st):
    if hi-lo==1:return leaves[lo]
    m=(lo+hi)//2
    a=solved(leaves,lo,m,st);b=solved(leaves,m,hi,st)
    c,k=compose(a,b)
    st['products']+=1;st['path_products']+=k
    st['max_entries']=max(st['max_entries'],k)
    return c

def direct(leaves,lo,hi):
    # Separate sequential application: no relation products shared between inputs.
    out={}
    for a in leaves[lo]:
        live={a:()}
        for leaf in leaves[lo:hi]:
            nxt={}
            for m,v in live.items():
                for b,z in leaf.get(m,{}).items():
                    assert b not in nxt
                    nxt[b]=v+z
            live=nxt
        out[a]=live
    return out

def toy():
    # Previous b and previous ab have empty remainder at cut 2, but
    # b|a is not canonical while ab|a is under ab before ba.
    r={b'a':0,b'b':1,b'ab':2,b'ba':3}
    def ok(a,b):
        x=a+b; s=[bytes([c]) for c in x]
        while len(s)>1:
            m,i=min((r.get(s[j]+s[j+1],999),j) for j in range(len(s)-1))
            if m==999:break
            s[i:i+2]=[s[i]+s[i+1]]
        return s==[a,b]
    leaves,counts=make_leaves(b'aba',r,2,ok)
    assert counts[1]==(3,3,2,2) and sorted(tuple(d.values()) for d in leaves[2].values())==[(),((),),((0,),)]
    assert list(direct(leaves,0,3)[-1].values())==[(2,0)]
    return {'rules':['ab','ba'],'text':'aba','cut':2,'same_tail_states':2,'follower_options':[0,1]}

def probe(name,groups):
    import tiktoken
    enc=tiktoken.get_encoding(name);r=enc._mergeable_ranks;L=max(map(len,r));raw=enc._core_bpe.encode_single_piece
    @functools.lru_cache(maxsize=200000)
    def ok(a,b):return raw(a+b)==[r[a],r[b]]
    result={}
    for g,examples in groups.items():
        st=Counter(); extrema={}
        for i,x in enumerate(examples):
            leaves,counts=make_leaves(x,r,L,ok)
            whole=solved(leaves,0,len(x),st)
            assert list(whole[-1].values())==[tuple(raw(x))]
            for lo,hi in ((1,9),(len(x)//4,3*len(x)//4),(len(x)//2-3,len(x)//2+5)):
                a=solved(leaves,lo,hi,st);b=direct(leaves,lo,hi)
                assert a==b
                st['transfer_checks']+=1;st['interface_pairs_checked']+=sum(map(len,b.values()))
            for j,(orig,small,tail,final) in enumerate(counts,1):
                st.update(cuts=1,placed_states=orig,quotient_states=small,distinct_remainders=tail,
                          coarse_tails_lose_info=int(small>tail),eof_live_remainder_classes=final)
                if not extrema or orig>extrema['placed_states']:
                    extrema=dict(sample_index=i,cut=j,placed_states=orig,quotient_states=small,distinct_remainders=tail,eof_live_remainder_classes=final)
            st['full_output_checks']+=1
        result[g]={'totals':st,'largest_placed_interface':extrema}
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',required=True,type=Path);a=p.parse_args()
    groups,hashes=sample()
    a.out.write_text(json.dumps({'toy':toy(),'stdlib_sha256':hashes,'vocabularies':{n:probe(n,groups) for n in ('cl100k_base','o200k_base')}},indent=2)+'\n')
if __name__=='__main__':main()
