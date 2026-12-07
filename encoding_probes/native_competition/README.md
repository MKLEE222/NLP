# Native cut queries: mask, bounded postings, and single known competitor

The prototype ports the output-directed raw-byte cut model from
`a7cd5918`. Regex runs up front in Python to fix the workload. Native
timing includes exact whole-piece dictionary hits, per-piece state,
raw BPE, and complete ID output; it excludes regex, construction of the
index, and any editor/UI work. It does not compare against tiktoken or
rust-gems/bpe throughput.

## Arms

| Arm | Root discovery at a cut |
|---|---|
| 0 | Lazy left/right tries with the original ordered heap traversal. |
| 1 | Arm 0 plus interned one-byte mask on cold outer queries only. |
| 2 | Arm 1 plus a bounded local query when the bit is set. Enumerate up to 8 lower-rank canonical roots from suffix/byte postings, compare their right literals, then validate active roots in rank order. Over budget falls back before perturbing cut state. |
| 3 | On demand, enumerate exact overlapping roots using tries and sort them once, then consume the ordered row. No heap. |
| 4 | Arm 1 plus a static sparse table for keys with exactly one possible earlier canonical root. Verify that right literal and recursively test activity. All other keys fall back. |

For arms 2 and 4 the proven left boundary restricts active earlier roots at
the right edge to suffixes of the current candidate. The rank is strictly
less than the candidate's rank: at equal rank the crossing occurrence
cannot start earlier. First-byte-keyed postings supply potential events,
not proofs of activity. Literal matching and recursive edge survival
remain necessary. When a specialized query finds a death, this exact
key is written into shared state. A negative specialized query never
writes a permanent surviving cut. No information from the independent
greedy reference is available to the timed encoder.

Arm 2 is intentionally budgeted. The single-root index in arm 4 stores
byte plus 24-bit rank and offsets. Its logical extra payload is
4,122,216 B / 6,670,144 B for cl100k/o200k, before allocations. All arms in
the benchmark coexist in the same loaded dictionary; these numbers do
not measure peak RSS.

## Reproduction

Extract `cut_program.py` from the pinned ancestor and use the verified
official cl100k/o200k rank files. Python 3.12.16 with regex 2026.12.2 generated
the archived panels. GCC 14.2.0, x86_64 Intel Xeon Platinum 8573C.

```sh
d=encoding_probes/native_competition
w=$(mktemp -d)
tar -xJf encoding_probes/static_cut/local_probes.tar.xz -C "$w" cut_program.py
PYTHONPATH="$w" python "$d/prepare.py" /path/to/cl100k /path/to/o200k "$w/data" --panel development
g++ -std=c++20 -O3 -DNDEBUG "$d/probe.cc" -o "$w/speed"
g++ -std=c++20 -O3 -DCOUNT "$d/probe.cc" -o "$w/count"
for v in cl100k_base o200k_base; do
    "$w/count" "$w/data/$v.bin" 1 > "$w/$v.counts.csv"
    for s in 1 2 3; do
        "$w/speed" "$w/data/$v.bin" "$s" > "$w/$v.$s.csv"
    done
done
python "$d/summarize.py" "$w"
```

Repeat with `--panel new_modules` and a separate output directory. The
two panels are different sets of standard-library files, not different
application domains. The benchmark preflights full greedy ID equality on
all five arms in both builds. Release timing uses three processes per
vocabulary with seven paired randomized arm-order rounds each. Reported
changes are medians of paired duration ratios, not speedup ratios or
confidence intervals. In speed CSVs: group, round, arm, ns per piece,
checksum. Counts are keyed by group, arm, cases, and fields in
`summarize.py`. Raw rows, fixture logs, and summary JSON are under `raw/`.

## Result

Reduction in elapsed time relative to native arm 0, median of paired rounds.
Rows are kernel timings over all pieces in the listed panel or group.

| Panel and group | Vocabulary | Cold one-byte mask | Bounded postings | Sorted rows | Single competitor |
|---|---|---:|---:|---:|---:|
| Development, all regex pieces | cl100k | +7.80% | +1.81% | −12.90% | +4.11% |
| Development, all regex pieces | o200k | +1.63% | −6.56% | −14.29% | +1.55% |
| New modules, all regex pieces | cl100k | +4.35% | −2.29% | −14.77% | +2.13% |
| New modules, all regex pieces | o200k | +0.70% | −7.14% | −17.10% | −1.42% |
| New modules, nonlookup identifiers | cl100k | +6.14% | −5.25% | −25.03% | +3.65% |
| New modules, nonlookup identifiers | o200k | +1.43% | −14.52% | −28.18% | +2.62% |

The masked arm turned the earlier work-count reductions into a modest
native win on cl100k; o200k remained close to flat on all pieces in the
second panel. All 169,286 panel/vocabulary/input rows agreed exactly in
all five arms (206,167 reference IDs per arm, counting duplicates across
the panels and groups).

On new-module cl100k all pieces the bounded arm opened 8,927 cuts versus
9,792 for the mask and popped 30,969 heap entries versus 36,807. The
decreased work still lost elapsed time. Removing the dynamic scans via
a single-rule table also failed to establish a consistent win on all
pieces. Sorted exact rows lost on both regular panels. About 92% of
the all-piece input rows hit the whole-piece dictionary directly.
Raw fixed-size code chunks bypass regex and should not be used as estimates
of production gains. The two panels reuse the same periodic stress cases;
their timing differences are not independent workload confirmations.

Keep the cold one-byte mask as a candidate. For the remaining difficult
queries, first measure the maximum live heap size per cut and time spent
creating its buffer. A fixed inline frontier with overflow to the same
priority queue would preserve lazy traversal and reuse when fit, without
adding a dictionary index or changing rule semantics. It is a hypothesis;
this probe does not measure frontier occupancy or allocation cost.
