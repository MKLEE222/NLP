"""Exact byte-pair rule model. No claim of native tiktoken equivalence.
Run: python structure_lab.py --merges 2048
Training/holdout: separate installed Python standard library files.
"""
import argparse, collections as C, heapq, json, pathlib, random, sysconfig, time, regex
PAT=regex.compile(r"'(?:[sdmt]|ll|ve|re)| ?\p{L}+| ?\p{N}+| ?[^\s\p{L}\p{N}]+|\s+(?!\S)|\s+")
ROOT=pathlib.Path(sysconfig.get_path('stdlib'))
TRAIN=['argparse.py','ast.py','inspect.py','difflib.py','typing.py','pathlib.py','pydoc.py','dataclasses.py']
TEST=['functools.py','enum.py','statistics.py','tokenize.py','dis.py','textwrap.py']
def files(names):return [(n,(ROOT/n).read_text()) for n in names if (ROOT/n).is_file()]
def merge(s,p,z):
 out=[];i=0
 while i<len(s):
  if i+1<len(s) and (s[i],s[i+1])==p:out.append(z);i+=2
  else:out.append(s[i]);i+=1
 return tuple(out)
def train(text,n):
 freq=C.Counter(tuple(w.encode()) for w in PAT.findall(text));seq=list(freq);weights=list(freq.values());idx=C.defaultdict(set);count=C.Counter()
 for i,s in enumerate(seq):
  for p,k in C.Counter(zip(s,s[1:])).items():idx[p].add(i);count[p]+=k*weights[i]
 h=[(-v,p) for p,v in count.items()];heapq.heapify(h);rules=[];vocab=[bytes([i]) for i in range(256)];used=set(vocab)
 while len(rules)<n and h:
  neg,p=heapq.heappop(h)
  if count[p]!=-neg or not count[p]:continue
  b=vocab[p[0]]+vocab[p[1]]
  if b in used:continue
  z=len(vocab);vocab.append(b);used.add(b);rules.append(p)
  for i in list(idx[p]):
   old=seq[i];new=merge(old,p,z);a=C.Counter(zip(old,old[1:]));c=C.Counter(zip(new,new[1:]));seq[i]=new
   for q in a.keys()|c.keys():
    if not c[q]:idx[q].discard(i)
    else:idx[q].add(i)
    if a[q]!=c[q]:
     count[q]+=(c[q]-a[q])*weights[i]
     if count[q]>0:heapq.heappush(h,(-count[q],q))
 return rules,vocab
