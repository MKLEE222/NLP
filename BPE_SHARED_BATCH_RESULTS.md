# Shared scan versus immediate self-loop batching

[Actions run](https://github.com/MKLEE222/NLP/actions/runs/48729587962), benchmark commit `1b1a337f7473b6f1dc6bda8f05f60f69ac9c5240`. Both runners passed. Each ran the same 32 FLORES documents for both vocabularies and verified raw endpoint, pattern and complete IDs against the pinned meta frontend with a common backtracking kernel. The Rust prototype uses fixed four-byte ASCII class blocks. B only batches when the incoming state self-loops; it can retry immediately after every scalar transition. C uses one summary entry to recover the ending state and the last accepting offset/pattern from a uniform path. Both use the same block classifier and fallback. D is the native anchored half-match; A is the scalar dense DFA with no block check. Timing excludes initialization; all full-output arms use the same backtracking kernel, no piece cache and owned IDs.

In English C reduces the scalar reads over B from 35,106 to 27,342 (cl100k) and 35,416 to 27,284 (o200k). This buys 1.1723–1.1875x frontend and 1.0562–1.0628x full-output speed over B. Frontend C is 1.0163–1.0260x faster than A, but full-output A/C is 0.9268–0.9380. Native D/C for full English output is 1.0579–1.0730. Therefore C makes the block strategy stronger and beats the native half-match in warm English testing, while scalar dense remains the fastest full English arm. Chinese, Japanese and Arabic see at most 228 fewer scalar reads out of about 33–60K versus B. Their narrow count improvement does not identify a reliable scanning speed gain.

Extra summary tables occupy 205,184 and 350,848 bytes for cl100k/o200k. Dense transition storage is about 2.00 and 3.23 MB. Combined dense DFA and recovery-table construction took about 26.5–50.9 ms. The original timer covered the entire constructor and does not isolate the incremental recovery-table build cost. No hardware event or full cold session measurements. Ratios below are paired across rounds and then summarized by document; the two jobs reuse documents.

Columns: scalar counts A/B/C, block probes B/C, frontend ratios [B/C, A/C, D/C], full-output ratios [B/C, A/C, D/C].

```text
cl100k_base BATCH_TABLE 205184 2003324 26682277
BATCH_GROUP cl100k_base eng_Latn [43182, 35106, 27342] [37088, 31263] [1.1723, 1.0231, 1.3342] [1.0562, 0.9268, 1.0666]
BATCH_GROUP cl100k_base zho_Hans [32849, 32577, 32429] [32605, 32494] [1.0037, 0.7887, 0.7932] [1.018, 0.9711, 0.9881]
BATCH_GROUP cl100k_base jpn_Jpan [43024, 42956, 42864] [42933, 42864] [0.9987, 0.7796, 0.7684] [1.0031, 0.9677, 0.9784]
BATCH_GROUP cl100k_base arb_Arab [60410, 60378, 60282] [60346, 60274] [1.0021, 0.7851, 0.9716] [1.0381, 0.9169, 1.0234]
o200k_base BATCH_TABLE 350848 3231480 50894504
BATCH_GROUP o200k_base eng_Latn [43124, 35416, 27284] [37306, 31205] [1.1805, 1.026, 1.3387] [1.0614, 0.9356, 1.0579]
BATCH_GROUP o200k_base zho_Hans [32832, 32640, 32412] [32648, 32477] [1.0022, 0.7901, 0.7933] [1.021, 0.9789, 0.9945]
BATCH_GROUP o200k_base jpn_Jpan [43029, 42981, 42869] [42953, 42869] [1.0038, 0.782, 0.7714] [1.0013, 0.9683, 0.9859]
BATCH_GROUP o200k_base arb_Arab [59862, 59842, 59734] [59807, 59726] [1.0068, 0.769, 0.9672] [1.036, 0.89, 1.0124]
cl100k_base BATCH_TABLE 205184 2003324 26481539
BATCH_GROUP cl100k_base eng_Latn [43182, 35106, 27342] [37088, 31263] [1.1875, 1.0232, 1.3175] [1.0578, 0.938, 1.073]
BATCH_GROUP cl100k_base zho_Hans [32849, 32577, 32429] [32605, 32494] [1.0038, 0.7928, 0.7926] [1.019, 0.971, 0.9981]
BATCH_GROUP cl100k_base jpn_Jpan [43024, 42956, 42864] [42933, 42864] [0.9968, 0.7798, 0.7674] [1.0037, 0.9662, 0.98]
BATCH_GROUP cl100k_base arb_Arab [60410, 60378, 60282] [60346, 60274] [1.005, 0.7886, 0.967] [1.0379, 0.9176, 1.039]
o200k_base BATCH_TABLE 350848 3231480 50456239
BATCH_GROUP o200k_base eng_Latn [43124, 35416, 27284] [37306, 31205] [1.186, 1.0163, 1.3251] [1.0628, 0.9321, 1.0589]
BATCH_GROUP o200k_base zho_Hans [32832, 32640, 32412] [32648, 32477] [0.9975, 0.7849, 0.7887] [1.0202, 0.9776, 0.9937]
BATCH_GROUP o200k_base jpn_Jpan [43029, 42981, 42869] [42953, 42869] [1.0033, 0.7862, 0.7706] [1.0045, 0.9677, 0.983]
BATCH_GROUP o200k_base arb_Arab [59862, 59842, 59734] [59807, 59726] [1.0069, 0.7844, 0.9619] [1.0343, 0.8862, 1.0096]
```
