# Ordinary edits: same-output delivery controls

In the reported ordinary-edit result, the bilateral splice reduced merge-loop input sharply but reduced total latency by 7%. This separate experiment asks how much the complete, independently owned ID array costs to deliver when the correct splice is already known. It uses a newly drawn sample from the same eight public traces and does not instrument the reported C++ implementation.

The sample is 64 single-code-point insertions/deletions per trace. tiktoken 0.12.0 supplies the full before and after tokenizations under both vocabularies (ordinary text, including the tokenizer's normal pretokenization). The oracle splice limits the unchanged flanks to the unedited byte spans and requires exact ID matches. Its oracle construction is untimed.

| Delivery arm | cl100k, µs/edit | o200k, µs/edit |
|---|---:|---:|
| One contiguous copy from an oracle array | 3.462 | 3.244 |
| Fresh array from certified old prefix, changed IDs and old suffix | 3.367 | 3.340 |
| Same splice after value-initializing the output | 3.683 | 3.712 |
| First compare old vs. oracle IDs to find matching flanks, then splice | 6.442 | 6.130 |

Each timed arm returns a fresh ordinary C++ vector with the entire answer. The timed loop also includes checksum sampling and keeping the last 16 outputs alive in a ring. Median over 27 batch rounds, nine each in three successive processes, on one Intel Xeon Platinum 8573C environment. All 4,096 per-process preflight arrays (27,711,340 IDs) agree with the oracle. Repeated rounds are not independent traces. Per-process results vary; the known splice does not consistently beat the one-copy reference. Its middle is a median of 1 ID under either vocabulary, while the full answers are medians of 4,422.5 and 4,309.5 IDs.

This is a materialization reference, not a lower bound or an estimate of the original experiment's cost shares. The final arm measures an answer-informed linear ID equality scan, not the paper's seam finder. Benchmarking the actual seam finder needs the original implementation and matching edits. This standalone test excludes BPE, production seam discovery, index repair, session state and display. Its absolute latencies should not be compared directly with the earlier experiment.

To reproduce on little-endian Linux:

```sh
git clone https://github.com/josephg/editing-traces.git /tmp/bpe-editing-traces
git -C /tmp/bpe-editing-traces checkout 762fa6c51605c88a05ebe5c4b9d4540caca30b97
python -m pip install tiktoken==0.12.0
python ordinary_edit_delivery/prepare.py /tmp/bpe-editing-traces/sequential_traces /tmp/bpe-delivery.bin
g++ -std=c++20 -O3 -Wall -Wextra ordinary_edit_delivery/delivery.cc -o /tmp/bpe-delivery
for seed in 1 2 3; do /tmp/bpe-delivery /tmp/bpe-delivery.bin "$seed" > "/tmp/bpe-delivery-${seed}.csv"; done
```

Raw round timings and per-process medians are in [results.json](results.json). CSV columns are vocabulary index, round, arm index, nanoseconds per edit, and checksum.
