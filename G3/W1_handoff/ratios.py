import csv,sys
w=csv.writer(sys.stdout,lineterminator='\n')
w.writerow('vocab group n ns_per_byte pieces_le3_pct direct3plus_pct memo_pct bpe_calls_pct core_byte_pct front_versus_whole_pct cuts_versus_whole_pct push_versus_whole_pct residual_versus_whole_pct'.split())
for r in csv.DictReader(open(sys.argv[1])):
 d={a:float(b) for a,b in r.items() if a not in ['vocab','group']}
 full=d['whole_ns'];n=d['pieces']
 w.writerow([r['vocab'],r['group'],r['docs'],round(full/d['bytes'],3),*[round(100*x,2) for x in [(d['single']+d['pair']+d['triple'])/n,d['direct3plus']/n,d['memo']/n,d['core_calls']/n,d['core_bytes']/d['bytes'],d['front_ns']/full,d['cutsolve_ns']/full,d['output_push_ns']/full,1-(d['front_ns']+d['cutsolve_ns'])/full]]])
