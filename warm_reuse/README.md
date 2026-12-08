# Warm ordinary-edit reuse diagnostic

This measures headroom above coordinate-aware bilateral repair. It does not
implement an online certificate or rank this Python harness against a native
production tokenizer.

- **Input:** all sequential character patches for each recorded transaction. A
  provenance map, derived from those patches, yields disjoint unchanged byte
  spans. Both arms get the same map, including interior islands. The timer
  starts at the new snapshot plus the already supplied edit map. It excludes
  editor replay, UTF-8 coordinate conversion, first-request setup and oracle construction.
- **Shared work:** same full-document ordinary regex partitioner and pinned
  native tiktoken raw encoder, reuse of complete unchanged pretokens, explicit
  rebuild of the pretoken/token indexes, and a fresh full ID list.
- **Coordinate-aware baseline:** for each other pretoken, take all whole old
  tokens with byte provenance. Group contiguous runs within an old pretoken,
  encode the gaps, and compose by bilateral re-tokenization with matching outer
  tokens (Berglund and van der Merwe, 2023, Algorithm 1). This already reuses
  separate unedited islands rather than re-encoding their convex hull.
- **Known reuse arm:** use full ordinary gold **offline** to keep only old token
  runs that survive at exactly the mapped positions in the new canonical
  output. Encode the remaining gaps with the same raw kernel. No gold IDs for
  the gaps are supplied. Existing whole-pretoken reuse is shared. Independent
  full encoding checks all IDs, cumulative byte positions, and piece indices
  on every sampled request, prior to measurement and after every timed call.
- **Work counters:** summed raw bytes include repeated reads after expansion;
  unique certified bytes touched count the union of baseline raw-read
  intervals intersected with the oracle-reusable old token runs. A difference
  in summed bytes can additionally come from avoiding multiple reads of dirty
  bytes. This distinction matters for judging impact.
- **Panel:** eight traces at the pinned editing-traces revision. Natural cohort:
  three consecutive 12-transaction windows (at 1/4, 1/2, 3/4 of each trace).
  A separate seeded enriched cohort takes up to eight real transactions per
  trace with multiple disjoint changed spans; each has a warm index at its
  initial snapshot but is replayed as a standalone transaction. Enriched
  metrics are not prevalence estimates. All full traces are replayed to check
  final text. Additional Unicode and multi-patch regressions include the
  recorded o200k Rule B false cut at a猫|亚洲AVx.
- **Timing:** six paired passes per case, alternating first arm. Each arm's
  state persists through the natural session. The payload stores phase times
  for regex, repair including matching/copying the complete pretokens, index
  update, and fresh ID list delivery. Comparisons inside this common harness
  do not estimate production-native end-to-end performance. A supplementary
  isolated replay feeds the counted raw byte slices to the same binding while
  excluding all surrounding work; it is a kernel-call cost attribution, not
  an independent result about editable tokenizer latency.

## Reproduce

Python 3.12, tiktoken 0.12.0, regex 2026.12.6. Trace source is
https://github.com/josephg/editing-traces/tree/762fa6c51605c88a05ebe5c4b9d4540caca30b97/sequential_traces .
Run from repository root, with TRACE_DIR pointing to those eight original
compressed files:

    python3 -m pip install tiktoken==0.12.0 regex==2026.12.6
    python3 warm_reuse/probe.py "$TRACE_DIR" /tmp/warm-reuse.json --window 12 --multi 8 --rounds 6
    python3 warm_reuse/kernel_replay.py "$TRACE_DIR" /tmp/warm-reuse.json /tmp/warm-kernel.json

Unchanged-block witnesses, all edit coordinates and exact outputs are separate
from timing. Do not substitute this receipt for a comparison with native
rust-gems, maintained local regex state or patch-only ID delivery.

## 2026-12-08 receipt

Local run: Python 3.12.16 on Intel Xeon Platinum 8573C. Across eight
traces: 288 natural transactions and 40 real dispersed transactions selected
for the separate enriched cohort. Two vocabularies yield 656
vocabulary–transaction cases. The reference outputs contain 4,566,381 IDs
counting each case once; both arms checked them on all six timed passes and
the work-count pass (9,184 checked requests). A further 166 regression cases
passed per vocabulary.

| Cohort / vocab | Raw calls, base → oracle | Raw bytes with repeats, base → oracle | Unique reusable bytes touched | Cases with such bytes | Full-request P95, base → oracle (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Natural / cl100k | 656 → 417 | 1,893 → 1,438 | 124 | 32/288 | 40.79 → 41.31 |
| Natural / o200k | 652 → 422 | 1,881 → 1,509 | 74 | 19/288 | 42.32 → 43.43 |
| Multi / cl100k | 446 → 374 | 1,491 → 1,375 | 21 | 6/40 | 24.01 → 22.28 |
| Multi / o200k | 455 → 375 | 1,525 → 1,381 | 29 | 7/40 | 22.50 → 22.25 |

Across natural requests the arms differ by about 1.6 / 1.3 total raw bytes
per transaction on average, but the old reusable data actually touched
accounts for only 0.43 / 0.26 unique bytes. For the enriched cohort that is
0.53 / 0.73 unique bytes; the single-case maximum over both workloads is
eight. This does not support the hypothesis that the baseline routinely
re-encodes large unchanged islands. It already avoids them. Most of the
gap is small boundary calls, including repeated visits to modified data.
In this harness regex plus index traversal and materialization dominate;
the natural P50 moved in opposite directions for the two vocabularies and
P95 did not improve for either. No latency win is established.

The result is limited to these pinned workloads, this baseline and the
targeted same-position reuse oracle. It does not bound different workloads,
genuinely local native regex, or a different output contract. Do not promote
a more expensive persistent certificate on these results alone. A rational
next test would deliberately identify a naturally occurring workload with
large dirty pretokens and surviving interior islands, then first see if the
same strong baseline leaves material work in that cohort.

[Summary](summary.json) · [per-case receipts](results.json.gz)

Isolated raw-replay receipt ([kernel.json](kernel.json)): on the natural
cohort the baseline took 0.344 / 0.317 µs per request in the raw-call
sequence, with paired savings of 0.128 / 0.097 µs. On enriched requests
the paired savings were 0.321 / 0.203 µs. These are eleven paired batches
of 120 repetitions, in cl100k / o200k order; native calls via the Python
binding, with input slices staged in memory. They do not include index
update, no-op checks, or ID delivery. This puts the relatively large
proportional drop in raw calls in absolute terms.
