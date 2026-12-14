import csv,statistics,sys
from pathlib import Path
p=Path(__file__).resolve().parent
def read(tag,i):
 with open(p/(tag+i+'.csv')) as f:return {(r['vocab'],r['group']):r for r in csv.DictReader(f)}
sets=[(read('ratios',i),read('stages',i)) for i in ('','2','3')]
w=csv.writer(sys.stdout,lineterminator='\n')
w.writerow('vocab group docs pieces ids pct_le3 pct_direct_ge3 pct_memo pct_core pct_core_bytes ns_B front_min front_med front_max cuts_med push_med nonadd_med clock_adj_front clock_adj_short clock_adj_lookup clock_adj_core clock_adj_backtrack clock_adj_emit'.split())
for key in sets[0][0]:
 rs=[r[key] for r,s in sets];ss=[s[key] for r,s in sets]
 for s in ss:assert [s[k] for k in list(s)[2:14]]==[ss[0][k] for k in list(s)[2:14]]
 def val(k,fn=statistics.median):return fn(float(r[k]) for r in rs)
 def share(k):return round(statistics.median(100*float(s[k+'_adj'])/float(s['whole_ns']) for s in ss),2)
 w.writerow([*key,rs[0]['n'],int(float(ss[0]['pieces'])),int(float(ss[0]['ids'])),*[val(k) for k in 'pieces_le3_pct direct3plus_pct memo_pct bpe_calls_pct core_byte_pct ns_per_byte'.split()],*[val('front_versus_whole_pct',f) for f in (min,statistics.median,max)],*[val(k) for k in 'cuts_versus_whole_pct push_versus_whole_pct residual_versus_whole_pct'.split()],*[share(k) for k in 'front short lookup core backtrack emit'.split()]])
