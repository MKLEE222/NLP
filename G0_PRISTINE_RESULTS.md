# G0 · Pristine dependency replay and final-output state

[Native run](https://github.com/MKLEE222/NLP/actions/runs/48947024411) · [benchmark source](https://github.com/MKLEE222/NLP/commit/aa04df62a65c25c8aa425f7a3418515bc166e532) · [prior development run](https://github.com/MKLEE222/NLP/actions/runs/48945744081) · [first build failure](https://github.com/MKLEE222/NLP/actions/runs/48946899735) (argument order corrected before timing).

## Contract

The build copies ModelTC/mtc-inc-bpe 6fcbe980ebb77c0e840169eefe9a368fae547bab (0.9.2) before applying extensions. Cargo links the unmodified upstream crate and a renamed research crate into one release binary. The original file manifest was verified after compilation (manifest SHA-256 a3c354cefe490cfd4ec12e7a7ef7468f8c6746eb581f465e33ca5728d0e10f07). The pristine model is initialized separately from the same rank conversion. This checks source isolation within a shared binary. It does not measure a standalone binary or cold memory.

| Path | Piece handling | Residual solver | Output |
|---|---|---|---|
| pristine_tokenize | rust-gems split | public tokenize per piece | reverse public chain per piece |
| official_flat | conventional whole-piece lookup and flat cache | reused public feed in extended crate | public chain |
| official_matched | shared density, short solvers, arena and memo | reused public feed in extended crate | public chain |
| pristine_matched | same matched wrapper | reused public feed in untouched crate | public chain |
| density_a1 | same matched wrapper | sentinel forest recurrence | node traversal |
| density_root3 | same matched wrapper | seeded sentinel recurrence | node traversal |

All timed arms checked against full ordinary tiktoken IDs. Warm requests include classification and independent output. Calibration used 24 known documents. The matched extended variant remained fastest among official-family controls at each calibration point. Retain both matched paths. For transfer, 32 previously used FLORES windows × two vocabularies × two jobs. No new text. Per row take median of nine paired time ratios per document then geometric mean over 32 documents, equal group counts. Each architecture has one job. No independent intervals.

| Job | Vocabulary | pristine_matched / A1 | pristine_matched / Root3 | official_matched / Root3 | A1 / Root3 | Root3 wins vs A1 |
|---|---|---:|---:|---:|---:|---:|
| 973 AMD EPYC 9V45 | cl100k | 1.2568 | 1.2772 | 1.2839 | 1.0178 | 20/32 |
| 973 AMD EPYC 9V45 | o200k | 1.1728 | 1.2103 | 1.1706 | 1.0318 | 31/32 |
| 401 Intel Xeon 6975P-C | cl100k | 1.2954 | 1.3194 | 1.3083 | 1.0210 | 28/32 |
| 401 Intel Xeon 6975P-C | o200k | 1.2107 | 1.2164 | 1.1933 | 1.0062 | 23/32 |

Both A1 and Root3 beat both matched controls in all 128 paired cells. Root3 beat A1 in 102/128. Median A1 / Root3 falls to 0.9423 on AMD cl100k Japanese and 0.9458 on Intel o200k Arabic. Treat the extra seed gain as conditional. The original run's 118/128 and 128/128 counts were separately reproduced from both original artifacts. Job IDs do not identify CPUs across runs. Comparisons across runs mix machine and binary changes. Each reported ratio is computed directly.

## A narrower sufficient-state result for final output

[Upstream feed and chain](https://github.com/ModelTC/mtc-inc-bpe/blob/6fcbe980ebb77c0e840169eefe9a368fae547bab/src/inc_bpe.rs) · [Sentinel loop](https://github.com/MKLEE222/NLP/blob/aa04df62a65c25c8aa425f7a3418515bc166e532/quotient_regime/kernel_fast.inc.rs) · [Root initialization](https://github.com/MKLEE222/NLP/blob/711e77641f24f91ff01c00ac5f1501a941237f98/analysis/ROOT_INTERACTION.md)

**Proposition (record elimination).** Fix the normalized dictionary and an independent piece starting at the root. Suppose every input symbol follows the upstream canonical branch, and retain the original transition, verification, fallback search and predecessor semantics. Let F[i] be the selected forest node after i symbols. For the final ordered ID array, the separate per-prefix array of (representative, skip length) records can be omitted.

**Proof.** At length zero both histories are empty. At length i the upstream computation uses the AC state and current token, earlier forest IDs and the length of the token array. Its length equals i by one push per feed. Replace that length read by i. The transition, verification and fallback therefore select the same next forest node. The canonical branch appends exactly the pair stored in that node. This proves by induction that for every i > 0 the omitted record equals (repr(F[i]), skip(F[i])). Starting at the piece length, each backward step recovers that same record and subtracts the same positive skip length. Both traversals visit the same positions and reverse the same IDs. The noncanonical branch stores the input ID with a virtual node, so the proof excludes that branch. It also excludes observations requiring the original borrowed record slice.

For n symbols and m final IDs this removes n logical token-record appends and substitutes m node decodes during output. F still has n entries. This is a storage and work trade, with no asymptotic improvement claimed. Upstream already supplies the forest and chaining semantics. This proposition isolates a sufficient representation for the chosen contract. Actual CPU stores, allocator costs and the time share attributable to record elimination need separate measurement.

The proof assumes identical transition choices. Byte lookup specialization, the first-two shortcut, short-piece handling, cache validity and pretokenizer equivalence have separate proof obligations. Root3 resumes the sentinel recurrence from a precomputed history. The matched timing changes all residual-kernel differences together. Density-A1 versus Density-Root3 is the closer control for the additional seed effect.


## Recompute

Run `python3 analysis/g0_replay.py path/to/401.zip path/to/973.zip` separately for each run. The script prints SHA-256, CPU, calibration medians aggregated geometrically, then each control's win count for the denominator, geometric speedup and group medians. Default denominator is density_root3. Current artifacts 16604664634 (401) and 16604624764 (973). Prior artifacts 16604164572 (401) and 16605080173 (973). Retain the original ZIPs before expiration.

```text
d868aa4911f8895e4a400a087366c38e1a23a7496b161ee7d9ea131012ccd4be
973/cpu.txt model name	: AMD EPYC 9V45 96-Core Processor
3fab92eac2483e13ae84cf654323e4318b1f4b44058c3032ab882d31ed0c79a3
401/cpu.txt model name	: Intel(R) Xeon(R) 6975P-C
```
