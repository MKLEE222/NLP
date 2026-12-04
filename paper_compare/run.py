"""Replay a snapshot-only plain-text consumer on recorded, out-of-panel edits."""
from array import array
import json
from pathlib import Path
import random
from statistics import median
import sys
from time import perf_counter_ns

import tiktoken
from tiktoken import _tiktoken

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bpe_public_exploration"))
from cursor_replay import windows


class Encoder:
    def __init__(self, enc, paper, indexed):
        self.enc = enc
        self.paper = paper
        self.indexed = indexed
        self.index = _tiktoken.EditIndex(False, 1, indexed)
        if paper is not None:
            self.index.bind_paper(paper)
        self.text = None
        self.ids = []

    def request(self, snapshot):
        core = self.enc._core_bpe
        if not self.indexed:
            if self.paper is None:
                return self.enc.encode_ordinary(snapshot)
            return self.index.full_ids(core, snapshot)
        if self.text is None:
            self.ids = self.index.initialize(core, snapshot)
        else:
            p, tail = _tiktoken.snapshot_edges(self.text, snapshot)
            if p == len(self.text) == len(snapshot):
                return self.ids.copy()
            old_end = len(self.text) - tail
            new_end = len(snapshot) - tail
            i, j, a, b, t, u = self.index.span(p, old_end)
            # The right guard moved by the net change in document size.
            repaired = snapshot[a:b + new_end - old_end]
            self.ids[t:u] = self.index.replace_window(core, i, j, repaired)
        self.text = snapshot
        return self.ids.copy()


def make_sessions(trace):
    file = Path("editing-traces/sequential_traces") / (trace + ".json.gz")
    sessions = []
    for initial, edits in windows(file, length=64):
        states = [initial]
        for start, stop, insert in edits:
            old = states[-1]
            states.append(old[:start] + insert + old[stop:])
        sessions.append(states)
    return sessions


def benchmark(enc, paper, trace, sessions):
    gold = [[array("I", enc.encode_ordinary(s)) for s in run] for run in sessions]
    arms = {"native_full": (None, False), "icml_full": (paper, False),
            "native_scan1": (None, True), "icml_scan1": (paper, True)}
    for name, args in arms.items():
        for snapshots, expected in zip(sessions, gold):
            doc = Encoder(enc, *args)
            for i, (text, target) in enumerate(zip(snapshots, expected)):
                if array("I", doc.request(text)) != target:
                    raise ValueError((trace, enc.name, name, i))
    times = {arm: [] for arm in arms}
    initial = {arm: [] for arm in arms}
    rng = random.Random(481)
    order = list(arms)
    for _ in range(5):
        rng.shuffle(order)
        for arm in order:
            total = first = 0
            for snapshots in sessions:
                start = perf_counter_ns()
                doc = Encoder(enc, *arms[arm])
                result = doc.request(snapshots[0])
                first += perf_counter_ns() - start
                for text in snapshots[1:]:
                    result = doc.request(text)
                total += perf_counter_ns() - start
                del doc, result
            initial[arm].append(first / 1e6)
            times[arm].append(total / 1e6)
    return dict(trace=trace, vocab=enc.name, snapshots=sum(map(len, sessions)),
                initial_chars=[len(s[0]) for s in sessions],
                median_ms={k: median(t) for k, t in times.items()},
                first_ms={k: median(t) for k, t in initial.items()},
                rounds_ms=times)


def main():
    traces = ("automerge-paper", "clownschool_flat")
    sessions = {name: make_sessions(name) for name in traces}
    results = []
    for vocab in ("cl100k_base", "o200k_base"):
        enc = tiktoken.get_encoding(vocab)
        start = perf_counter_ns()
        paper = _tiktoken.PaperModel(enc._core_bpe)
        setup_ms = (perf_counter_ns() - start) / 1e6
        for name, runs in sessions.items():
            item = benchmark(enc, paper, name, runs)
            item["extra_paper_model_setup_ms"] = setup_ms
            results.append(item)
            print("PAPER_RESULT", json.dumps(item), flush=True)
            Path("bpe-output/results.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
