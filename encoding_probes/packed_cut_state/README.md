# Packed 48-byte cut state: a 2×2 queue and entry-layout control

This extends the heap-occupancy experiment at `57085a6`. All arms keep
the cold one-byte guard, queue/frontier definition, ordering, spill behavior,
and full token output. Unlike the prior small-buffer comparison, packing
and inlining are separately controlled in one process.

| Arm | Heap item | Queue | Target state bytes on x86-64 release |
|---|---:|---|---:|
| 0 | 24 B | vector | 48 |
| 1 | 24 B | two inline slots, then vector | 72 |
| 2 | 16 B | vector | 48 |
| 3 | 16 B | two inline slots, then vector | 48 |

A packed record leaves the 64-bit ordering key and 32-bit end position
unchanged. It stores the terminal flag in the high bit of the 32-bit
right-trie node field. The executable checks the dictionary-wide node
bound before encoding any input; an unrepresentable dictionary is
rejected by the benchmark, not silently truncated. The compact inline
state stores the opened flag alongside the size/spill field in its
existing queue header. The previous wide-inline footprint is retained
as an explicit control.

The key comparison is arm 3 vs 2: keeping the same entry encoding,
does inlining still help if both per-position states are 48 bytes?
Arm 2 vs 0 measures item packing with the vector untouched. Arm 3 vs 1
measures the combined effect of packing items and reducing state
footprint in the inline design. That last comparison alone does not
isolate state size from other effects of packing.

## Locked evaluation

- Rerun the two earlier exact fixtures for comparability.
- New modules: difflib, tarfile, inspect, dis, distinct from both earlier
  panels. The all-piece result is primary, not the 256-byte raw chunks or
  the nonlookup-only slice. These are new Python sources, not a novel
  domain. Synthetic periodic cases replay the earlier 32 cases.
- For a general default require arm 3 to lower median paired elapsed time
  by at least 2% over arm 2 in both vocabularies on the new all-piece panel,
  with each process's median elapsed contrast positive and the pooled
  thread-CPU contrast positive. This threshold is a selection rule, not
  a statistical confidence claim. Failure only demotes inline storage;
  the packed-vector result is evaluated separately.
- Complete reference IDs in all arms, in both counter and release builds.
  All search counters and the tested-event rolling digest must match.
  The within-queue arm pairs must have the same growth/spill counts, and
  the packed queue's cumulative requested vector bytes must be 2/3 of the
  wide queue's. That ratio is about requested payload, not process RSS.
- Same place for timing as before: exact whole-piece lookup, cut state,
  BPE and IDs; excludes regex, dictionary construction and library-wide
  throughput. GCC 14.2.0, x86-64 Intel Xeon Platinum 8573C, pinned to CPU 2,
  three per-vocabulary processes and nine randomized arm-order rounds.

## Reproduce

Follow `native_competition/README.md` to prepare the earlier panels and
extract the pinned `cut_program.py`. For the new fixture and bench:

```sh
d=encoding_probes/packed_cut_state
w=$(mktemp -d)
tar -xJf encoding_probes/static_cut/local_probes.tar.xz -C "$w" cut_program.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$w" python "$d/fresh_panel.py" /path/to/cl100k /path/to/o200k "$w/data"
python "$d/derive.py" "$w/packed.cc"
g++ -std=c++20 -O3 -Wall -Wextra -Werror -DNDEBUG "$w/packed.cc" -o "$w/speed"
g++ -std=c++20 -O3 -Wall -Wextra -Werror -DCOUNT "$w/packed.cc" -o "$w/count"
for v in cl100k_base o200k_base; do
  "$w/count" "$w/data/$v.bin" 104 > "$w/$v.counts.csv"
  for s in 104 233 609; do
    "$w/speed" "$w/data/$v.bin" "$s" > "$w/$v.$s.csv"
  done
done
python "$d/summarize.py" "$w"
```

Use the same available pinned CPU across runs when reproducing timing.
The instrumented build has an additional per-state peak field, so layout
receipts distinguish release from counter builds.

## Verdict

The compact inline implementation reached 48 B in the release ABI and
preserved the exact search trace. It did not pass the general-default
gate on either vocabulary. Do not choose it for ordinary text merely
because it beats the old 72 B inline implementation.

Median paired elapsed-time reductions (positive means faster).
The three panels' full results and per-process directions are in `raw/`.

| New four modules, paired comparison | cl100k | o200k |
|---|---:|---:|
| Packed vector vs wide vector, all pieces | +0.05% | +2.84% |
| Packed inline vs packed vector, all pieces | −1.21% | −0.35% |
| Packed inline vs wide inline, all pieces | +6.02% | +6.04% |
| Packed inline vs wide vector, all pieces | +2.50% | +2.88% |
| Packed inline vs packed vector, nonlookup identifiers | +2.36% | +2.04% |
| Packed inline vs packed vector, periodic stress (same 32 cases) | +4.02% | +6.21% |

Pairwise medians are computed from paired rounds, so their percentages do
not telescope. In the primary all-piece comparison of packed inline vs
packed vector the thread CPU median reductions are −0.50% and −0.27%.
Per-process elapsed contrasts are +10.29%, −4.61%, +1.74% for cl100k and
+2.65%, −4.39%, −1.77% for o200k. The nonlookup subset is also mixed by
process. Periodic results are for the same prior synthetic workload, not
evidence of generalization to real repetitive traffic.

For the fresh modules, keeping the same 16 B entry and switching from
vector to inline drops the vector-growth counts from 44,287 to 12,322
(cl100k) and from 52,038 to 14,544 (o200k). This is about 72% fewer requests
without a stable reduction in overall elapsed time. With the queue policy
fixed, packing the records cuts requested vector capacity payload by
exactly one-third without changing growth counts or ordered tested events.
That is a repeatable storage improvement; it is not a measured memory/RSS
reduction for the whole tokenizer or a broad throughput gain.

Across all three panels, 317,976 input/vocabulary rows and 379,113 expected
token IDs per arm agree with the reference, including duplicated cases
across panels and groups. Ordered tested events agree by digest and work
counts. Release max right-trie node IDs were 241,635 and 475,390; the
packed field has 31 bits for the node ID. Layout bytes and both timing
clocks are archived separately from the counter rows.

Retain packed vector as the simpler compact baseline and the packed
small-queue as a stress-workload option, pending actual workload
qualification. Stop tuning inline capacity as an ordinary-text priority.
For an end-to-end speed claim, the next useful measurement includes regex
and tests the BPE-kernel fraction and whole-tokenizer time in matched
semantics on at least one corpus outside Python source.
