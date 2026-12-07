from collections import defaultdict
import csv
import json
from pathlib import Path
import sys
from statistics import median

root=Path(sys.argv[1])
out={}
for v in ("cl100k_base","o200k_base"):
    rows=defaultdict(dict)
    for seed in (104,233,609):
        for vocab,lang,bin,n,byte,r,mode,ns,check in csv.reader((root/f"{v}.{seed}.bins.csv").open()):
            assert vocab==v
            a=rows[lang,int(bin),int(n),int(byte),seed,int(r)]
            assert int(mode) not in a
            a[int(mode)]=float(ns),int(check)
    group=defaultdict(list)
    for (lang,b,n,byte,seed,r),vals in rows.items():
        assert set(vals)==set(range(3)) and len(set(x[1] for x in vals.values()))==1
        group[lang,b,n,byte].append([vals[i][0] for i in range(3)])
    out[v]={}
    for (lang,b,n,byte),pieces in sorted(group.items()):
        assert len(pieces)==27
        out[v].setdefault(lang,{})[b]={
            "range":["<=7","8-15","16-31","32-63","64-99",">=100"][b],
            "count":n,"bytes":byte,
            "ns_per_piece":[median(row[i] for row in pieces) for i in range(3)],
            "gems_vs_tk_paired_reduction_pct":median(100*(1-row[1]/row[0]) for row in pieces),
            "cut_vs_gems_paired_reduction_pct":median(100*(1-row[2]/row[1]) for row in pieces),
        }
print(json.dumps(out,indent=2))
