# Failure proof reuse results

[Actions run 48737388792](https://github.com/MKLEE222/NLP/actions/runs/48737388792) succeeded on both runners. Benchmark `e93f0e78616eb12169befaaa9f7f9f48ef35126d`. Eight FLORES English documents with both vocabularies; runners repeat the same texts. Counter checks covered the exact sequence of accepted blocks across reconstructed factorial arms, scalar transitions, native pattern and raw endpoint, and complete owned IDs. The frozen C path matched the reconstructed baseline counters on scalar steps, attempts and number of successful blocks. Timing uses independent uninstrumented execution with the same backtracking kernel.

The frozen C trace had 4,533 overlapping probes per vocabulary, all with a logical table lookup. This is about 14.5% of its probes and 15.4% of lookups. Table-first reuse skipped all 4,533 and reduced classifications by 10,419 per vocabulary. Class-first cut logical lookups from 29,370 to 6,870 (cl100k) and 29,343 to 6,871 (o200k), at the cost of more byte classification. Adding failure reuse to class-first skipped 4,607 probes per vocabulary and reduced classifications without further reducing logical lookups.

| Full-output arm | Paired gap vs scalar A, ns per document |
| --- | ---: |
| Frozen C | +976 to +1,467 |
| Table-first with reuse | +1,182 to +1,827 |
| Class-first without reuse | +117 to +406 |
| Class-first with reuse | +1,073 to +1,811 |

Ranges span both runners and vocabularies. Adding reuse in the same source layout raised the paired time gap by +1,860 to +1,963 ns for table-first, and +1,155 to +1,392 ns for class-first. Class-first narrowed the gap against frozen C, but was slower than the equivalent fresh table-first implementation in the common source layout. That fresh implementation itself beat frozen C by 1.59–1.86 us per document in paired medians. Do not assign the frozen C comparison entirely to probe ordering. Logical lookup counts do not measure cache misses, and this experiment does not isolate the implementation-level cause of the slowdown.

Counter columns: scalar steps, successful blocks, probes, classifications, logical loads, no eligible byte class, no table row, mixed class, covered probes, covered loads, skipped probes. Timing columns are six arm medians, four paired gaps relative to A, common-source baseline minus frozen C, table-first reuse minus common-source baseline, class-first minus common-source baseline, class-first reuse minus class-first, and paired reuse interaction.

```text
FAIL_SUM cl100k_base 0 27342 3960 31263 58333 29370 1893 16197 9213 4533 4533 0
FAIL_SUM cl100k_base 1 27342 3960 26730 47914 24837 1893 16113 4764 0 0 4533
FAIL_SUM cl100k_base 2 27342 3960 31263 83365 6870 1893 2910 22500 4607 0 0
FAIL_SUM cl100k_base 3 27342 3960 26656 72660 6870 1893 2910 17893 0 0 4607
FAIL_PAIRED cl100k_base 36858.0 38287.0 38604.5 37132.0 38574.5 36811.0 1427.0 1760.0 355.0 1465.0 -1741.5 1955.5 614.5 1171.0 -889.5
FAIL_SUM o200k_base 0 27284 3960 31205 58275 29343 1862 16170 9213 4533 4533 0
FAIL_SUM o200k_base 1 27284 3960 26672 47856 24810 1862 16086 4764 0 0 4533
FAIL_SUM o200k_base 2 27284 3960 31205 83283 6871 1862 2911 22472 4607 0 0
FAIL_SUM o200k_base 3 27284 3960 26598 72578 6871 1862 2911 17865 0 0 4607
FAIL_PAIRED o200k_base 37882.5 38801.5 39229.5 37832.0 39039.0 37164.0 1259.0 1182.0 117.0 1072.5 -1856.0 1859.5 707.0 1154.5 -782.0
FAIL_SUM cl100k_base 0 27342 3960 31263 58333 29370 1893 16197 9213 4533 4533 0
FAIL_SUM cl100k_base 1 27342 3960 26730 47914 24837 1893 16113 4764 0 0 4533
FAIL_SUM cl100k_base 2 27342 3960 31263 83365 6870 1893 2910 22500 4607 0 0
FAIL_SUM cl100k_base 3 27342 3960 26656 72660 6870 1893 2910 17893 0 0 4607
FAIL_PAIRED cl100k_base 36582.5 37992.5 38494.0 37128.0 38513.5 36429.5 1466.5 1826.5 405.5 1811.0 -1651.5 1909.5 633.0 1392.0 -522.5
FAIL_SUM o200k_base 0 27284 3960 31205 58275 29343 1862 16170 9213 4533 4533 0
FAIL_SUM o200k_base 1 27284 3960 26672 47856 24810 1862 16086 4764 0 0 4533
FAIL_SUM o200k_base 2 27284 3960 31205 83283 6871 1862 2911 22472 4607 0 0
FAIL_SUM o200k_base 3 27284 3960 26598 72578 6871 1862 2911 17865 0 0 4607
FAIL_PAIRED o200k_base 37988.5 38888.5 39246.0 37786.0 39305.0 37300.0 975.5 1454.0 161.5 1284.5 -1586.0 1963.0 648.0 1366.5 -734.5
```
