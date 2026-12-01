"""Exact whole-document repair, with explicit regex reset boundaries and caller-owned IDs."""
from bisect import bisect_left, bisect_right
from collections import Counter, OrderedDict
from functools import lru_cache
import regex
import experiment as v5


class Kernel:
    def __init__(self, enc):
        self.words = enc.decode_single_token_bytes
        self.rank = enc._mergeable_ranks
        self.encode = enc._encode_single_piece
        self.n = len(self.rank)
        self.cached_children = lru_cache(4096)(self.children)
        self.ends = lru_cache(4096)(self.path)
        self.can_join = lru_cache(4096)(self.compatible)

    def children(self, token):
        nodes = [bytes((b,)) for b in self.words(token)]
        while len(nodes) > 2:
            candidates = [(self.rank.get(a+b,self.n),i)
                          for i,(a,b) in enumerate(zip(nodes,nodes[1:]))]
            rank,i = min(candidates)
            assert rank < token
            nodes[i:i+2] = [nodes[i]+nodes[i+1]]
        return tuple(self.rank[s] for s in nodes)

    def path(self,t,side):
        if len(self.words(t)) == 1:
            return (t,)
        return self.ends(self.cached_children(t)[side],side)+(t,)

    def compatible(self,u,v):
        a,b = self.ends(u,1),self.ends(v,0)
        i=j=0
        while True:
            ln = a[i+1] if i+1<len(a) else self.n
            rn = b[j+1] if j+1<len(b) else self.n
            cross = self.rank.get(self.words(a[i])+self.words(b[j]),self.n)
            if cross < ln and cross <= rn and self.cached_children(cross)==(a[i],b[j]):
                return False
            if ln==rn==self.n:
                return True
            if ln<=rn: i+=1
            else: j+=1


def splice(left,right,k):
    """Berglund & van der Merwe, Algorithm 1, using the native byte kernel."""
    if not left or not right:
        return left+right
    i,j = len(left)-1,1
    while True:
        mid = k.encode(b''.join(k.words(t) for t in left[i:]+right[:j]))
        a,b = i>0 and mid[0]!=left[i], j<len(right) and mid[-1]!=right[j-1]
        if not (a or b):
            return left[:i]+mid+right[j:]
        i-=a
        j+=b


def repair(old,ids,new,k,mode,stats):
    prefix=0
    limit=min(len(old),len(new))
    while prefix<limit and old[prefix]==new[prefix]:
        prefix+=1
    suffix=0
    while suffix<limit-prefix and old[-suffix-1]==new[-suffix-1]:
        suffix+=1
    if not (prefix or suffix):
        stats['native_fallbacks']+=1
        return k.encode(new)
    stats['piece_repairs']+=1
    offsets=[0]
    for t in ids:
        offsets.append(offsets[-1]+len(k.words(t)))
    lo=bisect_right(offsets,prefix)-1
    hi=bisect_left(offsets,len(old)-suffix)
    core=new[offsets[lo]:len(new)-(len(old)-offsets[hi])]
    mid=k.encode(core) if core else []
    if mode=='paper':
        return splice(splice(ids[:lo],mid,k),ids[hi:],k)
    while True:
        if mid:
            a = lo>0 and not k.can_join(ids[lo-1],mid[0])
            b = hi<len(ids) and not k.can_join(mid[-1],ids[hi])
        else:
            a=b=lo>0 and hi<len(ids) and not k.can_join(ids[lo-1],ids[hi])
        if not (a or b):
            return ids[:lo]+mid+ids[hi:]
        if a:
            lo-=1
            core=k.words(ids[lo])+core
        if b:
            core+=k.words(ids[hi])
            hi+=1
        # Bound repeated widening on long homogeneous inputs. All arms use a native exact fallback.
        if len(core)>512:
            stats['widening_fallbacks']+=1
            return k.encode(new)
        mid=k.encode(core)


class Document:
    """Sparse certified blocks. Only lex windows with new block text; reuse stable regex pieces."""
    def __init__(self,enc,s,mode):
        self.s=s
        self.kernel=Kernel(enc)
        self.mode=mode
        self.stats=Counter()
        self.pat=regex.compile(enc._pat_str)
        self.c=v5.general_cuts(s)
        self.cache=OrderedDict()
        self.block_native=lru_cache(4096)(enc.encode_ordinary)
        self.blocks=[self.block_native(s[a:b]) for a,b in zip(self.c,self.c[1:])]
        self.pieces_native=lru_cache(4096)(self.kernel.encode)

    def output(self):
        return v5.flatten(self.blocks)

    def edit(self,edit):
        p,q,x=edit
        li=max(0,bisect_left(self.c,p)-1)
        ri=min(len(self.c)-1,bisect_right(self.c,q))
        a,b=self.c[li],self.c[ri]
        old=self.s[a:b]
        updated=v5.replace(self.s,edit)
        shift=len(x)-(q-p)
        window=updated[a:b+shift]
        cuts=v5.general_cuts(window)
        # Map unchanged old blocks by their text before decoding their contents.
        known={self.s[s:e]:row for s,e,row in zip(self.c[li:ri],self.c[li+1:ri+1],self.blocks[li:ri])}
        fresh=[]
        before=None
        # Match the two edge pieces of the actual edit, not arbitrary pieces from the document.
        for l,r in zip(cuts,cuts[1:]):
            text=window[l:r]
            ids=known.get(text)
            if ids is None: ids=self.cache.get(text)
            if ids is not None:
                self.stats['reused_blocks']+=1
                if text in self.cache:self.cache.move_to_end(text)
            elif self.mode=='matched_native':
                ids=self.block_native(text)
            else:
                if before is None:
                    before=[(m.start(),m.end(),m.group()) for m in self.pat.finditer(old)]
                    old_left=next((s for start,end,s in before if start<=p-a<end),None)
                    old_right=next((s for start,end,s in reversed(before) if start<q-a<=end),None)
                ids=[]
                for m in self.pat.finditer(text):
                    s,e=l+m.start(),l+m.end()
                    part=m.group().encode()
                    original=None
                    if s<=p-a<e: original=old_left
                    if original is None and s<p-a+len(x)<=e: original=old_right
                    if original is None or original.encode()==part or self.mode=='piece_native':
                        piece=self.pieces_native(part)
                    else:
                        raw=original.encode()
                        piece=repair(raw,self.pieces_native(raw),part,self.kernel,self.mode,self.stats)
                    ids.extend(piece)
            self.cache[text]=ids
            self.cache.move_to_end(text)
            if len(self.cache)>4096:self.cache.popitem(last=False)
            fresh.append(ids)
        self.s=updated
        self.blocks[li:ri]=fresh
        self.c=self.c[:li]+[a+i for i in cuts]+[i+shift for i in self.c[ri+1:]]
        return self.output()
