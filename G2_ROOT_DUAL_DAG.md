# G2 · Root3 × history and the residual dependency closure

[Protocol](https://github.com/MKLEE222/NLP/blob/46f289212bc034e6bb137efd813a7c99ef8f78a5/dag/PROTOCOL.md) · [Run](https://github.com/MKLEE222/NLP/actions/runs/48950816826) · [Replay](analysis/root_dual_replay.py)

Development only. Both jobs Intel Xeon Platinum 8573C, same texts, not independent architectures. All four jobs succeeded. Earlier automated report used history/paired.py; use the raw per-job ZIPs for the new arms. Calibration excluded. The old confirmation panel is development data. No G3 opening.

## 1. Decision

A = density_a1, B = a1_dual, C = density_root3, D = root_dual, O = official_matched (extended crate, not pristine). Warm complete ordinary IDs. Selected by the **predeclared** comparison: D beats B and C in all four transfer group means. Retain D as candidate; no production change. Across 128 paired cells D wins 97 vs B, 85 vs C and 126 vs O. O/B wins for B: 128. No universal dominance or proof of synergy. Same group direction vs B and C on all three supporting panels. No attribution of O/D to either factor alone.

| Transfer job / vocabulary | B/D | C/D | O/D | interaction ns |
|---|---:|---:|---:|---:|
|401 cl100k_base|1.0099(22)|1.0037(20)|1.2856(31)|-125.0|
|973 cl100k_base|1.0286(24)|1.0051(20)|1.3164(32)|1.0|
|401 o200k_base|1.0051(23)|1.0086(21)|1.1775(31)|-579.0|
|973 o200k_base|1.0199(28)|1.0153(24)|1.1999(32)|-139.0|

Cells: geometric mean of document medians of nine paired round ratios (equivalent to exponentiating mean median log ratios), strict document wins in parentheses. Interaction = (B−D)−(A−C) ns, median per document then panel median. Positive means Root saves more time with dual. Sign changes; 1 ns is negligible.

## 2. Forest closure

Start from the final position and follow skips to zero, excluding zero. Add each visited selection's actual verify/search predecessor reads recursively. The descending pass is exact for this recorded graph since every edge points strictly backward. Repeated reads count for traffic, once for closure. Root seeds share one source: exclude their positions from both online numerator and denominator. Prefix forest and ordered ID assertions are in [trace.rs](dag/trace.rs); both jobs' ordered DAG records match by digest.

|Transfer|residual positions|output hops|closure|outside|Root online outside / online|
|---|---:|---:|---:|---:|---:|
|cl100k|115037|44503|94551|20486|9117 / 101058 (9.02%)|
|o200k|100778|25015|67137|33641|24519 / 90159 (27.20%)|

These are not skip rates for an implemented solver. A dual writer consumes all positions. Even with perfect demand information, skipping a forest choice does not remove the AC scan. Test the cost of discovering demand against D before designing more tables. The mechanism prediction is larger residual opportunity on o200k, not guaranteed faster execution.

## 3. Unit graph and audit tables

0 official, 1 A1, 2 Root3. Per piece: S one atomic seed when present, A one chained AC step per unseeded byte, F one forest selection with incoming AC and observed read edges, M one optional parallel record per position, O one ordered reverse-chain hop consuming the corresponding record or F. Searches folded into F. Forest-only drops A/M/O, keeps S as initial availability. Ties prefer AC then first read; O prefers preceding hop; forest maximum prefers earliest position. No program-order edges beyond these dependencies. W and D summed over pieces; peak below is sum of per-piece earliest-level peak widths, divide by pieces for mean. A/F/S/M/O counts in graph rows are critical-path composition. W/D below uses summed W and D. No instruction, PMU or time interpretation.

|panel|mode|W|D|W/D|mean peak|
|---|---|---:|---:|---:|---:|
|confirmation.cl100k_base.log|0dual|325606|147452|2.21|3.00|
|confirmation.cl100k_base.log|0forest|97276|29065|3.35|6.04|
|confirmation.cl100k_base.log|1single|228330|139253|1.64|2.00|
|confirmation.cl100k_base.log|1dual|325606|147452|2.21|3.00|
|confirmation.cl100k_base.log|1forest|97276|29065|3.35|6.04|
|confirmation.cl100k_base.log|2single|202077|130226|1.55|2.00|
|confirmation.cl100k_base.log|2dual|299353|138425|2.16|3.10|
|confirmation.cl100k_base.log|2forest|88249|35999|2.45|4.32|
|confirmation.o200k_base.log|0dual|277781|122047|2.28|3.00|
|confirmation.o200k_base.log|0forest|84931|26637|3.19|6.00|
|confirmation.o200k_base.log|1single|192850|114983|1.68|2.00|
|confirmation.o200k_base.log|1dual|277781|122047|2.28|3.00|
|confirmation.o200k_base.log|1forest|84931|26637|3.19|6.00|
|confirmation.o200k_base.log|2single|170042|107111|1.59|2.00|
|confirmation.o200k_base.log|2dual|254973|114175|2.23|3.11|
|confirmation.o200k_base.log|2forest|77059|32729|2.35|4.24|
|gutenberg.cl100k_base.log|0dual|21804|10158|2.15|3.00|
|gutenberg.cl100k_base.log|0forest|6646|3193|2.08|4.03|
|gutenberg.cl100k_base.log|1single|15158|9335|1.62|2.00|
|gutenberg.cl100k_base.log|1dual|21804|10158|2.15|3.00|
|gutenberg.cl100k_base.log|1forest|6646|3193|2.08|4.03|
|gutenberg.cl100k_base.log|2single|12689|8512|1.49|2.00|
|gutenberg.cl100k_base.log|2dual|19335|9335|2.07|3.00|
|gutenberg.cl100k_base.log|2forest|5823|3889|1.50|2.53|
|gutenberg.o200k_base.log|0dual|22638|10536|2.15|3.00|
|gutenberg.o200k_base.log|0forest|6907|3168|2.18|4.30|
|gutenberg.o200k_base.log|1single|15731|9680|1.63|2.00|
|gutenberg.o200k_base.log|1dual|22638|10536|2.15|3.00|
|gutenberg.o200k_base.log|1forest|6907|3168|2.18|4.30|
|gutenberg.o200k_base.log|2single|13163|8824|1.49|2.00|
|gutenberg.o200k_base.log|2dual|20070|9680|2.07|3.00|
|gutenberg.o200k_base.log|2forest|6051|3888|1.56|2.74|
|transfer.cl100k_base.log|0dual|389614|171742|2.27|3.00|
|transfer.cl100k_base.log|0forest|115037|18097|6.36|10.04|
|transfer.cl100k_base.log|1single|274577|165641|1.66|2.00|
|transfer.cl100k_base.log|1dual|389614|171742|2.27|3.00|
|transfer.cl100k_base.log|1forest|115037|18097|6.36|10.04|
|transfer.cl100k_base.log|2single|252720|157763|1.60|2.00|
|transfer.cl100k_base.log|2dual|367757|163864|2.24|3.29|
|transfer.cl100k_base.log|2forest|107159|24155|4.44|7.80|
|transfer.o200k_base.log|0dual|327349|134689|2.43|3.00|
|transfer.o200k_base.log|0forest|100778|17066|5.91|11.29|
|transfer.o200k_base.log|1single|226571|130241|1.74|2.00|
|transfer.o200k_base.log|1dual|327349|134689|2.43|3.00|
|transfer.o200k_base.log|1forest|100778|17066|5.91|11.29|
|transfer.o200k_base.log|2single|209781|124070|1.69|2.00|
|transfer.o200k_base.log|2dual|310559|128518|2.42|3.39|
|transfer.o200k_base.log|2forest|94607|21473|4.41|8.95|
|wtq_tables.cl100k_base.log|0dual|93378|44368|2.10|3.00|
|wtq_tables.cl100k_base.log|0forest|27601|13046|2.12|4.21|
|wtq_tables.cl100k_base.log|1single|65777|41272|1.59|2.00|
|wtq_tables.cl100k_base.log|1dual|93378|44368|2.10|3.00|
|wtq_tables.cl100k_base.log|1forest|27601|13046|2.12|4.21|
|wtq_tables.cl100k_base.log|2single|56247|38055|1.48|2.00|
|wtq_tables.cl100k_base.log|2dual|83848|41151|2.04|3.04|
|wtq_tables.cl100k_base.log|2forest|24384|15423|1.58|2.80|
|wtq_tables.o200k_base.log|0dual|90260|42126|2.14|3.00|
|wtq_tables.o200k_base.log|0forest|27093|12188|2.22|4.18|
|wtq_tables.o200k_base.log|1single|63167|39100|1.62|2.00|
|wtq_tables.o200k_base.log|1dual|90260|42126|2.14|3.00|
|wtq_tables.o200k_base.log|1forest|27093|12188|2.22|4.18|
|wtq_tables.o200k_base.log|2single|53841|35950|1.50|2.00|
|wtq_tables.o200k_base.log|2dual|80934|38976|2.08|3.04|
|wtq_tables.o200k_base.log|2forest|23943|14650|1.63|2.72|

Run python3 analysis/root_dual_replay.py quotient-results-401.zip quotient-results-973.zip. Only derived counts and timings below. Time columns follow printed pair order; last column interaction ns.

```text
/tmp/quotient-results-401.zip 0cd024a303ab020ce5ca5f62c2f49580ae1e896272e8aba168d42acd8054f16d
graph confirmation.cl100k_base.log 0 {'pieces': 8199, 'n': 97276, 'output': 33778, 'closure': 68190, 'outside': 29086, 'outside_online': 29086, 'reads': 67660, 'search': 9772}
graph confirmation.cl100k_base.log 0dual {'W': 325606, 'D': 147452, 'peak': 24597, 'A': 97276, 'F': 8199, 'M': 8199, 'O': 33778}
graph confirmation.cl100k_base.log 0forest {'W': 97276, 'D': 29065, 'peak': 49536, 'F': 29065}
graph confirmation.cl100k_base.log 1 {'pieces': 8199, 'n': 97276, 'output': 33778, 'closure': 68190, 'outside': 29086, 'outside_online': 29086, 'reads': 67660, 'search': 9772}
graph confirmation.cl100k_base.log 1single {'W': 228330, 'D': 139253, 'peak': 16398, 'A': 97276, 'F': 8199, 'O': 33778}
graph confirmation.cl100k_base.log 1dual {'W': 325606, 'D': 147452, 'peak': 24597, 'A': 97276, 'F': 8199, 'M': 8199, 'O': 33778}
graph confirmation.cl100k_base.log 1forest {'W': 97276, 'D': 29065, 'peak': 49536, 'F': 29065}
graph confirmation.cl100k_base.log 2 {'pieces': 8199, 'n': 97276, 'output': 33778, 'closure': 68189, 'outside': 29087, 'reads': 67659, 'seed': 17226, 'outside_online': 16294, 'search': 9772}
graph confirmation.cl100k_base.log 2single {'W': 202077, 'D': 130226, 'peak': 16397, 'S': 8199, 'A': 80050, 'F': 8199, 'O': 33778}
graph confirmation.cl100k_base.log 2dual {'W': 299353, 'D': 138425, 'peak': 25425, 'S': 8199, 'A': 80050, 'F': 8199, 'M': 8199, 'O': 33778}
graph confirmation.cl100k_base.log 2forest {'W': 88249, 'D': 35999, 'peak': 35384, 'S': 8199, 'F': 27800}
graph confirmation.o200k_base.log 0 {'pieces': 7064, 'n': 84931, 'output': 22988, 'closure': 52607, 'outside': 32324, 'outside_online': 32324, 'reads': 65159, 'search': 10069}
graph confirmation.o200k_base.log 0dual {'W': 277781, 'D': 122047, 'peak': 21192, 'A': 84931, 'F': 7064, 'M': 7064, 'O': 22988}
graph confirmation.o200k_base.log 0forest {'W': 84931, 'D': 26637, 'peak': 42399, 'F': 26637}
graph confirmation.o200k_base.log 1 {'pieces': 7064, 'n': 84931, 'output': 22988, 'closure': 52607, 'outside': 32324, 'outside_online': 32324, 'reads': 65159, 'search': 10069}
graph confirmation.o200k_base.log 1single {'W': 192850, 'D': 114983, 'peak': 14128, 'A': 84931, 'F': 7064, 'O': 22988}
graph confirmation.o200k_base.log 1dual {'W': 277781, 'D': 122047, 'peak': 21192, 'A': 84931, 'F': 7064, 'M': 7064, 'O': 22988}
graph confirmation.o200k_base.log 1forest {'W': 84931, 'D': 26637, 'peak': 42399, 'F': 26637}
graph confirmation.o200k_base.log 2 {'pieces': 7064, 'n': 84931, 'output': 22988, 'closure': 52607, 'outside': 32324, 'outside_online': 21171, 'reads': 65159, 'search': 10069, 'seed': 14936}
graph confirmation.o200k_base.log 2single {'W': 170042, 'D': 107111, 'peak': 14128, 'S': 7064, 'A': 69995, 'F': 7064, 'O': 22988}
graph confirmation.o200k_base.log 2dual {'W': 254973, 'D': 114175, 'peak': 22000, 'S': 7064, 'A': 69995, 'F': 7064, 'M': 7064, 'O': 22988}
graph confirmation.o200k_base.log 2forest {'W': 77059, 'D': 32729, 'peak': 29975, 'S': 7064, 'F': 25665}
graph gutenberg.cl100k_base.log 0 {'pieces': 823, 'n': 6646, 'output': 1866, 'closure': 3485, 'outside': 3161, 'outside_online': 3161, 'reads': 6001, 'search': 1433}
graph gutenberg.cl100k_base.log 0dual {'W': 21804, 'D': 10158, 'peak': 2469, 'A': 6646, 'F': 823, 'M': 823, 'O': 1866}
graph gutenberg.cl100k_base.log 0forest {'W': 6646, 'D': 3193, 'peak': 3320, 'F': 3193}
graph gutenberg.cl100k_base.log 1 {'pieces': 823, 'n': 6646, 'output': 1866, 'closure': 3485, 'outside': 3161, 'outside_online': 3161, 'reads': 6001, 'search': 1433}
graph gutenberg.cl100k_base.log 1single {'W': 15158, 'D': 9335, 'peak': 1646, 'A': 6646, 'F': 823, 'O': 1866}
graph gutenberg.cl100k_base.log 1dual {'W': 21804, 'D': 10158, 'peak': 2469, 'A': 6646, 'F': 823, 'M': 823, 'O': 1866}
graph gutenberg.cl100k_base.log 1forest {'W': 6646, 'D': 3193, 'peak': 3320, 'F': 3193}
graph gutenberg.cl100k_base.log 2 {'pieces': 823, 'n': 6646, 'output': 1866, 'closure': 3485, 'outside': 3161, 'outside_online': 1882, 'reads': 6001, 'search': 1433, 'seed': 1646}
graph gutenberg.cl100k_base.log 2single {'W': 12689, 'D': 8512, 'peak': 1646, 'S': 823, 'A': 5000, 'F': 823, 'O': 1866}
graph gutenberg.cl100k_base.log 2dual {'W': 19335, 'D': 9335, 'peak': 2469, 'S': 823, 'A': 5000, 'F': 823, 'M': 823, 'O': 1866}
graph gutenberg.cl100k_base.log 2forest {'W': 5823, 'D': 3889, 'peak': 2080, 'S': 823, 'F': 3066}
graph gutenberg.o200k_base.log 0 {'pieces': 856, 'n': 6907, 'output': 1917, 'closure': 3577, 'outside': 3330, 'outside_online': 3330, 'reads': 5970, 'search': 1370}
graph gutenberg.o200k_base.log 0dual {'W': 22638, 'D': 10536, 'peak': 2568, 'A': 6907, 'F': 856, 'M': 856, 'O': 1917}
graph gutenberg.o200k_base.log 0forest {'W': 6907, 'D': 3168, 'peak': 3681, 'F': 3168}
graph gutenberg.o200k_base.log 1 {'pieces': 856, 'n': 6907, 'output': 1917, 'closure': 3577, 'outside': 3330, 'outside_online': 3330, 'reads': 5970, 'search': 1370}
graph gutenberg.o200k_base.log 1single {'W': 15731, 'D': 9680, 'peak': 1712, 'A': 6907, 'F': 856, 'O': 1917}
graph gutenberg.o200k_base.log 1dual {'W': 22638, 'D': 10536, 'peak': 2568, 'A': 6907, 'F': 856, 'M': 856, 'O': 1917}
graph gutenberg.o200k_base.log 1forest {'W': 6907, 'D': 3168, 'peak': 3681, 'F': 3168}
graph gutenberg.o200k_base.log 2 {'pieces': 856, 'n': 6907, 'output': 1917, 'closure': 3577, 'outside': 3330, 'outside_online': 1998, 'reads': 5970, 'seed': 1712, 'search': 1370}
graph gutenberg.o200k_base.log 2single {'W': 13163, 'D': 8824, 'peak': 1712, 'S': 856, 'A': 5195, 'F': 856, 'O': 1917}
graph gutenberg.o200k_base.log 2dual {'W': 20070, 'D': 9680, 'peak': 2568, 'S': 856, 'A': 5195, 'F': 856, 'M': 856, 'O': 1917}
graph gutenberg.o200k_base.log 2forest {'W': 6051, 'D': 3888, 'peak': 2349, 'S': 856, 'F': 3032}
graph transfer.cl100k_base.log 0 {'pieces': 6101, 'n': 115037, 'output': 44503, 'closure': 94551, 'outside': 20486, 'outside_online': 20486, 'reads': 55697, 'search': 1227}
graph transfer.cl100k_base.log 0dual {'W': 389614, 'D': 171742, 'peak': 18303, 'A': 115037, 'F': 6101, 'M': 6101, 'O': 44503}
graph transfer.cl100k_base.log 0forest {'W': 115037, 'D': 18097, 'peak': 61269, 'F': 18097}
graph transfer.cl100k_base.log 1 {'pieces': 6101, 'n': 115037, 'output': 44503, 'closure': 94551, 'outside': 20486, 'outside_online': 20486, 'reads': 55697, 'search': 1227}
graph transfer.cl100k_base.log 1single {'W': 274577, 'D': 165641, 'peak': 12202, 'A': 115037, 'F': 6101, 'O': 44503}
graph transfer.cl100k_base.log 1dual {'W': 389614, 'D': 171742, 'peak': 18303, 'A': 115037, 'F': 6101, 'M': 6101, 'O': 44503}
graph transfer.cl100k_base.log 1forest {'W': 115037, 'D': 18097, 'peak': 61269, 'F': 18097}
graph transfer.cl100k_base.log 2 {'pieces': 6101, 'n': 115037, 'output': 44503, 'closure': 94551, 'outside': 20486, 'reads': 55691, 'seed': 13979, 'outside_online': 9117, 'search': 1224}
graph transfer.cl100k_base.log 2single {'W': 252720, 'D': 157763, 'peak': 12197, 'S': 6101, 'A': 101058, 'F': 6101, 'O': 44503}
graph transfer.cl100k_base.log 2dual {'W': 367757, 'D': 163864, 'peak': 20080, 'S': 6101, 'A': 101058, 'F': 6101, 'M': 6101, 'O': 44503}
graph transfer.cl100k_base.log 2forest {'W': 107159, 'D': 24155, 'peak': 47604, 'S': 6101, 'F': 18054}
graph transfer.o200k_base.log 0 {'pieces': 4448, 'n': 100778, 'output': 25015, 'closure': 67137, 'outside': 33641, 'outside_online': 33641, 'reads': 56912, 'search': 2677}
graph transfer.o200k_base.log 0dual {'W': 327349, 'D': 134689, 'peak': 13344, 'A': 100778, 'F': 4448, 'M': 4448, 'O': 25015}
graph transfer.o200k_base.log 0forest {'W': 100778, 'D': 17066, 'peak': 50206, 'F': 17066}
graph transfer.o200k_base.log 1 {'pieces': 4448, 'n': 100778, 'output': 25015, 'closure': 67137, 'outside': 33641, 'outside_online': 33641, 'reads': 56912, 'search': 2677}
graph transfer.o200k_base.log 1single {'W': 226571, 'D': 130241, 'peak': 8896, 'A': 100778, 'F': 4448, 'O': 25015}
graph transfer.o200k_base.log 1dual {'W': 327349, 'D': 134689, 'peak': 13344, 'A': 100778, 'F': 4448, 'M': 4448, 'O': 25015}
graph transfer.o200k_base.log 1forest {'W': 100778, 'D': 17066, 'peak': 50206, 'F': 17066}
graph transfer.o200k_base.log 2 {'pieces': 4448, 'n': 100778, 'output': 25015, 'closure': 67137, 'outside': 33641, 'outside_online': 24519, 'reads': 56912, 'search': 2677, 'seed': 10619}
graph transfer.o200k_base.log 2single {'W': 209781, 'D': 124070, 'peak': 8893, 'S': 4448, 'A': 90159, 'F': 4448, 'O': 25015}
graph transfer.o200k_base.log 2dual {'W': 310559, 'D': 128518, 'peak': 15067, 'S': 4448, 'A': 90159, 'F': 4448, 'M': 4448, 'O': 25015}
graph transfer.o200k_base.log 2forest {'W': 94607, 'D': 21473, 'peak': 39825, 'S': 4448, 'F': 17025}
graph wtq_tables.cl100k_base.log 0 {'pieces': 3096, 'n': 27601, 'output': 10575, 'closure': 19077, 'outside': 8524, 'outside_online': 8524, 'reads': 21680, 'search': 4148}
graph wtq_tables.cl100k_base.log 0dual {'W': 93378, 'D': 44368, 'peak': 9288, 'A': 27601, 'F': 3096, 'M': 3096, 'O': 10575}
graph wtq_tables.cl100k_base.log 0forest {'W': 27601, 'D': 13046, 'peak': 13032, 'F': 13046}
graph wtq_tables.cl100k_base.log 1 {'pieces': 3096, 'n': 27601, 'output': 10575, 'closure': 19077, 'outside': 8524, 'outside_online': 8524, 'reads': 21680, 'search': 4148}
graph wtq_tables.cl100k_base.log 1single {'W': 65777, 'D': 41272, 'peak': 6192, 'A': 27601, 'F': 3096, 'O': 10575}
graph wtq_tables.cl100k_base.log 1dual {'W': 93378, 'D': 44368, 'peak': 9288, 'A': 27601, 'F': 3096, 'M': 3096, 'O': 10575}
graph wtq_tables.cl100k_base.log 1forest {'W': 27601, 'D': 13046, 'peak': 13032, 'F': 13046}
graph wtq_tables.cl100k_base.log 2 {'pieces': 3096, 'n': 27601, 'output': 10575, 'closure': 19074, 'outside': 8527, 'outside_online': 4466, 'reads': 21677, 'seed': 6313, 'search': 4148}
graph wtq_tables.cl100k_base.log 2single {'W': 56247, 'D': 38055, 'peak': 6190, 'S': 3096, 'A': 21288, 'F': 3096, 'O': 10575}
graph wtq_tables.cl100k_base.log 2dual {'W': 83848, 'D': 41151, 'peak': 9409, 'S': 3096, 'A': 21288, 'F': 3096, 'M': 3096, 'O': 10575}
graph wtq_tables.cl100k_base.log 2forest {'W': 24384, 'D': 15423, 'peak': 8659, 'S': 3096, 'F': 12327}
graph wtq_tables.o200k_base.log 0 {'pieces': 3026, 'n': 27093, 'output': 8981, 'closure': 17679, 'outside': 9414, 'outside_online': 9414, 'reads': 21634, 'search': 3823}
graph wtq_tables.o200k_base.log 0dual {'W': 90260, 'D': 42126, 'peak': 9078, 'A': 27093, 'F': 3026, 'M': 3026, 'O': 8981}
graph wtq_tables.o200k_base.log 0forest {'W': 27093, 'D': 12188, 'peak': 12645, 'F': 12188}
graph wtq_tables.o200k_base.log 1 {'pieces': 3026, 'n': 27093, 'output': 8981, 'closure': 17679, 'outside': 9414, 'outside_online': 9414, 'reads': 21634, 'search': 3823}
graph wtq_tables.o200k_base.log 1single {'W': 63167, 'D': 39100, 'peak': 6052, 'A': 27093, 'F': 3026, 'O': 8981}
graph wtq_tables.o200k_base.log 1dual {'W': 90260, 'D': 42126, 'peak': 9078, 'A': 27093, 'F': 3026, 'M': 3026, 'O': 8981}
graph wtq_tables.o200k_base.log 1forest {'W': 27093, 'D': 12188, 'peak': 12645, 'F': 12188}
graph wtq_tables.o200k_base.log 2 {'pieces': 3026, 'n': 27093, 'output': 8981, 'closure': 17679, 'outside': 9414, 'outside_online': 5124, 'reads': 21634, 'seed': 6176, 'search': 3823}
graph wtq_tables.o200k_base.log 2single {'W': 53841, 'D': 35950, 'peak': 6050, 'S': 3026, 'A': 20917, 'F': 3026, 'O': 8981}
graph wtq_tables.o200k_base.log 2dual {'W': 80934, 'D': 38976, 'peak': 9202, 'S': 3026, 'A': 20917, 'F': 3026, 'M': 3026, 'O': 8981}
graph wtq_tables.o200k_base.log 2forest {'W': 23943, 'D': 14650, 'peak': 8240, 'S': 3026, 'F': 11624}
/tmp/quotient-results-973.zip db5f115b41c53093262adc23c1332b97cb746fdda152093e49b31707d0712ea4
[('a1_dual', 'root_dual'), ('density_root3', 'root_dual'), ('official_matched', 'root_dual'), ('official_matched', 'a1_dual'), ('density_a1', 'a1_dual'), ('density_a1', 'density_root3'), ('a1_dual', 'density_root3'), ('official_matched', 'density_root3')]
time confirmation.cl100k_base.log 401 24 1.0063(15) 1.0007(18) 1.2012(24) 1.1955(23) 1.0123(17) 1.0158(16) 1.0056(10) 1.1997(22) -830.5
time confirmation.cl100k_base.log 973 24 1.0148(17) 1.0146(18) 1.2187(24) 1.1971(24) 1.0051(17) 1.0129(17) 1.0064(11) 1.2028(23) 399.0
time confirmation.o200k_base.log 401 24 1.0146(19) 1.0072(16) 1.1302(24) 1.1244(24) 1.0108(16) 1.0112(13) 0.9975(11) 1.1184(23) 4.5
time confirmation.o200k_base.log 973 24 1.0159(15) 1.0165(19) 1.1495(24) 1.1246(24) 1.0080(18) 1.0125(17) 1.0033(10) 1.1300(22) -135.0
time gutenberg.cl100k_base.log 401 16 1.0020(8) 1.0265(11) 1.0727(15) 1.0914(16) 1.0336(14) 1.0217(12) 0.9868(6) 1.0738(15) -287.5
time gutenberg.cl100k_base.log 973 16 1.0264(13) 1.0301(15) 1.1285(16) 1.1002(16) 1.0211(10) 1.0092(9) 0.9945(5) 1.0817(16) -79.0
time gutenberg.o200k_base.log 401 16 1.0164(11) 1.0319(12) 1.0994(16) 1.0871(16) 1.0151(10) 1.0035(8) 0.9799(6) 1.0667(16) 351.0
time gutenberg.o200k_base.log 973 16 1.0141(12) 1.0166(14) 1.1249(16) 1.0978(16) 1.0154(11) 1.0203(15) 1.0072(10) 1.1057(16) -30.5
time transfer.cl100k_base.log 401 32 1.0099(22) 1.0037(20) 1.2856(31) 1.2755(32) 1.0188(26) 1.0204(26) 1.0007(14) 1.2778(31) -125.0
time transfer.cl100k_base.log 973 32 1.0286(24) 1.0051(20) 1.3164(32) 1.2863(32) 0.9984(21) 1.0235(27) 1.0202(17) 1.3102(31) 1.0
time transfer.o200k_base.log 401 32 1.0051(23) 1.0086(21) 1.1775(31) 1.1722(32) 1.0169(23) 1.0122(25) 1.0060(17) 1.1738(31) -579.0
time transfer.o200k_base.log 973 32 1.0199(28) 1.0153(24) 1.1999(32) 1.1821(32) 1.0149(23) 1.0153(26) 1.0020(11) 1.1874(32) -139.0
time wtq_tables.cl100k_base.log 401 12 1.0194(10) 1.0115(7) 1.1269(12) 1.1098(11) 0.9896(3) 0.9961(6) 1.0003(6) 1.1161(10) 317.5
time wtq_tables.cl100k_base.log 973 12 1.0146(8) 1.0130(6) 1.1429(12) 1.1307(11) 0.9995(6) 0.9984(7) 0.9954(6) 1.1183(10) 408.5
time wtq_tables.o200k_base.log 401 12 1.0044(6) 1.0069(7) 1.1249(12) 1.1196(12) 1.0063(5) 0.9988(8) 0.9996(5) 1.1133(10) 23.0
time wtq_tables.o200k_base.log 973 12 1.0244(9) 1.0150(8) 1.1616(12) 1.1361(11) 0.9950(5) 1.0020(7) 1.0049(7) 1.1376(10) 418.5
```
