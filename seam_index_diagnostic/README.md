# Known-seam byte-cut index experiment

This diagnostic uses the public trace sample and verified binary fixture from [ordinary_edit_delivery](../ordinary_edit_delivery/README.md). It does not use or reproduce the earlier C++ splice patch. It tests whether changing the suffix cut update loop can reduce the cost of returning both an owned ID array and an owned byte-cut array, with the seam supplied to both arms. The two indexed arms use the same inputs, output sizes, capacity reservation, old prefix copy and oracle middle. They differ only in the suffix cut update: add and append versus bulk copy and translate in place. The ID-only arm has a smaller interface and is a reference only.

The oracle cut at index i is the cumulative byte length of the first i+1 IDs in a full tiktoken encoding. Each arm returns the full new ID array, which is checked against tiktoken before each timed process. Both indexed arms also check the full cut array. This is a synthetic update kernel exercised on real edit inputs, with known splice ranges and precomputed local outputs, and excludes seam discovery, BPE encoding, real index construction/repair, edits in a persistent session, and renderer work.

Use the linked preparation script to first generate the fixture. On the reported sample its SHA-256 was `5b1bcf8bd81aec4b831fbed15dd9962bf3bf6f544574df2e31082cbcab5cd8fd`. The public traces use commit `762fa6c51605c88a05ebe5c4b9d4540caca30b97`. Set the package to tiktoken 0.12.0.

```sh
python seam_index_diagnostic/cut_lengths.py /tmp/bpe-cut-lengths
g++ -std=c++20 -O3 -Wall -Wextra seam_index_diagnostic/index_delivery.cc -o /tmp/bpe-index
for seed in 1 2 3; do
    /tmp/bpe-index /tmp/bpe-delivery.bin /tmp/bpe-cut-lengths "$seed" > "seed-$seed.csv"
done
```

CSV fields: vocabulary index (0 cl100k, 1 o200k), within-process round (0–8), arm (0 ID-only, 1 append, 2 copy then translate), ns/edit, ID checksum, cut checksum. There is one CSV per seed. Each round runs 20 passes of 512 fixed inputs per vocabulary and arm, with randomized arm and edit order; the arms in the same round see the same shuffled input order. The timed loop holds 16 recent outputs alive and samples checksums. Process runs are sequential on one machine. Summaries use median of per-round batch averages, not edit latency quantiles. The relative result is the median of `1 - time[2]/time[1]` over pairs with the same process, round and vocabulary.

| Vocabulary | ID only, µs | Append, µs | Copy then translate, µs | Median paired duration reduction | Positive pairs |
|---|---:|---:|---:|---:|---:|
| cl100k | 2.963 | 9.031 | 7.501 | 19.35% | 26/27 |
| o200k | 2.947 | 9.009 | 7.436 | 15.01% | 26/27 |

Compiler: GCC 14.2.0 on Intel Xeon Platinum 8573C. The same two production vocabularies and same 512 edit instances are used in all arms. These are local index-kernel measurements and must not be compared directly with the earlier full-splice timings.
