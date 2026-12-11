from collections import defaultdict
import csv
from pathlib import Path
from statistics import median
import sys

p = Path(sys.argv[1])
docs = {}
times = defaultdict(dict)
for row in csv.reader(p.open()):
    if row[0] == "PAIR_TABLE":
        print(p.stem, *row)
    elif row[0] == "PAIR_DOC":
        docs[row[1]] = tuple(map(int,row[2:]))
    elif row[0] == "PAIR_TIME":
        _, doc, rnd, arm, ns = row
        times[doc, int(rnd)][int(arm)] = int(ns)
assert len(docs) == 16
for lang in ("eng_Latn","zho_Hans","jpn_Jpan","arb_Arab"):
    group = sorted(d for d in docs if d.startswith(lang + "__"))
    assert len(group) == 4
    print("PAIR_COVERAGE", p.stem, lang, *map(sum,zip(*(docs[d] for d in group))))
    med = []
    for d in group:
        rows = []
        for rnd in range(17):
            a,b,c,interval,compact,native = (times[d,rnd][i] for i in range(6))
            rows.append((b-a,c-b,c-a,interval-a,compact-a,interval-c,compact-c,c-native))
        stat = list(map(median,zip(*rows)))
        med.append(stat)
        print("PAIR_PAIRED_DOC", p.stem,d,*stat)
    print("PAIR_GROUP",p.stem,lang,*map(median,zip(*med)))