def graph(rules):
 # conservative dependency graph, explicit edges; IDs unique by training construction
 left=C.defaultdict(set);right=C.defaultdict(set);inp=C.defaultdict(set);out={};adj=[];depth=[];ind=[];tot=0;ov=0;gen=0;anc=[];comparable=0
 for i,(a,b) in enumerate(rules):
  conflict=right[a]|left[b];generation=inp[256+i]|({out[a]} if a in out else set())|({out[b]} if b in out else set());pred=conflict|generation
  bits=0
  for j in pred:bits|=anc[j]|(1<<j)
  anc.append(bits);comparable+=bits.bit_count()
  adj.append([]);ind.append(len(pred));depth.append(1+max((depth[j] for j in pred),default=0));tot+=len(pred);ov+=len(conflict);gen+=len(generation)
  for j in pred:adj[j].append(i)
  left[a].add(i);right[b].add(i);inp[a].add(i);inp[b].add(i);out[256+i]=i
 h=[-i for i,k in enumerate(ind) if not k];heapq.heapify(h);order=[]
 while h:
  i=-heapq.heappop(h);order.append(i)
  for j in adj[i]:
   ind[j]-=1
   if not ind[j]:heapq.heappush(h,-j)
 assert len(order)==len(rules)
 return order,depth,dict(edges=tot,comparable_pairs=comparable,level_width_max=max(C.Counter(depth).values()),competition_edges=ov,generation_edges=gen,depth=max(depth),moved=sum(i!=j for i,j in enumerate(order)),pairs=len(rules)*(len(rules)-1)//2)
def encode(data,ranks,priority=None):
 s=[(v,i,i+1) for i,v in enumerate(data)];e=[-1]*max(0,len(data)-1);events=[]
 while len(s)>1:
  candidates=[]
  for i,(a,b) in enumerate(zip(s,s[1:])):
   r=ranks.get((a[0],b[0]))
   if r is not None:candidates.append((r if priority is None else priority[r],i,r))
  if not candidates:break
  _,i,r=min(candidates);a,b=s[i:i+2];e[a[2]-1]=r;events.append(r);s[i:i+2]=[(256+r,a[1],b[2])]
 return s,e,events
def quant(xs):
 if not xs:return {}
 x=sorted(xs);return {'p50':x[(len(x)-1)//2],'p95':x[int((len(x)-1)*.95)],'max':x[-1]}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--merges',type=int,default=2048);ap.add_argument('--out',default='structure_results.json');a=ap.parse_args();t=time.time();tr=files(TRAIN);te=files(TEST);traintext='\n'.join(s for _,s in tr);rules,vocab=train(traintext,a.merges);rank={p:i for i,p in enumerate(rules)};order,depth,g=graph(rules);alt={r:i for i,r in enumerate(order)};print('trained',len(rules),'seconds',time.time()-t,'graph',g,flush=True)
 traces={};noncanonical=[];tree_traces={i:[] for i in range(256)}
 for i,(l,r) in enumerate(rules):tree_traces[256+i]=tree_traces[l]+[i]+tree_traces[r]
 tree_mismatches=0
 for i,b in enumerate(vocab):
  s,e,_=encode(b,rank)
  if [z[0] for z in s]!=[i]:noncanonical.append(i)
  else:
   traces[i]=e;tree_mismatches+=e!=tree_traces[i]
 words=C.Counter(w.encode() for _,s in te for w in PAT.findall(s));bad=0;bad_trace=0;bad_alt_trace=0;count=0;merges=0;active=set();lengths=[];act_depth=[];maxpiece=0;reuse=0;cutoff_cases=0;cutoff_mismatches=0;nonmonotone=0
 cutoff_ranks=[(k,{p:r for p,r in rank.items() if r<k}) for k in [len(rules)//8,len(rules)//2,3*len(rules)//4]]
 for w,k in words.items():
  s,e,ev=encode(w,rank);s2,e2,_=encode(w,rank,alt);count+=k;merges+=k*len(ev);active.update(ev);bad+=k*(s!=s2);bad_alt_trace+=k*(e!=e2);nonmonotone+=k*(ev!=sorted(ev));maxpiece=max(maxpiece,len(w));lengths.append(len(ev));act_depth.append(len(set(depth[r] for r in ev)))
  rebuild=[-1]*max(0,len(w)-1)
  for v,l,r in s:
   if v not in traces:bad_trace+=k;break
   rebuild[l:r-1]=traces[v]
  else:bad_trace+=k*(e!=rebuild)
  reuse+=k*sum(len(traces.get(v,[])) for v,_,_ in s)
  for threshold,subrank in cutoff_ranks:
   partial,_,_=encode(w,subrank);expected=[j+1 for j,r in enumerate(rebuild) if r==-1 or r>=threshold]+[len(w)];cutoff_cases+=1;cutoff_mismatches+=expected!=[r for _,_,r in partial]
 # single-byte edits inside held-out pieces, plus separate structured stress cases
 rng=random.Random(20261130);pool=[w for w in words if len(w)>=4];stats=[]
 for _ in range(3000):
  w=rng.choice(pool);p=rng.randrange(len(w));op=rng.choice(['insert','delete','replace']);b=bytes([rng.choice(b' abcdef_123')]);q=p if op=='insert' else p+1;rep=b'' if op=='delete' else b;new=w[:p]+rep+w[q:];shift=len(rep)-(q-p)
  s,e,_=encode(w,rank);u,f,_=encode(new,rank);pairs=[(j,j if j<p else j+shift) for j in range(len(e)) if j+1<p or j>=q];pairs=[(j,k) for j,k in pairs if 0<=k<len(f)];bc=sum((e[j]==-1)!=(f[k]==-1) for j,k in pairs);ec=sum(e[j]!=f[k] for j,k in pairs);stats.append((bc,ec))
 stress=[]
 for b in [b' ',b'a',b'0',b'\n',b'-']:
  for n in [32,128,512]:
   w=b*n;s,e,_=encode(w,rank);u,f,_=encode(b+w,rank);stress.append(dict(byte=repr(b),n=n,shifted_survival_changes=sum((x==-1)!=(y==-1) for x,y in zip(e,f[1:])),shifted_event_changes=sum(x!=y for x,y in zip(e,f[1:])),old_ids=len(s),new_ids=len(u)))
 result=dict(train_files=[n for n,_ in tr],test_files=[n for n,_ in te],train_bytes=len(traintext.encode()),test_bytes=sum(len(s.encode()) for _,s in te),rules=len(rules),graph=g,canonical_tokens=len(traces),tree_trace_mismatches=tree_mismatches,expanded_trace_entries=sum(map(len,traces.values())),noncanonical_tokens=noncanonical,holdout_pieces=count,unique_pieces=len(words),reorder_id_or_span_mismatches=bad,reorder_trace_mismatches=bad_alt_trace,trace_recovery_mismatches=bad_trace,nonmonotone_event_pieces=nonmonotone,cutoff_cases=cutoff_cases,cutoff_mismatches=cutoff_mismatches,observed_merges=merges,recovered_merge_events=reuse,active_rules=len(active),max_piece_bytes=maxpiece,unique_piece_merge_count=quant(lengths),unique_piece_active_level_count=quant(act_depth),edit_samples=len(stats),edit_survival_changes=quant([x for x,y in stats]),edit_event_changes=quant([y for x,y in stats]),edits_event_more_than_survival=sum(y>x for x,y in stats),stress=stress,elapsed_seconds=time.time()-t)
 pathlib.Path(a.out).write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2),flush=True)
if __name__=='__main__':main()
