from collections import defaultdict
import csv
from pathlib import Path
from statistics import median
import sys

p = Path(sys.argv[1])
docs = set()
rounds = defaultdict(dict)
build = defaultdict(dict)
for row in csv.reader(p.open()):
    if row[0] == "CON_DOC":
        docs.add(row[1])
    elif row[0] == "CON_TIME":
        _, doc, rnd, schedule, arm, ns = row
        rounds[doc, int(rnd), int(schedule)][int(arm)] = int(ns)
    elif row[0] == "CON_BUILD":
        _, rnd, mode, dense, table = row
        build[int(rnd)][int(mode)] = int(dense), int(table)

assert len(docs) == 8 and len(build) == 7
constructed = [[a[0][0], a[1][0], a[1][1], a[1][0] + a[1][1] - a[0][0]] for a in build.values()]
print("CON_BUILD_GROUP", p.stem, *map(median, zip(*constructed)))
group = []
for doc in sorted(docs):
    samples = []
    for rnd in range(15):
        raw, immediate, deferred, write, replay = (
            rounds[doc, rnd, sched][1] - rounds[doc, rnd, sched][0] for sched in range(5)
        )
        samples.append((raw, immediate, deferred, write, replay, immediate - raw, deferred - immediate))
    result = list(map(median, zip(*samples)))
    group.append(result)
    print("CON_PAIRED_DOC", p.stem, doc, *result)
print("CON_PAIRED_GROUP", p.stem, *map(median, zip(*group)))
