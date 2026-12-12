"""Paired full-output ratios. The disjoint windows are the primary panel."""
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

from evaluate import cohort_of, CONTROLS, CANDIDATES

times = defaultdict(dict)
routes = {}
for log in Path(sys.argv[1]).glob("*/*.log"):
    with log.open() as source:
        for row in csv.reader(source):
            if not row or row[0] not in ("Q_ROUTE", "Q_TIME"):
                continue
            tag, suite, vocab, doc = row[:4]
            key = (suite, vocab, doc)
            if tag == "Q_ROUTE":
                assert routes.setdefault(key, row[4]) == row[4]
            else:
                rnd, arm, ns = row[4:]
                times[key, log.parent.name, rnd][arm] = int(ns)

assert sum(k[0] == "disjoint" for k in routes) == 64
groups = defaultdict(list)
for key in routes:
    suite, vocab, doc = key
    groups[vocab, cohort_of(suite, doc)].append(key)

def ratio(key, baseline):
    paired = []
    for seed in ("401", "973"):
        rounds = 7 if key[0] == "calibration" else 9
        values = []
        for rnd in range(rounds):
            t = times[key, seed, str(rnd)]
            assert set(t) == set(CONTROLS + CANDIDATES + ("density_dispatch", "density_a1"))
            values.append(min(t[a] for a in baseline) / t["density_a1"])
        paired.append(median(values))
    return median(paired)

print("Full IDs, baseline time / density_a1 time. Above 1 favors dispatch.")
print("Only disjoint uses new windows. Other panels are exploratory.\n")
print("|Vocab|Group|N|Adaptive routes|A1 scalar|A1 adaptive|Previous dispatch|Moore|Adaptive|Q123|Best external/six controls|Fastest old candidate each round|")
print("|---|---|---:|---:|---:|---:|---:|---:|---:|")
for (vocab, group), docs in sorted(groups.items()):
    count = sum(routes[k] == "true" for k in docs)
    print(f"|{vocab}|{group}|{len(docs)}|{count}|", end="")
    for arms in (("a1_moore_only",), ("a1_utf8_adapt",), ("density_dispatch",), ("a123_moore_kfast",), ("a123_adapt_kfast",), ("q123_sentinel",), CONTROLS, CANDIDATES):
        values = [ratio(k, arms) for k in docs]
        print(f"{median(values):.3f} ({sum(x > 1 for x in values)}/{len(docs)})|", end="")
    print()
