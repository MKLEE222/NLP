"""Full ID timing. Only transfer is new. Ratios > 1 favor the denominator."""
from collections import defaultdict
from pathlib import Path
from statistics import median
import csv
import sys

times = defaultdict(dict)
groups = defaultdict(set)
for path in Path(sys.argv[1]).glob("*/*.log"):
    with path.open() as stream:
        for row in csv.reader(stream):
            if not row or row[0] != "Q_TIME":
                continue
            _, suite, vocab, doc, rnd, arm, ns = row
            if suite == "calibration":
                continue
            panel = "new" if suite == "transfer" else "old"
            group = suite if suite in ("wtq_tables", "gutenberg") else doc.split("__")[0]
            groups[panel, vocab, group].add((suite, doc))
            times[vocab, suite, doc, path.parent.name, int(rnd)][arm] = int(ns)

arms = ("density_a1", "density_root2", "density_root3", "density_gated", "density_split")
pairs = [(arms[0], a) for a in arms[1:]] + [(arms[1], arms[2]), (arms[2], arms[4])]
totals = defaultdict(float)
print("Ratios above 1 favor the second arm. Parentheses give both-runner wins.")
print("|Panel|Vocab|Group|N|Base/R2|Base/R3|Base/gated|Base/split|R2/R3|R3/split|")
print("|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
for (panel, vocab, group), docs in sorted(groups.items()):
    samples = defaultdict(list)
    for suite, doc in sorted(docs):
        paired = defaultdict(list)
        for runner in ("401", "973"):
            rows = [times[vocab, suite, doc, runner, i] for i in range(9)]
            assert all(len(row) == 26 for row in rows)
            for arm in arms:
                totals[panel, vocab, runner, arm] += median(row[arm] for row in rows) / 1000
            for a, b in pairs:
                paired[a, b].append(median(row[a]/row[b] for row in rows))
        for pair, results in paired.items():
            samples[pair].append((median(results), min(results)>1))
    print(f"|{panel}|{vocab}|{group}|{len(docs)}|", end="")
    for pair in pairs:
        values, wins = zip(*samples[pair])
        print(f"{median(values):.4f} ({sum(wins)})|", end="")
    print()
print("\nWarm totals in microseconds\n")
print("|Panel|Vocab|Runner|" + "|".join(arms) + "|")
print("|---|---|---|" + "---:|"*len(arms))
for panel in ("new", "old"):
    for vocab in ("cl100k_base", "o200k_base"):
        assert sum(len(d) for (p,v,g),d in groups.items() if (p,v)==(panel,vocab)) == (32 if panel=="new" else 100)
        for runner in ("401","973"):
            print(f"|{panel}|{vocab}|{runner}|" + "".join(f"{totals[panel,vocab,runner,a]:.2f}|" for a in arms))
