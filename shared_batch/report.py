from collections import defaultdict
import csv
from pathlib import Path
from statistics import median
import sys

p = Path(sys.argv[1])
docs = {}
times = defaultdict(dict)
for row in csv.reader(p.open()):
    if row[0] == "DIRECT_TABLE":
        print(p.stem, *row)
    elif row[0] == "PAIR_DOC":
        _, name, *stats = row
        docs[name] = tuple(map(int,stats))
    elif row[0] == "PAIR_TIME":
        _, doc, rnd, arm, ns = row
        times[doc, int(rnd)][int(arm)] = int(ns)
assert len(docs) == 16
for lang in ("eng_Latn","zho_Hans","jpn_Jpan","arb_Arab"):
    group = sorted(d for d in docs if d.startswith(lang + "__"))
    assert len(group) == 4
    print("DIRECT_COVERAGE", p.stem, lang, *map(sum,zip(*(docs[d] for d in group))))
    med = []
    for d in group:
        rows = []
        for rnd in range(17):
            a,b,c0,c1,c2,native = (times[d,rnd][i] for i in range(6))
            rows.append((b-a,c0-b,c1-c0,c2-c1,c2-b,c2-a,c1-a,c0-a,c2-native))
        stat = list(map(median,zip(*rows)))
        med.append(stat)
        print("DIRECT_DOC", p.stem,d,*stat)
    print("DIRECT_GROUP",p.stem,lang,*map(median,zip(*med)))
