"""Primary measure: median same-round dual time / A1 per document, by platform."""
from collections import defaultdict
from statistics import median, geometric_mean
from pathlib import Path
import csv
import sys

for log in sorted(Path(sys.argv[1]).glob("*/transfer.*.log")):
    times = defaultdict(dict)
    counts = defaultdict(list)
    for row in csv.reader(log.open()):
        if not row:
            continue
        if row[0] == "Q_TIME":
            _, suite, vocab, doc, rnd, arm, ns = row
            times[doc, int(rnd)][arm] = int(ns)
        elif row[0] == "CLOSURE_DOC":
            current = row[3]
        elif row[0] == "CLOSURE":
            counts[current].append(list(map(int,row[1:])))
    print(log.parent.name, vocab)
    assert len(counts) == 32 and len(times) == 288
    for lang in ("eng", "arb", "jpn", "zho", ""):
        docs = sorted(d for d in counts if d.startswith(lang))
        pairs = [("a1_dual","density_a1"), ("dual_history","forest_only"), ("forest_only","density_a1")]
        for left, right in pairs:
            ratios = [median(times[d,i][left] / times[d,i][right] for i in range(9)) for d in docs]
            print(lang or "all", left, right, round(geometric_mean(ratios),5), sum(x>1 for x in ratios),len(docs))
        print("end,8,4,2,all", *map(sum,zip(*(x for d in docs for x in counts[d]))))
