from collections import defaultdict
import csv
import json
from pathlib import Path
import sys
from statistics import median

root=Path(sys.argv[1])
seeds=(104,233,609)
summary={}
for vocab in ("cl100k_base","o200k_base"):
    stats={}
    times=defaultdict(list)
    for seed in seeds:
        for row in (root/f"{vocab}.{seed}.stats").read_text().splitlines():
            label,v,lang,*nums,rest = row.split(",",13)
            if label!="stats":
                raise ValueError(row)
            assert v==vocab and len(nums)==10,(nums,rest)
            fields=("docs bytes ids pieces misses miss_bytes miss_ge100 distinct_misses "
                    "top256_miss_occurrences split_diff_docs").split()
            case=dict(zip(fields,map(int,nums),strict=True),id_mismatch_docs=json.loads(rest))
            assert len(case["id_mismatch_docs"])==10
            if lang in stats:assert stats[lang]==case
            stats[lang]=case
        rows=defaultdict(dict)
        for v,lang,r,arm,ns,ck in csv.reader((root/f"{vocab}.{seed}.csv").open()):
            assert v==vocab
            j=int(arm)
            assert j not in rows[lang,int(r)]
            rows[lang,int(r)][j]=float(ns),int(ck)
        assert len(rows)==36
        for (lang,r),d in rows.items():
            assert len({z[1] for z in d.values()})==1
            want=set(range(10))-{j for j,x in enumerate(stats[lang]["id_mismatch_docs"]) if x>0}
            if stats[lang]["split_diff_docs"]>0:want.discard(7)
            assert set(d)==want
            times[lang].append({i:z[0] for i,z in d.items()})
    summary[vocab]={}
    for lang,ds in times.items():
        assert len(ds)==27
        vals={str(i):median(d[i] for d in ds) for i in ds[0]}
        delta={}
        for name,a,b in [
            ("gems_stock_vs_tk_stock",1,0),
            ("fast_split_with_tk_vs_tk_split",4,2),
            ("fast_split_with_gems_vs_tk_split",5,3),
            ("gems_core_vs_tk_core_with_tk_split",3,2),
            ("gems_core_vs_tk_core_with_fast_split",5,4),
            ("oracle_vs_gems_core_with_fast_split",7,5),
            ("cut_vs_gems_core_with_fast_split",9,5),
            ("cut_vs_tk_core_with_fast_split",9,4),
        ]:
            if a not in ds[0] or b not in ds[0]:continue
            x=[100*(1-d[a]/d[b]) for d in ds]
            delta[name]={"pooled_pair_median_pct":median(x),
                         "by_process_pct":[median(x[j:j+9]) for j in range(0,27,9)]}
        summary[vocab][lang]={"stats":stats[lang],"ns_per_byte":vals,"deltas":delta}
print(json.dumps(summary,indent=2))
