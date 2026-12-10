
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import csv
import sys
from time import perf_counter

def load(path):
    with path.open() as stream:
        for r in csv.reader(stream):
            if r and r[0]=="BLOCK" and r[3:4]==["1"] and r[6:7]==["8"]:
                yield r

root=Path(sys.argv[2])
for v in ("cl100k_base","o200k_base"):
    if sys.argv[1]=="fit":
        start=perf_counter()
        count=Counter()
        payload={}
        for r in load(root/f"docs.{v}.csv"):
            key=tuple(r[8:12])
            data=r[12].replace(";"," ")+" "+r[13]
            assert payload.setdefault(key,data)==data
            count[key]+=1
        keys=[key for key,n in count.most_common(1024)]
        ids={key:i for i,key in enumerate(keys)}
        (root/f"{v}.dict").write_text("\n".join(payload[key] for key in keys))
        plans=defaultdict(list)
        opportunities=defaultdict(int)
        raw=defaultdict(int)
        with (root/f"fresh.{v}.csv").open() as source:
            for r in csv.reader(source):
                if r and r[0]=="RAW" and r[4]=="1":
                    raw[r[3]]+=int(r[-1])
        for r in load(root/f"fresh.{v}.csv"):
            name=r[2]
            opportunities[name]+=1
            key=tuple(r[8:12])
            if key in ids:
                assert payload[key]==r[12].replace(";"," ")+" "+r[13]
                plans[name].append(f"{r[4]} {r[7]} {ids[key]}")
        with (root/f"{v}.meta").open("w") as out:
            print("name,opportunities,hits,raw",file=out)
            for name in opportunities:
                (root/f"{v}.{name}.plan").write_text("\n".join(plans[name]))
                print(name,opportunities[name],len(plans[name]),raw[name],sep=",",file=out)
        print("FIT",v,len(keys),round(perf_counter()-start,3),len(keys)*36)
    else:
        reads=defaultdict(list)
        with (root/f"timed.{v}.csv").open() as source:
            for r in csv.reader(source):
                if r and r[0]=="PLAN":
                    reads[r[2],int(r[4])].append(int(r[5]))
        with (root/f"{v}.meta").open() as source:
            rows=list(csv.DictReader(source))
        total=[0.0]*3
        trials=hits=raw=win=0
        for r in rows:
            name=r["name"]
            a,b,c=[median(reads[name,arm]) for arm in range(3)]
            for i,t in enumerate((a,b,c)):total[i]+=t
            trials+=int(r["opportunities"])
            hits+=int(r["hits"])
            raw+=int(r["raw"])
            win+=c<a
            print("DOCUMENT",v,name,a,b,c,r["opportunities"],r["hits"],r["raw"])
        a,b,c=total
        print("RESULT",v,len(rows),win,hits,trials,raw,
              round((a-c)/len(rows)/1000,4),round((a-c)/trials,4),
              round((b-a)/len(rows)/1000,4),round((b-c)/len(rows)/1000,4),
              round(a/c,5))
