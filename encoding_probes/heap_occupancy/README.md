# Allocation and frontier-size attribution for lazy BPE cut search

Follow-up to native competition (`58fe9c7`). The earlier bounded postings
and compiled one-competitor shortcuts reduced heap operations but added
cost while discovering candidates. This probe controls the search itself:
the inline arms use the same events, rank and tie ordering, token
selection, and cold one-byte mask as the masked vector baseline.

| Arm | Cold guard | Queue |
| --- | --- | --- |
| 0 | Off | Per-cut std::vector, original heap |
| 1 | On | Same queue |
| 2 | On | One inline slot until overflowing to vector |
| 3 | On | Two inline slots until overflowing to vector |

The spill keeps the existing heap array order. Once spilled, the vector
is retained until the piece operation finishes, including after a pop to
empty. The source deliberately retains the ordinary vector state's
previous footprint; all four arms omit the unused secondary indexes for
bounded postings and singleton dispatch. No original benchmark values
are silently substituted as measurements in this experiment.

## Work and timing

Fixtures regenerate byte-identically to the native-competition
`development` and `new_modules` SHA-256 receipts. The workloads are
pretokenized, and timing includes the exact whole-piece lookup, state
initialization, and full ID output, but excludes regex, dictionary
construction, process startup, and other tokenizer implementations.
There are 169,286 panel/vocabulary/input rows and 206,167 reference IDs
per arm, including duplicate inputs.

The count build records the maximum simultaneous entries within each
opened cut, including the entries placed during initialization. It also
records vector capacity growths and the sum of resulting requested
capacity bytes. A capacity growth is one buffer-growth request in this
implementation. Neither measure is allocator CPU time, system calls,
live bytes, or peak RSS. Allocate all per-byte state records on a failed
whole-piece dictionary lookup; unopened cuts and the two sentinels
contribute to that state footprint but not to the heap occupancy
histogram.

The no-counter build measures elapsed and thread CPU time per batch,
with three separately launched runs and nine randomly ordered paired
rounds per process. Timing is pinned to CPU 2 in the tested environment.
Paired duration reduction is 100 × (1 − candidate/baseline), summarized by
the median of paired batch ratios. The three processes are repeats on
one host, not three machines; positive ratios in repeated batches are
descriptive, not confidence intervals. GCC 14.2.0, Intel Xeon Platinum
8573C, Linux x86-64.

Both builds verify complete reference IDs for all arms. The summary
also tests that the masked vector and masked inline arms have equal
numbers of opens, left/right probes, pops, tested rules, all other search
counters, heap-peak histograms, and a rolling digest of the ordered
tested events. The digest is an extra integrity check, not a proof of
output identity; full ID equality is verified independently.

## Reproduction

Follow the previous probe's fixture-generation instructions (don't
relabel changed Python/regex samples as identical fixtures). Then:

```sh
d=encoding_probes/heap_occupancy
python "$d/derive.py" /tmp/bpe_heap.cc
g++ -std=c++20 -O3 -DNDEBUG /tmp/bpe_heap.cc -o /tmp/bpe_heap_speed
g++ -std=c++20 -O3 -DCOUNT /tmp/bpe_heap.cc -o /tmp/bpe_heap_count
mkdir -p /tmp/bpe_heap_data
for v in cl100k_base o200k_base; do
  /tmp/bpe_heap_count "/path/to/panel/$v.bin" 1 > "/tmp/bpe_heap_data/$v.counts.csv"
  for s in 104 233 609; do
    /tmp/bpe_heap_speed "/path/to/panel/$v.bin" "$s" > "/tmp/bpe_heap_data/$v.$s.csv"
  done
done
python "$d/summarize.py" /tmp/bpe_heap_data
```

Use a pinned, available CPU for timing comparisons. Release CSV:
group, round, arm, elapsed ns per piece, checksum, thread CPU ns per
piece. Work column names and invariants are defined in `summarize.py`.

## Results

