from pathlib import Path as P
import csv,sys,ast,collections,numpy as np
e=P(sys.argv[1])
panel={r['doc']:r for r in csv.DictReader(open(P(__file__).with_name('dev_panel.csv')))}
out=csv.writer(sys.stdout,lineterminator='\n')
out.writerow('vocab group docs bytes pieces ids single pair triple direct3plus miss3 memo core_calls core_bytes whole_ns front_ns cutsolve_ns output_push_ns clock_ns setup_adj front_adj short_adj lookup_adj memo_adj core_adj backtrack_adj emit_adj other_adj'.split())
for v in ['cl100k_base','o200k_base']:
 rs=collections.defaultdict(list);bs=collections.defaultdict(dict);ids={}
 for l in (e/(v+'.log')).read_text().splitlines():
  if l.startswith('PASS,'):
   _,_,d,a,_,n,t=l.split(',')
   if a=='62':ids[d]=(int(n),int(t))
  if not l.startswith('STAGE,'):continue
  _,_,d,i,h,y,z,tail=l.split(',',7)
  ns,counts,c=ast.literal_eval(tail)
  n=counts[1];assert ids[d]==(n,c[8])
  assert sum(c[:2])+sum(c[3:7])==n and counts[5]==counts[6]==c[6]
  rs[d].append((float(z)/4096,np.array(ns),np.array(counts),c,n))
 assert len(ids)==len(panel)==len(rs)
 for line in (e/('batch.'+v+'.log')).read_text().splitlines():
  if line.startswith('BATCH,'):
   _,_,d,r,a,y=line.split(',')
   assert (int(r),int(a)) not in bs[d]
   bs[d][int(r),int(a)]=int(y)
 assert len(bs)==len(panel)
 for g in ['N1','N2','N3','N4','C1','C2','N1_books','N1_FLORES','C2_lock','C2_notebook','all']:
  docs=[d for d,r in panel.items() if g in [r['group'],'all'] or (g=='N1_books' and d.startswith('gutenberg')) or (g=='N1_FLORES' and r['group']=='N1' and r['cluster']=='FLORES') or (g=='C2_lock' and r['cluster']=='prism') or (g=='C2_notebook' and r['group']=='C2' and r['cluster']=='nbformat')]
  blank=np.median([a[0] for d in docs for a in rs[d]])
  vals=[]
  for d in docs:
   assert len(rs[d])==7 and len(bs[d])==48
   z,ns,counts,c,n=rs[d][0]
   assert all(a[3]==c for a in rs[d])
   stage=np.median([a[1]-blank*a[2] for a in rs[d]],axis=0)
   batch=[np.median([bs[d][r,a] for r in range(12)]) for a in range(4)]
   vals.append([int(panel[d]['bytes']),n,c[8],*c[:8],*batch,blank,*stage])
  x=np.sum(vals,axis=0);x[15]=blank
  out.writerow([v,g,len(docs),*[round(k,3) for k in x]])
