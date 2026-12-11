import csv
from collections import defaultdict
from pathlib import Path
import sys

p = Path(sys.argv[1])
docs = {}
keys = defaultdict(dict)
for row in csv.reader(p.open()):
    if row[0] == "UTF_DOC":
        docs[row[1]] = tuple(map(int, row[2:]))
    elif row[0] == "UTF_KEY":
        _, doc, q, lead, n, distinct, intervals, stops = row
        keys[doc][q, lead] = tuple(map(int, (n, distinct, intervals, stops)))
assert len(docs) == 32
for lang in ("eng_Latn", "zho_Hans", "jpn_Jpan", "arb_Arab", "ALL"):
    group = [d for d in docs if lang == "ALL" or d.startswith(lang + "__")]
    scalar = sum(docs[d][1] for d in group)
    fused = sum(docs[d][3] for d in group)
    stop = sum(docs[d][4] for d in group)
    rows = {}
    visits = defaultdict(int)
    for doc in group:
        for key, (n, distinct, runs, stops) in keys[doc].items():
            assert rows.setdefault(key, (distinct, runs, stops)) == (distinct, runs, stops)
            if not stops:
                visits[key] += n
    assert sum(visits.values()) == fused
    assert sum(r[0] for d in group for r in keys[d].values()) == fused + stop
    print("UTF_GROUP", p.stem, lang, len(group), scalar, fused, stop, len(rows), len(visits))
    for cap in (1, 2, 4, 8, 64):
        select = [k for k in visits if rows[k][0] <= cap]
        covered = sum(visits[k] for k in select)
        payload = sum(12 + min(9*rows[k][1], 64 + 8*rows[k][0]) for k in select)
        intervals = sum(rows[k][1] for k in select)
        print("UTF_CAP", p.stem, lang, cap, len(select), covered, payload, intervals)
    top = sorted(visits, key=lambda k: (-visits[k], k))[:8]
    print("UTF_TOP", p.stem, lang, [(k, visits[k], rows[k][:2]) for k in top])
