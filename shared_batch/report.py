from collections import defaultdict
import csv
from pathlib import Path
from statistics import median
import sys

p = Path(sys.argv[1])
work = defaultdict(dict)
times = defaultdict(dict)
for row in csv.reader(p.open()):
    if row[0] == "BATCH_TABLE":
        print(p.stem, *row)
    elif row[0] == "BATCH_WORK":
        _, doc, arm, *stats = row
        work[doc][int(arm)] = tuple(map(int, stats))
    elif row[0] == "BATCH_TIME":
        _, doc, kind, round_id, arm, value = row
        times[doc, int(kind), int(round_id)][int(arm)] = int(value)
for lang in ("eng_Latn", "zho_Hans", "jpn_Jpan", "arb_Arab"):
    docs = sorted(doc for doc in work if doc.startswith(lang + "__"))
    assert len(docs) == 8
    counts = [sum(work[d][i][2] for d in docs) for i in range(3)]
    probes = [sum(work[d][i][3] for d in docs) for i in (1, 2)]
    ratios = []
    for kind in (0, 1):
        rows = []
        for doc in docs:
            paired = []
            for rnd in range(11):
                a, b, c, native = (times[doc, kind, rnd][i] for i in range(4))
                paired.append((b/c, a/c, native/c))
            rows.append([median(col) for col in zip(*paired)])
        ratios.append([round(median(col), 4) for col in zip(*rows)])
    print("BATCH_GROUP", p.stem, lang, counts, probes, *ratios)
