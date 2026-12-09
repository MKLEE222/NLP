"""Measure the guard against the same eager engine, after exact ID checks."""
import csv
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median


for path in sorted(Path(sys.argv[1]).glob("*/*/*.csv")):
    times = defaultdict(list)
    bypassed = raw = 0
    with path.open() as stream:
        for row in csv.reader(stream):
            if row and row[0] == "TIME":
                _, _, doc, _, mode, ns = row
                times[doc, mode].append(float(ns))
            elif row and row[0] == "GUARD":
                bypassed += int(row[3])
                raw += int(row[4])
    docs = {doc for doc, _ in times}
    ratios = [median(times[doc, "byte_eager"]) / median(times[doc, "byte_guard"]) for doc in sorted(docs)]
    print(f"{path}: {len(docs)} docs, bypassed {bypassed}/{raw} raw byte positions, median eager/guard {median(ratios):.4f}")
