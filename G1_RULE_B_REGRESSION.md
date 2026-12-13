# G1 · Rule B ordinary-encoding regression

[Run 49062470211](https://github.com/MKLEE222/NLP/actions/runs/49062470211/job/150917052643) · [Test revision](https://github.com/MKLEE222/NLP/commit/c587f34b7a11c026f6c4c4708bcfb4150fba235f) · [Driver](g1/rule_b.py) · [Workflow](.github/workflows/g1-root3.yml)

The release harness built from the 35d33cd42c0f5a146cf792802c71dcb1b62ca2c3 development snapshot passed all 98 comparisons. The test invokes run_arm by name (density_root3, index 23), retaining the normal automatic density dispatch. The pinned OpenAI tiktoken CoreBPE at 79dc2c0533685b893616c78160b5d9e40876e724 supplies encode_ordinary on the unsplit string with the same ranks and pattern. Each comparison checks every ordered ID, including length. The test-only driver runs after harness generation and bypasses timing.

| Case family | cl100k_base | o200k_base |
|---|---:|---:|
| Minimal a猫亚洲AVx | 1/1 | 1/1 |
| Scheduled 32,768 bytes, byte cut 2,048 | 1/1 | 1/1 |
| Other lengths and offsets, including 4095/4096/4097 bytes | 19/19 | 19/19 |
| Mixed context, padded | 14/14 | 14/14 |
| Mixed context, dense repeated text | 14/14 | 14/14 |

Each vocabulary took the sparse route 35 times and the dense route 14 times. Counts describe dispatch, not individual kernel seed hits. The cases are synthetic correctness fixtures outside G3.

## Negative controls

Restarting the ordinary regex independently on both sides of the cut after 猫 reproduced both historical discrepancies. The short whole sequence was [64,48091,6199,5345,87] versus [64,48091,193819,87] on restart. The padded whole sequence contained 10,924 IDs versus 10,923 on restart. This replays the unsafe operation directly. The [withdrawal](https://github.com/MKLEE222/NLP/commit/7affd6f43b4c0a114d46917c2e72d64a0e0bd54a) still applies to the old parallel/CDC claims. Scope is the routed implementation on these fixtures, with no general correctness or performance inference.

## Per-case receipt

Extracted RULE_PASS rows from the job log. The driver emits a row only after full equality.

```csv
vocabulary,case,bytes,ids,dense
cl100k_base,dense_0,5568,2568,true
cl100k_base,dense_1,5568,2568,true
cl100k_base,dense_10,5640,2592,true
cl100k_base,dense_11,5592,2592,true
cl100k_base,dense_12,5640,2616,true
cl100k_base,dense_13,5880,2736,true
cl100k_base,dense_2,5568,2568,true
cl100k_base,dense_3,5616,2592,true
cl100k_base,dense_4,5616,2592,true
cl100k_base,dense_5,5832,2616,true
cl100k_base,dense_6,5880,2664,true
cl100k_base,dense_7,5832,2736,true
cl100k_base,dense_8,5616,2592,true
cl100k_base,dense_9,5616,2592,true
cl100k_base,minimal,13,10,false
cl100k_base,mixed_0,32768,10929,false
cl100k_base,mixed_1,32768,10929,false
cl100k_base,mixed_10,32768,10929,false
cl100k_base,mixed_11,32768,10930,false
cl100k_base,mixed_12,32768,10930,false
cl100k_base,mixed_13,32768,10932,false
cl100k_base,mixed_2,32768,10929,false
cl100k_base,mixed_3,32768,10929,false
cl100k_base,mixed_4,32768,10930,false
cl100k_base,mixed_5,32768,10927,false
cl100k_base,mixed_6,32768,10928,false
cl100k_base,mixed_7,32768,10932,false
cl100k_base,mixed_8,32768,10930,false
cl100k_base,mixed_9,32768,10930,false
cl100k_base,pad_32768_-1,32768,10929,false
cl100k_base,pad_32768_-3,32768,10929,false
cl100k_base,pad_32768_1,32768,10929,false
cl100k_base,pad_32768_3,32768,10929,false
cl100k_base,pad_4095_-1,4095,1371,false
cl100k_base,pad_4095_-3,4095,1372,false
cl100k_base,pad_4095_0,4095,1372,false
cl100k_base,pad_4095_1,4095,1371,false
cl100k_base,pad_4095_3,4095,1372,false
cl100k_base,pad_4096_-1,4096,1371,false
cl100k_base,pad_4096_-3,4096,1372,false
cl100k_base,pad_4096_0,4096,1372,false
cl100k_base,pad_4096_1,4096,1372,false
cl100k_base,pad_4096_3,4096,1372,false
cl100k_base,pad_4097_-1,4097,1372,false
cl100k_base,pad_4097_-3,4097,1372,false
cl100k_base,pad_4097_0,4097,1372,false
cl100k_base,pad_4097_1,4097,1372,false
cl100k_base,pad_4097_3,4097,1372,false
cl100k_base,scheduled,32768,10929,false
o200k_base,dense_0,5568,1584,true
o200k_base,dense_1,5568,1560,true
o200k_base,dense_10,5640,1584,true
o200k_base,dense_11,5592,1584,true
o200k_base,dense_12,5640,1584,true
o200k_base,dense_13,5880,1752,true
o200k_base,dense_2,5568,1584,true
o200k_base,dense_3,5616,1608,true
o200k_base,dense_4,5616,1608,true
o200k_base,dense_5,5832,1656,true
o200k_base,dense_6,5880,1584,true
o200k_base,dense_7,5832,1704,true
o200k_base,dense_8,5616,1584,true
o200k_base,dense_9,5616,1584,true
o200k_base,minimal,13,5,false
o200k_base,mixed_0,32768,10924,false
o200k_base,mixed_1,32768,10923,false
o200k_base,mixed_10,32768,10923,false
o200k_base,mixed_11,32768,10924,false
o200k_base,mixed_12,32768,10923,false
o200k_base,mixed_13,32768,10927,false
o200k_base,mixed_2,32768,10924,false
o200k_base,mixed_3,32768,10924,false
o200k_base,mixed_4,32768,10925,false
o200k_base,mixed_5,32768,10923,false
o200k_base,mixed_6,32768,10919,false
o200k_base,mixed_7,32768,10925,false
o200k_base,mixed_8,32768,10924,false
o200k_base,mixed_9,32768,10924,false
o200k_base,pad_32768_-1,32768,10924,false
o200k_base,pad_32768_-3,32768,10924,false
o200k_base,pad_32768_1,32768,10924,false
o200k_base,pad_32768_3,32768,10924,false
o200k_base,pad_4095_-1,4095,1366,false
o200k_base,pad_4095_-3,4095,1367,false
o200k_base,pad_4095_0,4095,1367,false
o200k_base,pad_4095_1,4095,1366,false
o200k_base,pad_4095_3,4095,1367,false
o200k_base,pad_4096_-1,4096,1366,false
o200k_base,pad_4096_-3,4096,1367,false
o200k_base,pad_4096_0,4096,1367,false
o200k_base,pad_4096_1,4096,1367,false
o200k_base,pad_4096_3,4096,1367,false
o200k_base,pad_4097_-1,4097,1367,false
o200k_base,pad_4097_-3,4097,1367,false
o200k_base,pad_4097_0,4097,1367,false
o200k_base,pad_4097_1,4097,1367,false
o200k_base,pad_4097_3,4097,1367,false
o200k_base,scheduled,32768,10924,false
```
