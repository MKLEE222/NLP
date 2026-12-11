from collections import defaultdict
import csv
from pathlib import Path
from statistics import median
import sys

p = Path(sys.argv[1])
work = defaultdict(dict)
times = defaultdict(dict)
for row in csv.reader(p.open()):
    if row[0] == "FAIL_WORK":
        _, doc, arm, *stats = row
        work[doc][int(arm)] = tuple(map(int, stats))
    elif row[0] == "FAIL_TIME":
        _, doc, rnd, arm, ns = row
        times[doc, int(rnd)][int(arm)] = int(ns)
assert len(work) == 8
for arm in range(4):
    print("FAIL_SUM", p.stem, arm, *map(sum, zip(*(v[arm] for v in work.values()))))
if times:
    paired = []
    for doc in sorted(work):
        values = []
        for rnd in range(15):
            a, c, reuse, class_first, both, common = (times[doc, rnd][i] for i in range(6))
            values.append((a,c,reuse,class_first,both,common,c-a,reuse-a,class_first-a,both-a,
                           common-c,reuse-common,class_first-common,both-class_first,
                           (both-class_first)-(reuse-common)))
        medians = list(map(median, zip(*values)))
        paired.append(medians)
        print("FAIL_DOC", p.stem, doc, *medians)
    print("FAIL_PAIRED", p.stem, *map(median, zip(*paired)))
