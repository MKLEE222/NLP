# UTF-8 two-byte transition opportunity results

[Actions run 48741796833](https://github.com/MKLEE222/NLP/actions/runs/48741796833), benchmark `37c74fd50c40b87ea30c013e5cce5ff95b43f979`. A single runner replayed 32 FLORES documents (eight each in English, Chinese, Japanese and Arabic) with both pinned vocabularies. Full IDs, raw endpoints, matching rule, and existing C scalar and block counts checked exactly for both vocabularies. Current C ASCII blocks are already accounted for. The balanced language panel is an opportunity measurement and is not an independent confirmation relative to the earlier ASCII experiments.

| Language | cl100k additional possible scalar transitions removed | o200k additional possible scalar transitions removed |
| --- | ---: | ---: |
| English | 18 / 27,342 | 18 / 27,284 |
| Chinese | 10,278 / 32,429 | 10,278 / 32,412 |
| Japanese | 14,059 / 42,864 | 14,060 / 42,869 |
| Arabic | 22,722 / 60,282 | 22,439 / 59,734 |

All reached useful rows fit an estimated pooled keyed payload of 5,445 B (103 keys) and 7,526 B (125 keys). Rows with <=2 outcomes alone need 2,253 B and 2,289 B, serving 34,035 and 30,967 visits. Japanese is a counterexample to a global two-outcome cap: its most frequent E3 key has nine exact outcomes in ten intervals, visited 8,212 or 7,737 times. The visit counts are upper bounds on eliminated scalar transitions, excluding first-byte stops (4,491 in each vocabulary). The payload is a serialized layout estimate, not allocated memory or measured lookup cost. Key frequency describes these documents, not a prevalidated deployment dictionary.

Next experiment should keep a same-source scalar control, then compare identical recognition and keyed dispatch with two genuine scalar transitions or with an exact paired recovery. Keep a <=2-outcome representation as a useful ablation, and include the hot multi-outcome Japanese row. Keep compilation, construction, tail/fallback cost and timings separate. No hot-loop performance was measured here.

```text
UTF_GROUP cl100k_base eng_Latn 8 27342 18 4 7 6
UTF_CAP cl100k_base eng_Latn 2 3 3 135 11
UTF_CAP cl100k_base eng_Latn 64 6 18 729 73
UTF_GROUP cl100k_base zho_Hans 8 32429 10278 133 69 60
UTF_CAP cl100k_base zho_Hans 2 44 8709 1104 64
UTF_CAP cl100k_base zho_Hans 64 60 10278 3903 359
UTF_GROUP cl100k_base jpn_Jpan 8 42864 14059 78 66 58
UTF_CAP cl100k_base jpn_Jpan 2 49 4594 1119 59
UTF_CAP cl100k_base jpn_Jpan 64 58 14059 2379 187
UTF_GROUP cl100k_base arb_Arab 8 60282 22722 4276 26 23
UTF_CAP cl100k_base arb_Arab 2 20 20729 717 53
UTF_CAP cl100k_base arb_Arab 64 23 22722 942 74
UTF_GROUP cl100k_base ALL 32 162917 47077 4491 115 103
UTF_CAP cl100k_base ALL 2 82 34035 2253 141
UTF_CAP cl100k_base ALL 64 103 47077 5445 473
UTF_GROUP o200k_base eng_Latn 8 27284 18 4 7 6
UTF_CAP o200k_base eng_Latn 2 2 2 69 5
UTF_CAP o200k_base eng_Latn 64 6 18 783 79
UTF_GROUP o200k_base zho_Hans 8 32412 10278 133 81 72
UTF_CAP o200k_base zho_Hans 2 49 8689 1164 64
UTF_CAP o200k_base zho_Hans 64 72 10278 5180 484
UTF_GROUP o200k_base jpn_Jpan 8 42869 14060 78 83 75
UTF_CAP o200k_base jpn_Jpan 2 59 4594 1347 71
UTF_CAP o200k_base jpn_Jpan 64 75 14060 3537 293
UTF_GROUP o200k_base arb_Arab 8 59734 22439 4276 27 24
UTF_CAP o200k_base arb_Arab 2 18 17682 666 50
UTF_CAP o200k_base arb_Arab 64 24 22439 1035 83
UTF_GROUP o200k_base ALL 32 162299 46795 4491 137 125
UTF_CAP o200k_base ALL 2 88 30967 2289 137
UTF_CAP o200k_base ALL 64 125 46795 7526 674
```