Positive values are paired elapsed reductions. Cold mask compares arm 1
to arm 0; inline arms compare to arm 1, not to arm 0.

| Panel | Group | Vocab | Cold mask | Inline one | Inline two |
| --- | --- | --- | ---: | ---: | ---: |
| Development | All regex pieces | cl100k | +5.15% | −1.88% | +1.21% |
| Development | All regex pieces | o200k | +1.85% | +3.29% | +0.23% |
| New modules | All regex pieces | cl100k | +6.02% | −1.03% | +2.79% |
| New modules | All regex pieces | o200k | −0.29% | −0.12% | −1.45% |
| New modules | Nonlookup identifiers | cl100k | +2.08% | +5.37% | −2.17% |
| New modules | Nonlookup identifiers | o200k | +3.60% | +2.04% | −0.65% |
| Development | Periodic stress | cl100k | +2.14% | +2.47% | +14.42% |
| Development | Periodic stress | o200k | +4.83% | +3.83% | +12.09% |
| New-module run | Same periodic stress | cl100k | +0.38% | +5.41% | +11.70% |
| New-module run | Same periodic stress | o200k | −0.90% | +3.95% | +8.21% |

On new-module all-piece inputs, cl100k cold-mask elapsed reductions across
the three processes are 8.85%, 6.02%, and 2.63%; o200k shifts are 2.07%,
−8.45%, and −0.42%. Median batch thread CPU reductions are 6.02% and 1.06%.
The cl100k two-slot reduction over the mask varies between 0.49% and 5.20%
by process. The o200k two-slot reduction is negative in all three
processes (−7.05%, −0.66%, −1.45%). Neither small buffer should become the
general default on this evidence. On periodic stress, two-slot is faster
in each of the 12 process×vocabulary×panel summaries, but both panels
share exactly the same 32 synthetic periodic cases.

### Allocation attribution

| New modules, all pieces | cl100k | o200k |
| --- | ---: | ---: |
| Whole-piece exact hits | 39,822 / 42,415 | 40,136 / 42,755 |
| Opened cuts after cold mask | 9,792 | 11,031 |
| Peak exactly one | 1,100 (11.2%) | 1,328 (12.0%) |
| Peak one or two | 4,790 (48.9%) | 4,840 (43.9%) |
| Vector growth requests, baseline queue | 25,020 | 28,494 |
| Vector growth requests, inline one | 15,228 | 17,463 |
| Vector growth requests, inline two | 6,536 | 7,760 |
| Cumulative requested vector bytes, baseline queue | 1,451,520 | 1,650,072 |
| Cumulative requested vector bytes, inline two | 799,296 | 919,584 |
| Extra logical state bytes, inline two | 577,104 | 551,904 |

The one-slot design saves the first vector allocation even for a cut
that later spills, hence about 39% fewer requests despite only 11–12%
of heaps fitting for their entire lifetime. Two slots reduce growth
requests by 72.8–73.9%. On this ABI an event is 24 bytes and the vector,
one-slot, and two-slot state footprints are 48, 48, and 72 bytes. The
extra 24 bytes apply also to unopened cuts on nonlookup pieces. These
figures do not prove that larger records caused a particular slowdown:
branching, field accesses, vector growth, and data layout change
together. Ordinary inputs with roughly 94% exact lookup hits by count
also leave limited overall scope; hit count is not time share.

The earlier posting experiment and this one locate different costs.
Posting lookup saved search operations but lost time in its added
discovery path. Inline storage holds the discovery and test trace fixed,
cuts allocation growths, and helps substantially only in the repeated
stress family. An informative next comparison is a **48-byte layout with
two slots** or allocating inline frontier storage only for opened cuts.
Pair it with the masked vector and the current 72-byte inline arm. Require
same independently generated reference IDs, same work counters, and a gain on
both vocabularies in a new real-text panel; periodic cases must be shown
separately. Do not interpret this probe as end-to-end tokenizer speed
or superiority to a native library.
