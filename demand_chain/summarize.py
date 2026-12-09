import csv, json, statistics as st, sys
from collections import defaultdict
from pathlib import Path
D=defaultdict(dict); doc={}; obs=defaultdict(list)
for folder in sys.argv[1:]:
    for f in sorted(Path(folder).glob('*.csv')):
        raw=defaultdict(list)
        for row in csv.reader(f.open()):
            typ,v,name,*x=row
            if typ=='TIME': raw[v,name,x[1]].append(int(x[2]))
            if typ=='DEMAND':
                key=(v,name); a=list(map(int,x)); assert len(a)==9 and sum(a[2:6])==a[6] and a[1]<=a[0]
                assert key not in D or D[key]==a
                D[key]=a
            if typ=='DOC':doc[v,name]=int(x[0])
            if typ=='DOC_MISMATCH':raise ValueError(row)
        for k,values in raw.items():
            assert len(values)==5
            obs[k].append(st.median(values))
groups=defaultdict(list)
for (v,n),val in D.items():
    group=n.split('__')[0]
    t={m:st.median(vs) for (vv,nn,m),vs in obs.items() if (vv,nn)==(v,n)}
    assert len(t)==13
    base=min(vv for k,vv in t.items() if k not in ('byte_eager','byte_demand'))
    groups[v,group].append(dict(n=n,ids=doc[v,n],a=val,e=t['icml_flat']/t['byte_eager'], d=t['icml_flat']/t['byte_demand'],
      best_e=base/t['byte_eager'],best_d=base/t['byte_demand'],d_over_e=t['byte_eager']/t['byte_demand']))
for k,rows in sorted(groups.items()):
    col=lambda key: round(st.median(r[key] for r in rows),3)
    counts=[sum(r['a'][i] for r in rows) for i in range(9)]
    print(*k,len(rows),sum(r['ids'] for r in rows),counts,round(100*(1-counts[1]/counts[0]),1),
          *[col(i) for i in ('e','d','d_over_e','best_e','best_d')],sum(r['best_e']>1 for r in rows),sum(r['best_d']>1 for r in rows))
