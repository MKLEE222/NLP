"""Factor the exact raw-BPE endpoint relation without enumerating local paths."""
import argparse, functools, itertools, json, sys
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'structural_probes'))
from seam_language import graph, canonical_from_graph, sample

def bits(mask):
    while mask:
        low=mask & -mask
        yield low.bit_length()-1
        mask^=low

def endpoint_masks(nodes,edges,lo,hi,L):
    # Relative starts from lo-L+1; relative ends from hi. At most L bits.
    origin=lo-L+1
    f=[0]*len(nodes);b=[0]*len(nodes)
    for i,(a,z,t) in enumerate(nodes):
        if a>=hi:break
        if z<=lo:continue
        if a<=lo:f[i]|=1<<(a-origin)
        if z<hi:
            for j in edges[i]:f[j]|=f[i]
    for i in reversed(range(len(nodes))):
        a,z,t=nodes[i]
        if a>=hi or z<=lo:continue
        if z>=hi:b[i]=1<<(z-hi)
        else:
            for j in edges[i]:b[i]|=b[j]
    return f,b

def independent_paths(nodes,edges,lo,hi,c):
    # Independent DFS, only on a bounded audit subset. Store one spanning
    # vertex per complete endpoint pair as an exact check of the rectangles.
    witness={}
    for i,(a,z,t) in enumerate(nodes):
        if a>lo:break
        if z<=lo:continue
        stack=[(i,None)]
        while stack:
            j,cover=stack.pop()
            b,y,_=nodes[j]
            if b<=c<y:cover=j
            if y>=hi:
                assert cover is not None and (a,y) not in witness
                witness[a,y]=cover
            else:stack.extend((k,cover) for k in edges[j])
    return witness

def field_rank(row_masks,p=65521):
    # Over a finite prime field rank <= real rank of the integer 0/1 matrix.
    # A disjoint rectangle partition writes the matrix as a sum of rank-one
    # outer products, so this is a certified lower bound on # rectangles.
    cols=list(bits(functools.reduce(int.__or__,row_masks,0)))
    if len(set(row_masks))==1:return int(bool(cols))
    mat=[[int(bool(r&(1<<j))) for j in cols] for r in row_masks]
    k=0
    for j in range(len(cols)):
        q=next((i for i in range(k,len(mat)) if mat[i][j]),None)
        if q is None:continue
        mat[k],mat[q]=mat[q],mat[k]
        inv=pow(mat[k][j],-1,p)
        for i in range(k+1,len(mat)):
            z=mat[i][j]*inv%p
            if z:
                for col in range(j,len(cols)):mat[i][col]=(mat[i][col]-z*mat[k][col])%p
        k+=1
        if k==len(mat):break
    return k

def analyze(nodes,edges,lo,hi,L,audit):
    f,b=endpoint_masks(nodes,edges,lo,hi,L)
    c=(lo+hi)//2
    starts=[0]*(hi-lo+1);mass=[0]*(hi-lo+1);rows=defaultdict(int);seen={}
    # Count nonempty rectangles and their total sizes for every seam byte
    # in one difference-array pass; expand only the central incidence rows.
    for i,(a,z,_) in enumerate(nodes):
        u,v=f[i],b[i]
        if not u or not v:continue
        l,r=max(a,lo)-lo,min(z,hi)-lo;assert l<r
        starts[l]+=1;starts[r]-=1
        size=u.bit_count()*v.bit_count()
        mass[l]+=size;mass[r]-=size
        if a<=c<z:
            for s in bits(u):
                assert rows[s]&v==0,('overlapping rectangles',lo,hi,c,i)
                rows[s]|=v
                if audit:
                    for t in bits(v):seen[(s+lo-L+1,t+hi)]=i
    assert rows
    card=sum(v.bit_count() for v in rows.values())
    assert all(v==card for v in list(itertools.accumulate(mass))[:-1])
    if audit:assert seen==independent_paths(nodes,edges,lo,hi,c)
    cut_count=list(itertools.accumulate(starts))[:-1]
    minimum=min(cut_count); middle=cut_count[c-lo];rank=field_rank(list(rows.values()))
    all_cols=functools.reduce(int.__or__,rows.values(),0)
    cols=all_cols.bit_count()
    col_set={sum(1<<i for i,r in enumerate(rows.values()) if r&(1<<j)) for j in bits(all_cols)}
    quotient=min(len(set(rows.values())),len(col_set))
    assert rank<=quotient
    assert 1<=rank<=minimum<=middle<=card<=len(rows)*cols<=L*L
    product=card==len(rows)*cols
    return dict(windows=1,paths=card,product=int(product),universal_token=int(minimum==1),
                product_without_universal_token=int(product and minimum>1),
                minimum_rectangles=minimum,middle_rectangles=middle,
                rank_lower_bound=rank,lower_bound_attained=int(rank==minimum),
                quotient_rectangles=quotient,quotient_beats_every_byte=int(quotient<minimum),
                improved_by_choosing_byte=int(minimum<middle),audited=int(audit))

def probe(vocab,groups):
    import tiktoken
    enc=tiktoken.get_encoding(vocab);ranks=enc._mergeable_ranks
    raw=enc._core_bpe.encode_single_piece
    L=max(map(len,ranks))
    @functools.lru_cache(maxsize=200000)
    def ok(a,b):return raw(a+b)==[ranks[a],ranks[b]]
    out={}; cases={}
    for g,xs in groups.items():
        rs={str(rad):Counter() for rad in (4,32,64)}
        for i,x in enumerate(xs):
            nodes,starts,edges=graph(x,ranks,L,ok)
            assert [ranks[t] for t in canonical_from_graph(x,nodes,starts,edges)]==raw(x)
            for c in range(64,len(x)-63,32):
                for rad in (4,32,64):
                    s=analyze(nodes,edges,c-rad,c+rad,L,(i<3 and c==128) or (g=='periodic' and i==4 and c==160))
                    key=g+'-'+str(rad)
                    previous=cases.get(key)
                    if previous is None or (s['paths'],s['minimum_rectangles'])>(previous['paths'],previous['minimum_rectangles']):
                        cases[key]=dict(sample_index=i,center_byte=c,**s)
                    a=rs[str(rad)];a.update(s)
                    for k in ('paths','minimum_rectangles','middle_rectangles','rank_lower_bound'):
                        a['max_'+k]=max(a['max_'+k],s[k])
        out[g]=rs
    return {'groups':out,'max_path_cases':cases}

def toy():
    # Only ab -> AB (represented by its byte expansion). At the shared
    # cut 2 independently choose either ab or b on the left, a or ab on right.
    x=b'abab'; nodes,_,edges=graph(x,{b'a':0,b'b':1,b'ab':2},2,
                                  lambda u,v:u+v!=b'ab')
    got=analyze(nodes,edges,1,3,2,True)
    assert got['paths']==4 and got['product_without_universal_token']==1
    assert got['minimum_rectangles']==2 and got['rank_lower_bound']==got['quotient_rectangles']==1
    return got

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    groups,hashes=sample()
    groups={k:v[:32] for k,v in groups.items()}
    d={'toy_abab':toy(),'stdlib_sha256':hashes,'vocabs':{v:probe(v,groups) for v in ('cl100k_base','o200k_base')}}
    a.out.write_text(json.dumps(d,indent=2)+'\n')
if __name__=='__main__':main()
