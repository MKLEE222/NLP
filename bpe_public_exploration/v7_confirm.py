"""Frozen V6 regression panel. Complete caller-owned IDs, including first encoding."""
import argparse
from array import array
from collections import defaultdict
import gc
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import sys
import time

import tiktoken
from tiktoken import _tiktoken

import experiment as v5
import v6_confirm as v6

NEW = ("split64", "scan64")
OLD = v6.CONTROLS + (v6.CANDIDATE,)
tick = time.perf_counter_ns


class CheckpointDocument:
    def __init__(self, enc, text, split):
        if v5.sha(enc._pat_str) not in (v5.PAT_HASH[n] for n in v6.VOCABS):
            raise ValueError("Tokenizer outside the certified pair")
        self.kernel = enc._core_bpe
        self.index = _tiktoken.EditIndex(split, 64)
        self.text = text
        self.ids = self.index.initialize(self.kernel, text)

    def output(self):
        return self.ids.copy()

    def edit(self, event):
        p, q, replacement = event
        i, j, a, b, t, u = self.index.span(p, q)
        window = self.text[a:p] + replacement + self.text[q:b]
        middle = self.index.replace_window(self.kernel, i, j, window)
        self.ids[t:u] = middle
        self.text = self.text[:p] + replacement + self.text[q:]
        return self.output()


def create(enc, text, mode):
    if mode in NEW:
        return CheckpointDocument(enc, text, mode == "split64")
    return v6.state(enc, text, mode)


def correctness(enc, groups):
    trials = [("synthetic", s, v5.synthetic(s, 90872, 40)[1]) for s in
              ("", "a", "A"*64+"2\r\n漢🙂", "9"*144, " "*4096, "xy!!z"*303)]
    trials.extend(row for group in groups.values() for row in group)
    comparisons = 0
    for name, text, events in trials:
        split, scan = [create(enc, text, method) for method in NEW]
        for e in [None, *events]:
            if e is not None:
                text = v5.replace(text, e)
            gold = enc.encode_ordinary(text)
            cp = None
            for doc in (split, scan):
                got = doc.output() if e is None else doc.edit(e)
                assert got == gold, (name, e)
                points = doc.index.checkpoints()
                if cp is not None:
                    assert cp == points, (name, e, "mismatched arms")
                cp = points
                if e is None:
                    assert [k for k,_ in points] == v5.general_cuts(text, 64)
                got.append(-1)
                assert doc.output() == gold, "caller mutated document"
                if e is not None:
                    assert doc.previous == doc.previous_snapshot, "document mutated prior output"
                doc.previous, doc.previous_snapshot = got, got.copy()
                comparisons += 1
    return comparisons


def run(enc, group, sessions, replica):
    prepared = [(n,s,ed,v5.oracle(enc,s,ed)) for n,s,ed in sessions]
    rows = defaultdict(list)
    init_times = defaultdict(list)
    rng = random.Random(706401 + replica)
    rounds = 5
    for _ in range(rounds):
        order = list(OLD + NEW)
        rng.shuffle(order)
        for method in order:
            gc.collect()
            initial = total = 0
            for name, text, edits, gold in prepared:
                start = tick()
                doc = create(enc, text, method)
                ids = doc.output()
                dt = tick() - start
                initial += dt
                total += dt
                assert array("I",ids) == gold[0], (name, method)
                for e, ref in zip(edits, gold[1:], strict=True):
                    start = tick()
                    ids = doc.edit(e)
                    total += tick() - start
                    assert array("I",ids) == ref, (name, method, e)
                del doc, ids
            rows[method].append(total)
            init_times[method].append(initial)
    med = {m:statistics.median(times)/1e6 for m,times in rows.items()}
    best = min(OLD,key=med.get)
    return dict(group=group, best=best, ms=med, rounds_ns=rows, initial_ns=init_times,
                edits=sum(len(ed) for _,_,ed,_ in prepared),
                vs_old=med[best]/med["scan64"], vs_split=med["split64"]/med["scan64"],
                split_vs_old=med[best]/med["split64"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, help="Pinned independent corpus")
    args = parser.parse_args()
    dest = Path("bpe-output/results.json")
    dest.parent.mkdir(exist_ok=True)
    replica = int(os.getenv("PYTHONHASHSEED","1"))
    result = dict(panel=str(args.manifest or "V6 reused for development"), replica=replica, python=sys.version,
                  tiktoken=tiktoken.__version__, limits=v6.LIMITS, tables={})
    groups = v6.workload(args.manifest)
    for vocab in v6.VOCABS:
        enc = tiktoken.get_encoding(vocab)
        checks = correctness(enc, groups)
        result["tables"][vocab] = table = {"correctness_outputs":checks}
        print("V7_CORRECT", vocab, checks, flush=True)
        for group, sessions in groups.items():
            row = run(enc, group, sessions, replica)
            table[group] = row
            dest.write_text(json.dumps(result, indent=2))
            fields = {k:row[k] for k in ("group","best","vs_old","vs_split","split_vs_old")}
            print("V7_ROW", json.dumps(dict(vocab=vocab, **fields,
                  best_ms=row["ms"][row["best"]], split_ms=row["ms"]["split64"],
                  scan_ms=row["ms"]["scan64"])), flush=True)
    for name,metric in (("scan","vs_old"), ("split","split_vs_old")):
        result[name+"_passes"] = all(result["tables"][v][g][metric] >= threshold
            for v in v6.VOCABS for g,threshold in v6.LIMITS.items())
    dest.write_text(json.dumps(result,indent=2))
    print("V7_GATE", result["scan_passes"], result["split_passes"], flush=True)


if __name__ == "__main__":
    main()
