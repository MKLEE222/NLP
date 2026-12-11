from collections import defaultdict
import csv
from pathlib import Path
from statistics import median
import sys

p = Path(sys.argv[1])
docs = {}
times = defaultdict(dict)
for row in csv.reader(p.open()):
    if row[0] == "ARM_DOC":
        _, name, *stats = row
        docs[name] = tuple(map(int,stats))
    elif row[0] == "ARM_TIME":
        _, doc, rnd, arm, ns = row
        times[doc, int(rnd)][int(arm)] = int(ns)
assert len(docs) == 16
blocks = defaultdict(list)
for doc in sorted(docs):
    rows = []
    for rnd in range(19):
        a, scalar, c = (times[doc,rnd][i] for i in range(3))
        rows.append((c-a,c-scalar,scalar-a,a/c,scalar/c))
    stat = list(map(median,zip(*rows)))
    blocks[doc.rsplit("__",1)[0]].append(stat)
    print("ARM_DOC_SUM",p.stem,doc,*stat,*docs[doc])
by_work = []
for work, vals in sorted(blocks.items()):
    assert len(vals) == 2
    stat = list(map(median,zip(*vals)))
    by_work.append(stat)
    print("ARM_WORK",p.stem,work,*stat)
assert len(by_work) == 8
print("ARM_GROUP",p.stem,*map(median,zip(*by_work)),
      sum(s[0] < 0 for s in by_work),sum(s[1] < 0 for s in by_work))
