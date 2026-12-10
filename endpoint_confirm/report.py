
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

root=Path(sys.argv[1])
ok=True
for v in ("cl100k_base","o200k_base"):
    data=defaultdict(lambda:defaultdict(list))
    for row in csv.reader((root/f"{v}.csv").open()):
        if not row:continue
        assert row[0]!="DOC_MISMATCH",row
        if row[0] in ("TIME","FRONT"):
            data[row[2]][row[0]+row[4]].append(int(row[5]))
    assert len(data)==16
    for group in ("eng_Latn","zho_Hans","jpn_Jpan","arb_Arab"):
        ratios=[]
        for name,arms in sorted(data.items()):
            if not name.startswith(group):continue
            assert len(arms)==15 and all(len(x)==9 for x in arms.values()), (name,list(arms))
            t={a:median(x) for a,x in arms.items()}
            baseline=min(x for a,x in t.items() if a.startswith("TIME") and a not in ("TIMEhalf_paper","TIMEhalf_flat","TIMElean_half"))
            ratios.append([t["TIMEicml"]/t["TIMEhalf_paper"],
                           baseline/t["TIMEhalf_paper"],t["TIMElean_split"]/t["TIMElean_half"],
                           baseline/t["TIMElean_half"],t["FRONT0"]/t["FRONT1"]])
        assert len(ratios)==4
        med=[round(median(r[i] for r in ratios),4) for i in range(5)]
        wins=[sum(r[i]>1 for r in ratios) for i in range(5)]
        print("ENDPOINT",v,group,med,wins)
        if group=="eng_Latn":ok &= med[1]>1.0 and wins[1]>=3
if len(sys.argv)>2:
    sys.exit(0 if ok else 2)
