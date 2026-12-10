import sys,gzip,json,heapq,bisect,re
from pathlib import Path
from probe import Probe,edit,sessions,merged
root=Path(sys.argv[1]); out=Path(sys.argv[2]); start=re.compile(r'[^\s]+|[ \t]+')
def enriched(f):
 d=json.loads(gzip.decompress(f.read_bytes())); old=d['startContent']; bag=[]
 for i,t in enumerate(d['txns']):
  patches=t['patches']
  if len(patches)==1:
   p,n,x=patches[0]
   # Cheap coarse prefilter only; actual native pretoken eligibility later checked.
   local=old[max(0,p-32):p+64]; k=min(p,32)
   span=max((m.end()-k for m in start.finditer(local) if m.start()<=k<m.end()),default=0)
   if span>=16:
    key=(span, (i*2654435761)&0xffffffff, i)
    if len(bag)<80 or key>bag[0][0]:
     if len(bag)==80:heapq.heappop(bag)
     heapq.heappush(bag,(key,p,n,x,old))
  for p,n,x in patches:old=old[:p]+x+old[p+n:]
 assert old==d['endContent']
 return [edit(i,old,[(p,n,x)]) for (_,_,i),p,n,x,old in sorted(bag,reverse=True)]
for vocab in ('cl100k_base','o200k_base'):
 p=Probe(vocab); stat=[]; nout=0
 with (out/(vocab+'.tsv')).open('w') as w:
  for f in sorted(root.glob('*.json.gz')):
   natural=[d for _,ds in sessions(f,12,0) for d in ds]; keys={d.key for d in natural}; ex=[d for d in enriched(f) if d.key not in keys]
   for cohort,cases in [('natural',natural),('enriched',ex)]:
    take=0; total=0
    for d in cases:
     if cohort=='enriched' and take>=16:break
     ob,nb=d.before.encode(),d.after.encode()
     old,new=p.reference(d.before),p.reference(d.after)
     rows=[]; starts=[z[0] for z in d.spans]
     for j,(a,b) in enumerate(zip(new.piece_byte,new.piece_byte[1:])):
      if p.reuse_piece(a,b,old,d.spans,starts) is not None:continue
      q=bisect.bisect_left(starts,b)-1
      if q<0:continue
      l,r,s=d.spans[q]
      if not a<l<b<=r:continue
      obend=s+b-l
      k=bisect.bisect_left(old.piece_byte,obend)-1
      if k<0 or old.piece_byte[k+1]!=obend:continue
      oa=old.piece_byte[k]
      if not oa<s:continue
      if cohort=='enriched' and b-l<16:continue
      assert ob[s:obend]==nb[l:b]
      # Track exactly which byte ranges bilateral repair passes to its raw BPE.
      reads=[]
      got=p.dirty(nb[a:b],a,p.candidates(a,b,old,d.spans,starts),False,reads)
      gold=new.ids[new.piece_token[j]:new.piece_token[j+1]]
      assert got==gold
      ranges=';'.join(f'{u-a}:{v-a}' for u,v in reads) or '-'
      oldgold=old.ids[old.piece_token[k]:old.piece_token[k+1]]
      rows.append([f.name,cohort,d.key,j,(ob[oa:obend]).hex(),(nb[a:b]).hex(),b-l,ranges,','.join(map(str,oldgold)),','.join(map(str,gold))])
     total+=1
     if rows:
      take+=1
      for row in rows:print(*row,sep='\t',file=w);nout+=1
    stat.append([f.name,cohort,total,take])
 (out/(vocab+'.json')).write_text(json.dumps({'transactions':stat,'pairs':nout},indent=2)+'\n')
