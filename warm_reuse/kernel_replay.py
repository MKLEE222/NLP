"""Measure aggregate raw calls in isolation, keeping Python/Rust call overhead."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from probe import Probe, sessions


def inputs(p, groups):
    batches = defaultdict(lambda: [[], [], 0])
    for cohort, edits in groups:
        old = p.reference(edits[0].before)
        target = batches[cohort]
        for d in edits:
            ref = p.reference(d.after)
            known = p.oracle(old, ref, d.spans)
            data = d.after.encode()
            for arm, plan in enumerate((None, known)):
                reads = []
                state, returned, _ = p.request(d, old, plan, reads)
                assert state == ref and returned == ref.ids
                target[arm].extend(data[a:b] for a, b in reads)
            target[2] += 1
            old = ref
    return batches


def replay(raw, seq, inner):
    start = perf_counter_ns()
    for _ in range(inner):
        for piece in seq:
            raw(piece)
    return perf_counter_ns() - start


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('traces', type=Path)
    ap.add_argument('source', type=Path, help='same probe receipt for panel identity')
    ap.add_argument('out', type=Path)
    args = ap.parse_args()
    packet = json.loads(args.source.read_text())
    cfg = packet['config']
    corpus = [sessions(args.traces / filename, cfg['window'], cfg['multi'])
              for filename in sorted(packet['input_sha256'])]
    result = {}
    rounds, inner = 11, 120
    for vocab in ('cl100k_base', 'o200k_base'):
        p = Probe(vocab)
        pool = defaultdict(lambda: [[], [], 0])
        for trace in corpus:
            for cohort, (ref, oracle, n) in inputs(p, trace).items():
                row = pool[cohort]
                row[0].extend(ref)
                row[1].extend(oracle)
                row[2] += n
        for cohort, (ref, oracle, n) in pool.items():
            key = cohort + '+' + vocab
            ref_stats = packet['summary'][key]
            assert n == ref_stats['n']
            assert len(ref) == ref_stats['baseline_raw_calls']
            assert len(oracle) == ref_stats['oracle_raw_calls']
            assert sum(map(len, ref)) == ref_stats['baseline_raw_bytes']
            assert sum(map(len, oracle)) == ref_stats['oracle_raw_bytes']
            times = [[], []]
            for seq in (ref, oracle):
                replay(p.raw, seq, 3)
            for j in range(rounds):
                for k in ((0, 1) if j % 2 == 0 else (1, 0)):
                    times[k].append(replay(p.raw, (ref, oracle)[k], inner))
            result[key] = dict(baseline_ns=times[0], oracle_ns=times[1],
                               baseline_us_per_txn=median(times[0])/inner/n/1000,
                               oracle_us_per_txn=median(times[1])/inner/n/1000,
                               paired_delta_us_per_txn=median(a-b for a,b in zip(*times))/inner/n/1000,
                               n=n)
    args.out.write_text(json.dumps(dict(rounds=rounds, inner=inner, results=result), indent=2)+'\n')


if __name__ == '__main__':
    main()
