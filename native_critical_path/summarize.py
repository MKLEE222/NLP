"""Pair whole-request medians on the same file, vocabulary and process."""
import argparse
import csv
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median


def decode(path):
    return gzip.open(path, "rt", newline="") if path.suffix == ".gz" else path.open(newline="")


def summarize(files):
    times = defaultdict(lambda: defaultdict(list))
    profiles = {}
    docs = {}
    checks = []
    mismatches = []
    for path in files:
        with decode(path) as f:
            for row in csv.reader(f):
                kind = row[0]
                if kind == "CHECK":
                    checks.append([path.name, row[1], int(row[2]), int(row[3])])
                elif kind == "DOC_MISMATCH":
                    mismatches.append(row[1:])
                elif kind == "PROFILE":
                    profiles[row[1], row[2]] = list(map(int, row[3:]))
                elif kind == "DOC":
                    docs[row[1], row[2]] = int(row[3])
                elif kind == "TIME":
                    _, vocab, doc, rnd, mode, ns = row
                    times[path.name, vocab, doc][mode].append(int(ns))
                else:
                    raise ValueError(row)
    cells = defaultdict(list)
    for (run, vocab, doc), arms in times.items():
        assert len({len(samples) for samples in arms.values()}) == 1
        cells[vocab, doc].append({m: median(v) for m, v in arms.items()})
    bands = defaultdict(list)
    for (v, doc), paired in cells.items():
        bands[v, doc.split("__")[0]].append((doc, paired))

    def aggregate(rows, candidate, refs):
        ratios = []
        for _, pairs in rows:
            if any(candidate not in p or not all(r in p for r in refs) for p in pairs):
                raise ValueError("candidate and reference rounds differ")
            ratios.append(median(min(p[r] for r in refs) / p[candidate] for p in pairs))
        return dict(median=median(ratios), wins=sum(a > 1 for a in ratios),
                    n=len(ratios), minimum=min(ratios), maximum=max(ratios))

    table = {}
    for (v, panel), rows in sorted(bands.items()):
        modes = set.intersection(*(set(p) for _, pairs in rows for p in pairs))
        anchors = [x for x in ("tiktoken", "rust_gems", "direct", "memo_vec", "memo_span", "all_map", "icml") if x in modes]
        contenders = [x for x in ("fused", "fused_span", "flat_fused", "all_map") if x in modes]
        result = {a: {b: aggregate(rows, a, [b]) for b in anchors if a != b} for a in contenders}
        for a in contenders:
            refs = [b for b in anchors if b != a]
            result[a]["best_control_per_case"] = aggregate(rows, a, refs)
        ps = [profiles[v, n] for n, _ in rows]
        table[v+"+"+panel] = dict(n=len(rows), total_ids=sum(docs[v, n] for n, _ in rows),
                                      input_bytes=sum(p[0] for p in ps),
                                      maximum_piece_bytes=max(p[3] for p in ps),
                                      misses_ge256=sum(p[4] for p in ps), comparisons=result)
    return dict(checks=checks, docs=len(docs), total_ids=sum(docs.values()),
                mismatches=mismatches, results=table)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(json.dumps(summarize(args.inputs), indent=2) + "\n")


if __name__ == "__main__":
    main()
