"""Validate work equivalence and aggregate paired elapsed and thread CPU time."""
from collections import defaultdict
import argparse
import csv
import json
from pathlib import Path
from statistics import median

COUNTS=("opens left right pops tested guard clears row literal budget completed "
        "positive outer lookup saved_empty visits allocations alloc_bytes states "
        "spent_open spilled peak_entries event_digest").split()
COUNTS += [f"peak_{i}" for i in range(9)] + ["peak_ge9"]
SEEDS=(104,233,609)

def pair(rows, lhs, rhs, column):
    return [100*(1-r[lhs][column]/r[rhs][column]) for r in rows]

def main(path):
    result={}
    for v in ("cl100k_base","o200k_base"):
        counts=defaultdict(dict)
        for group,arm,n,*vals in csv.reader((path/f"{v}.counts.csv").open()):
            d=dict(zip(COUNTS,map(int,vals),strict=True),cases=int(n))
            assert sum(d[x] for x in COUNTS[-10:])==d["opens"]
            counts[group][int(arm)]=d
        invariants=set(COUNTS)-{"allocations","alloc_bytes","spilled"}
        for g,arms in counts.items():
            assert set(arms)==set(range(4)),arms.keys()
            assert all(arms[j][key]==arms[0][key] for j in (1,2,3) for key in invariants),g
            for wide,packed in ((0,2),(1,3)):
                assert arms[wide]["allocations"]==arms[packed]["allocations"],g
                assert arms[wide]["spilled"]==arms[packed]["spilled"],g
                assert arms[wide]["alloc_bytes"]*2==arms[packed]["alloc_bytes"]*3,g
        times=defaultdict(list)
        for seed in SEEDS:
            rows=defaultdict(dict)
            for group,r,arm,wall,ck,cpu in csv.reader((path/f"{v}.{seed}.csv").open()):
                j=int(arm)
                d=rows[group,int(r)]
                assert j not in d
                d[j]=(float(wall),float(cpu),int(ck))
            assert len(rows)==9*len(counts)
            for (group,r),d in rows.items():
                assert set(d)==set(range(4))
                assert len({x[2] for x in d.values()})==1,(seed,group,r)
                times[group].append((seed,d))
        result[v]={}
        for g,rows in times.items():
            ds=[d for _,d in rows]
            assert len(ds)==27
            comparisons={}
            for name,lhs,rhs in (("wide_inline_vs_vector",1,0),
                                 ("packed_vector_vs_wide_vector",2,0),
                                 ("packed_inline_vs_packed_vector",3,2),
                                 ("packed_inline_vs_wide_inline",3,1),
                                 ("packed_inline_vs_wide_vector",3,0)):
                a=pair(ds,lhs,rhs,0)
                b=pair(ds,lhs,rhs,1)
                comparisons[name]={
                    "median_elapsed_reduction_pct":median(a),
                    "median_thread_cpu_reduction_pct":median(b),
                    "elapsed_pairs_faster":sum(x>0 for x in a),
                    "elapsed_reduction_by_process":[
                        median(pair([r for k,r in rows if k==seed],lhs,rhs,0))
                        for seed in SEEDS],
                    "thread_cpu_reduction_by_process":[
                        median(pair([r for k,r in rows if k==seed],lhs,rhs,1))
                        for seed in SEEDS],
                }
            result[v][g]={
                "elapsed_ns_per_piece":[median(d[i][0] for d in ds) for i in range(4)],
                "thread_cpu_ns_per_piece":[median(d[i][1] for d in ds) for i in range(4)],
                "comparisons":comparisons,
                "packing_inline_interaction_elapsed_pct":
                    median(100*(1-(d[3][0]/d[2][0])/(d[1][0]/d[0][0])) for d in ds),
                "counts":counts[g],
            }
    result["general_inline_default_gate"]={}
    for v in ("cl100k_base","o200k_base"):
        r=result[v]["all_regex_pieces"]["comparisons"]["packed_inline_vs_packed_vector"]
        result["general_inline_default_gate"][v]=(
            r["median_elapsed_reduction_pct"]>=2.0
            and r["median_thread_cpu_reduction_pct"]>0
            and all(x>0 for x in r["elapsed_reduction_by_process"])
        )
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("raw",type=Path)
    print(json.dumps(main(p.parse_args().raw),indent=2))
