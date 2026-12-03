# V8 native edit ablation

Base implementation: V7 at b5e7c6bef5046e5bed0ebbb2ca5f9374a8ae8b17. The two project panels are reused for mechanism diagnosis. The public source histories, regexes, and vocabularies are pinned by V6/V7. Experiments use cl100k_base and o200k_base ordinary encoding with known Python character edit positions and valid Unicode. Timed work includes initial indexing, every edit, and independent complete ID-list output. One job runs each panel in both vocabularies. Three jobs use randomized method order and five rounds per cell. Stress edits are identical in both panels and run once per vocabulary.

| Mode | Computation |
|---|---|
| full | Whole document, same Rust regex/BPE and bounded per-document long-piece cache, fresh output with no index |
| split1024 / split64 | Same Rust split implementation, two checkpoint spacings |
| scan64 | Same spacing as split64, fused checkpoint construction |
| scan1 | Keep all eligible guards, otherwise use scan64's path |
| no_cache64 | scan64 with the existing long-piece cache disabled |
| cert64 | Same outer index as scan64, nearest surviving reset in each unchanged flank, retain exterior old token IDs |

The Python delivery wrapper and native BPE kernel are shared across the arms. The full control can return its newly encoded list directly. Density, construction mode, and the cache each have a matched comparison. Speedups across these comparisons are not additive. This panel does not estimate the contribution of Rust as a language separately from data layout and execution strategy.

## Local repair argument

Assume the reset property already required by V7 for the pinned pretokenizers. Inside the old coarse window write the edit as L · d · R replaced by L · u · R. A cut strictly within L or R keeps the two characters of its witness under replacement. The outer window boundaries remain certified by V7. Take the rightmost eligible cut inside L and the leftmost eligible cut inside R, using the outer endpoints when the respective internal witness is absent. The two exterior strings lie between valid resets and are unchanged. Their emitted IDs can be copied directly from the previously checked list. Token byte lengths map those cuts to ID offsets even when intermediate tokens split UTF-8 code points. Encoding the middle and concatenating the preserved exterior IDs reconstructs the whole window. Reindexing uses the original sparse spacing; its complete state is checked against scan64 on every edit. Within this fixed vocabulary of surviving two-character reset witnesses these choices minimize the single contiguous middle span. This statement neither minimizes work across all exact algorithms nor characterizes BPE's globally minimal changed region.

## Decision and counters

Before execution, cert64 must beat the fastest other native arm by at least 1.10× on each code/prose cell and retain at least 0.95× speed on every reflow/stress cell. Gate is evaluated per job. For a common default require all three jobs to pass. Report per-job times, actual encoded middle bytes versus the same outer window, and frequency of a strictly smaller certified middle. Byte counts are inflow to local encoding before memoization. Only timed whole sessions determine promotion. Output equality, caller mutation, prior output stability and matching sparse indexes are checked outside timing; each timed emission is also checked against the original tokenizer.
