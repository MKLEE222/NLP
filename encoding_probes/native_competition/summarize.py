"""Check arm pairing and checksums, then summarize per-round batch means."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import median

parser=argparse.ArgumentParser()
parser.add_argument("raw",type=Path)
a=parser.parse_args()
out={}
count_names="opens left right pops tested guard clears row literal budget completed positive outer lookup saved_empty".split()
for v in ("cl100k_base","o200k_base"):
    times=defaultdict(list)
    counts=defaultdict(dict)
    for group,arm,n,*vals in csv.reader((a.raw/(v+".counts.csv")).open()):
        assert len(vals)==len(count_names)
        counts[group][int(arm)]=dict(zip(count_names,map(int,vals),strict=True),cases=int(n))
    for seed in (1,2,3):
        rows=defaultdict(dict)
        for g,r,arm,ns,ck in csv.reader((a.raw/f"{v}.{seed}.csv").open()):
            assert int(arm) not in rows[g,int(r)]
            rows[g,int(r)][int(arm)]=float(ns),int(ck)
        assert len(rows)==7*len(counts)
        for (g,r),row in rows.items():
            assert len(row)==5 and len({z[1] for z in row.values()})==1
            times[g].append({i:t for i,(t,ck) in row.items()})
    out[v]={}
    for g,rows in times.items():
        assert len(rows)==21
        out[v][g]={
            "median_ns_per_piece":[median(r[i] for r in rows) for i in range(5)],
            "paired_reduction_vs_base":[median(1-r[i]/r[0] for r in rows) for i in range(5)],
            "posting_paired_reduction_vs_mask":median(1-r[2]/r[1] for r in rows),
            "solo_paired_reduction_vs_mask":median(1-r[4]/r[1] for r in rows),
            "solo_wins_vs_mask":sum(r[4]<r[1] for r in rows),
            "posting_wins_vs_mask":sum(r[2]<r[1] for r in rows),
            "posting_wins_vs_flat":sum(r[2]<r[3] for r in rows),
            "counts":counts[g],
        }
print(json.dumps(out,indent=2))
