"""Summarize raw work only; cache hits/dictionary direct paths are excluded."""
import csv,sys
from collections import defaultdict
groups=defaultdict(lambda:[0]*10)
for f in sys.argv[1:]:
    for r in csv.reader(open(f)):
        if r[0]!='DEP':continue
        _,v,n,c,index,a,b,count,ids,close,reads,live_reads,search,live_search,checks=r
        g=groups[v,n.split('__')[0],int(c)]
        bs=int(b)-int(a)
        for i,x in enumerate([1,bs,int(ids),int(close),int(count),int(reads),int(live_reads),int(search),int(live_search),int(checks)]):g[i]+=x
print('vocab,group,cache,calls,raw_bytes,output_nodes,closure_nodes,actually_resolved,all_reads,live_reads,all_searches,live_searches,longest_verifications')
for k,v in sorted(groups.items()):print(','.join(map(str,(*k,*v))))
