# Root recovery under different frontends · 2026-12-12

[Source](https://github.com/MKLEE222/NLP/commit/87bf2611e5b8572f12617c2b54ef38d853341f3c) · [Run and artifacts](https://github.com/MKLEE222/NLP/actions/runs/48944573581) · [Arm definitions and totals](../ROOT_DENSITY_RESULTS.md)

Internal retrospective development analysis. Download both original result ZIPs and run `python3 analysis/interaction.py 401.zip 973.zip`. SHA-256 of the downloaded archives:

- 401 · Intel Xeon 6975P-C · artifact 16604565818 · `927be5f840413ced3526f84c83142a43aaca4cc4ff3456f76f1669a51e2158e3`
- 973 · AMD EPYC 7763 · artifact 16604302612 · `c868c4a45bfb7726c5c6f84f9d221fd93c973a63b0c9d433b302640522c16535`

For every document and round, compute time saved by Root3 under fixed scalar Moore (S) and fixed UTF-8 adaptive Moore (A). Interaction is A − S. Separately measure Density-A1 minus Density-Root3 (D) and Density-Root2 minus Density-Root3 (E). Positive values indicate larger savings. Compute each contrast before taking the median across nine rounds, then across eight documents. Values below in ns/document. Full ID output, warm requests. Each CPU has one runner, so platform and job effects are confounded.

| CPU | Vocab | Language | S | A | A − S | D | E |
|---|---|---|---:|---:|---:|---:|---:|
| AMD | cl100k_base | arb_Arab | 1238.5 | 4126.5 | 3536.0 | 1426.0 | -200.5 |
| AMD | cl100k_base | eng_Latn | -1190.5 | 470.0 | 1310.5 | -546.0 | -798.5 |
| AMD | cl100k_base | jpn_Jpan | 384.5 | 1515.0 | 1198.5 | 1271.0 | 767.0 |
| AMD | cl100k_base | zho_Hans | 105.5 | 2057.0 | 1923.5 | 2254.0 | 752.5 |
| AMD | o200k_base | arb_Arab | 541.0 | 5127.5 | 5227.0 | 1116.0 | -94.0 |
| AMD | o200k_base | eng_Latn | -772.0 | -555.5 | 153.0 | -1200.0 | -1168.5 |
| AMD | o200k_base | jpn_Jpan | 303.0 | 1945.5 | 1428.0 | 1524.0 | 727.0 |
| AMD | o200k_base | zho_Hans | 244.5 | 2179.5 | 1929.0 | 2160.0 | 476.0 |
| Intel | cl100k_base | arb_Arab | 5144.5 | 3099.0 | -2613.0 | 4622.0 | -228.0 |
| Intel | cl100k_base | eng_Latn | 703.0 | 1473.0 | 403.5 | 725.5 | 376.0 |
| Intel | cl100k_base | jpn_Jpan | 1256.5 | 1274.5 | 30.5 | 1174.0 | 470.5 |
| Intel | cl100k_base | zho_Hans | 830.5 | 1258.5 | 545.5 | 1338.5 | 351.0 |
| Intel | o200k_base | arb_Arab | 1660.0 | 2648.0 | 1007.5 | 1303.5 | -1956.5 |
| Intel | o200k_base | eng_Latn | 700.0 | 1237.5 | 566.0 | 770.0 | 528.5 |
| Intel | o200k_base | jpn_Jpan | 1292.0 | 1122.0 | -91.5 | 1104.5 | 452.5 |
| Intel | o200k_base | zho_Hans | 552.0 | 1163.0 | 604.0 | 1133.5 | 448.0 |

D and E are positive in all eight Chinese and Japanese strata. A − S changes sign for Japanese on Intel across vocabularies. English D changes sign across jobs for both vocabularies. On Arabic E is negative in all four strata. This supports a conditional incremental benefit. A universal interaction or hardware cause would require additional evidence.

## Sufficient-state argument for the fixed-root operator

Let a nonempty pretokenized byte string enter the pinned deterministic sentinel solver with root AC state and a virtual forest root at index zero. After byte i the live prefix record is (i, q_i, h_0, …, h_i). The next transition reads the next byte, AC state, immutable model tables and already written history, using the same sentinel rule for invalid offsets. Emission follows stored nodes backwards after the last byte. Assume the same vocabulary, forest, ranks, search and tie-breaking semantics throughout.

For k=2, the table follows the two AC edges and stores the same longest nodes as the first two assignments of the reference. For k=3 the UTF-8 payload index uniquely specifies the three bytes under the valid complete-piece precondition. The third entry takes the next AC edge. For skip length at most two, the only in-range predecessor offsets are 1 and 2, yielding h₂ and h₁. All other offsets yield the virtual root. It applies the same verify/search as the reference. Longer skips at this position use the reference prefix-covering shortcut. Thus all live fields at k agree. Induction on the unread suffix gives identical future nodes and final output. Split stores h₁,h₂ in the pair table and q₃,h₃ in the triple table, preserving the tuple componentwise. This proves substitution relative to the pinned kernel. Reference BPE correctness, pretokenization and cache correctness are separate obligations.

Only eligible misses of length at least four enter this path. For each seeded invocation k online AC advances are replaced by one seed record read (two for split triples), index arithmetic and k history writes. The writes also exist in the reference. Remaining suffix and backward traversal retain their original bounds. Extra full-table payload is 65536 × (12 + 16) bytes per vocabulary, split 65536 × (12 + 8). Build requires 65536 pair steps and 65536 triple steps plus third-position verification/search when applicable. Both representations are resident in this experiment. No reduced worst-case asymptotic claim.
