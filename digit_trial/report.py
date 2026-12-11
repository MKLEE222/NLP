"""Summarize paired per-round timing differences by document and language."""
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

root = Path(sys.argv[1])
for vocab in ("cl100k_base", "o200k_base"):
    rounds = defaultdict(dict)
    coverage = {}
    check = None
    with (root / f"{vocab}.csv").open() as source:
        for row in csv.reader(source):
            if not row:
                continue
            kind = row[0]
            assert kind != "DOC_MISMATCH", row
            if kind == "DIGIT_CHECK":
                check = tuple(map(int, row[2:]))
            elif kind == "DIGITS":
                coverage[row[2]] = tuple(map(int, row[3:]))
            elif kind in ("TIME", "FRONT"):
                values = rounds[kind, row[2], int(row[3])]
                assert row[4] not in values, row
                values[row[4]] = int(row[5])
    assert check and check[0] == 1600
    assert len(coverage) == 16
    print("DIGIT_CHECK", vocab, *check)
    for kind, names in (
        ("TIME", ("lean_split", "lean_half", "digit_split", "digit_half")),
        ("FRONT", ("0", "1", "2", "3")),
    ):
        groups = defaultdict(list)
        for doc, counts in sorted(coverage.items()):
            samples = []
            for i in range(9):
                values = rounds[kind, doc, i]
                a, b, c, d = (values[name] for name in names)
                samples.append((a-c, b-d, (b-d)-(a-c), b/d,
                                values.get("icml", d)/d, values.get("rust_gems", d)/d))
            metrics = tuple(median(column) for column in zip(*samples))
            groups[doc.split("__")[0]].append((metrics, counts))
            print("DIGIT_DOC", vocab, kind, doc, *metrics, *counts)
        for language, results in sorted(groups.items()):
            assert len(results) == 4
            metrics = [round(median(column), 4) for column in zip(*(m for m, _ in results))]
            counts = [sum(column) for column in zip(*(n for _, n in results))]
            wins = sum(m[1] > 0 for m, _ in results)
            print("DIGIT_GROUP", vocab, kind, language, *metrics, wins, *counts)
