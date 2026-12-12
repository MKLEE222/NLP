# Density-A1 × exact prefix history

[Native run](https://github.com/MKLEE222/NLP/actions/runs/48944573581) · [source](https://github.com/MKLEE222/NLP/commit/87bf2611e5b8572f12617c2b54ef38d853341f3c)

Two runners, same 32 new FLORES dev windows (zero-based starts 32,128,256,352,480,576,704,800 per language), 100 previous documents, 24 calibration documents excluded from the tables. All arms check full IDs against tiktoken before timing. Each ratio uses same-round timings, median of nine rounds, median of runners, median of documents. Parenthesized counts require wins on both runners. Totals sum per-document medians on each machine. Warm requests include the density decision and output allocation. Initialization is separate.

Every primary arm uses the same A1 frontend decision, fixed cache contract and sentinel backend. Root2 seeds the first two byte states. Root3 uses the full triple record for three-byte UTF-8 starts and Root2 elsewhere. Gated uses Root3 only on documents selected for the UTF-8 frontend and uses the original scalar A1 otherwise. Split reads h1,h2 from the pair entry and q3,h3 from the triple entry. Both indices depend solely on input bytes. This reduces required seed payload from 1.75 to 1.25 MiB per vocabulary. Both layouts coexist in the benchmark, so this is a representation size, not observed RSS savings.

## Findings

On the new 32 windows, ratios of mean runner totals (base / Root3) are 1.0421 and 1.0234. The same comparison on the previous 100 is 1.0094 and 1.0076 with a reversal on runner 973. On new Chinese and Japanese windows, Root3 beats base on both runners in 32/32 document-vocabulary cells and beats Root2 in 28/32. On new English, only 1/16 cells beats base on both. For Arabic the two-byte arm deserves separate credit. On o200k Root2 and Root3 totals are effectively tied across the new panel.

Both vocabularies have 65,536 distinct complete records across 65,536 enumerated payloads (including invalid code point slots). Factoring fields saves 512 KiB. The factored variant beats full Root3 on both runners in 0/32 new Chinese/Japanese cells. It has the lowest average total across the prior panel. Retain both cost points. The bench cannot distinguish code layout effects from data access costs. Repeating the old Q123 Root2 vs Root3 comparison in this larger binary yields only 32/64 both-runner wins on the old Chinese/Japanese cells, compared with 64/64 in [the original run](https://github.com/MKLEE222/NLP/actions/runs/48943753958).

## Paired ratios (above one favors denominator)

|Panel|Vocab|Group|N|Base/R2|Base/R3|Base/gated|Base/split|R2/R3|R3/split|
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
|new|cl100k_base|arb_Arab|8|1.0815 (7)|1.0726 (7)|1.0022 (2)|1.0486 (7)|1.0012 (1)|0.9770 (0)|
|new|cl100k_base|eng_Latn|8|1.0230 (3)|1.0152 (0)|1.0011 (1)|1.0428 (6)|0.9936 (2)|1.0196 (1)|
|new|cl100k_base|jpn_Jpan|8|1.0158 (8)|1.0287 (8)|1.0316 (8)|1.0148 (8)|1.0138 (6)|0.9875 (0)|
|new|cl100k_base|zho_Hans|8|1.0291 (8)|1.0462 (8)|1.0442 (8)|1.0285 (8)|1.0165 (8)|0.9860 (0)|
|new|o200k_base|arb_Arab|8|1.0427 (6)|1.0213 (6)|0.9968 (1)|1.0072 (4)|0.9792 (0)|0.9822 (0)|
|new|o200k_base|eng_Latn|8|1.0069 (3)|1.0070 (1)|0.9796 (0)|1.0122 (3)|0.9897 (0)|1.0005 (0)|
|new|o200k_base|jpn_Jpan|8|1.0129 (8)|1.0219 (8)|1.0243 (8)|1.0142 (7)|1.0102 (8)|0.9925 (0)|
|new|o200k_base|zho_Hans|8|1.0239 (8)|1.0315 (8)|1.0369 (8)|1.0241 (8)|1.0124 (6)|0.9886 (0)|
|old|cl100k_base|arb_Arab|16|1.0802 (15)|1.0749 (15)|1.0036 (5)|1.0443 (14)|1.0033 (3)|0.9619 (0)|
|old|cl100k_base|eng_Latn|16|1.0075 (5)|0.9945 (1)|0.9958 (2)|1.0161 (7)|0.9812 (2)|1.0308 (4)|
|old|cl100k_base|gutenberg|16|1.0099 (5)|1.0505 (12)|0.9915 (4)|1.0568 (12)|1.0550 (14)|1.0038 (4)|
|old|cl100k_base|jpn_Jpan|16|1.0174 (16)|1.0247 (16)|1.0292 (16)|1.0158 (16)|1.0105 (12)|0.9902 (0)|
|old|cl100k_base|project|8|1.0006 (3)|1.0054 (2)|0.9977 (1)|1.0096 (4)|0.9972 (1)|1.0080 (4)|
|old|cl100k_base|wtq_tables|12|1.0083 (5)|1.0197 (7)|1.0036 (3)|1.0195 (5)|1.0051 (4)|1.0065 (5)|
|old|cl100k_base|zho_Hans|16|1.0271 (16)|1.0460 (16)|1.0487 (16)|1.0283 (16)|1.0178 (15)|0.9840 (0)|
|old|o200k_base|arb_Arab|16|1.0427 (15)|1.0138 (10)|1.0076 (3)|1.0199 (9)|0.9696 (0)|1.0046 (4)|
|old|o200k_base|eng_Latn|16|1.0217 (10)|1.0055 (2)|0.9878 (0)|1.0282 (5)|0.9804 (0)|1.0196 (5)|
|old|o200k_base|gutenberg|16|1.0176 (7)|1.0186 (3)|0.9852 (3)|1.0352 (10)|0.9933 (2)|1.0227 (3)|
|old|o200k_base|jpn_Jpan|16|1.0154 (16)|1.0261 (16)|1.0264 (16)|1.0169 (16)|1.0136 (15)|0.9926 (0)|
|old|o200k_base|project|8|1.0037 (0)|0.9985 (1)|0.9979 (1)|1.0057 (3)|0.9957 (1)|1.0042 (3)|
|old|o200k_base|wtq_tables|12|1.0152 (6)|1.0232 (5)|1.0053 (3)|1.0314 (6)|1.0063 (3)|1.0034 (5)|
|old|o200k_base|zho_Hans|16|1.0217 (16)|1.0336 (16)|1.0323 (16)|1.0201 (15)|1.0070 (10)|0.9903 (0)|

## Reconstructed warm totals (µs)

|Panel|Vocab|Runner|density_a1|density_root2|density_root3|density_gated|density_split|
|---|---|---|---:|---:|---:|---:|---:|
|new|cl100k_base|401|1050.22|995.78|984.89|1032.62|1010.99|
|new|cl100k_base|973|1386.45|1358.53|1353.44|1355.53|1354.50|
|new|o200k_base|401|1208.18|1170.67|1171.82|1186.12|1180.20|
|new|o200k_base|973|1646.03|1618.14|1617.26|1623.15|1636.57|
|old|cl100k_base|401|8922.75|8795.38|8706.36|8939.03|8722.73|
|old|cl100k_base|973|11074.97|11041.42|11105.03|11054.85|11023.24|
|old|o200k_base|401|9218.49|9080.01|9012.50|9207.56|9006.20|
|old|o200k_base|973|11647.53|11609.49|11695.47|11622.99|11604.17|

Reproduce with `python3 root_seed/crossover.py logs` on the extracted 401 and 973 subdirectories.
