# Direct vs indirect packed UTF-8 recovery

[Actions run 48754092727](https://github.com/MKLEE222/NLP/actions/runs/48754092727) succeeded on both runners, benchmark `be41b8a11857ce27f38613ba02615d05cee271c9`. Panel A supplied frozen keys; both jobs retimed the same disjoint 16 panel B documents. Exact packing fit 32 bits for both vocabularies. The constructor exhaustively checked C1 and C2 against the scalar pair for every legal second byte of every active logical key. On held-out documents B and all C arms also agreed on claim locations and exact pair outcomes and matched native raw endpoints, pattern IDs and owned IDs.

| Language | C2−C1 (us) | C2−B (us) | C2−A (us) |
| --- | ---: | ---: | ---: |
| English | +0.03 to +0.22 | −0.12 to +0.14 | +0.92 to +1.35 |
| Chinese | −3.42 to −2.98 | +2.85 to +4.24 | +7.49 to +7.96 |
| Japanese | −4.14 to −3.75 | +4.96 to +6.61 | +10.17 to +11.36 |
| Arabic cl100k | −5.74 to −5.32 | +5.60 to +6.21 | +10.72 to +12.31 |
| Arabic o200k | −6.69 to −5.39 | −1.48 to −0.83 | +4.51 to +4.90 |

All values are within-round paired differences, median within document and then median across language documents. The Japanese C1−C0 difference was −0.61 to −0.39 us. Direct reads reduced a meaningful part of the current Japanese gap but did not beat B. The C2/C1 contrast includes changes in payload footprint and address generation, and does not time an isolated memory load. Arabic o200k still loses to A, so this does not qualify for independent deployment confirmation. Keep A.

Common allocated index 5,254/9,578 B. C1's selectors and contiguous result pool use 5,876/7,732 B; C2's direct results use 9,728/12,544 B (9.50/12.25 KiB), separate from the index. Payload sizes exclude allocator metadata. The diagnostic keeps all layouts resident. No hardware event counters were measured. C0 preserves the frozen row-local representation and algorithm under the common row-ID admission interface; compiler code generation may differ across runs.

Raw groups columns: B−A, C0−B, C1−C0, C2−C1, C2−B, C2−A, C1−A, C0−A, C2−native (ns).

```text
PAIR_ASM recognized_scalar_to_pair_raw conditional_jumps 59 u16_loads 1
cl100k_base DIRECT_TABLE 102 90 38 5254 7168 17280 22656 5876 9728 2599418 95312
DIRECT_COVERAGE cl100k_base eng_Latn 15506 3210 13714 10 2 10 10
DIRECT_GROUP cl100k_base eng_Latn 1340.5 -629.5 361.0 219.5 -113.5 1351.0 1053.0 801.5 -3036.0
DIRECT_COVERAGE cl100k_base zho_Hans 14594 5947 16240 5179 56 5173 5173
DIRECT_GROUP cl100k_base zho_Hans 5123.5 5777.0 -206.0 -3090.5 2866.0 7495.5 10627.5 10782.0 10147.5
DIRECT_COVERAGE cl100k_base jpn_Jpan 19837 7203 21616 7082 38 7072 7072
DIRECT_GROUP cl100k_base jpn_Jpan 5214.0 10674.0 -608.0 -4142.0 5569.0 10174.5 14637.5 15611.5 13630.0
DIRECT_COVERAGE cl100k_base arb_Arab 24625 9602 30251 11345 2174 11334 11334
DIRECT_GROUP cl100k_base arb_Arab 6338.5 4281.5 7074.5 -5735.0 6214.5 12311.0 16994.5 10427.5 10155.0
o200k_base DIRECT_TABLE 118 106 49 9578 7168 23360 31104 7732 12544 2723353 117655
DIRECT_COVERAGE o200k_base eng_Latn 15506 3187 13684 10 2 10 10
DIRECT_GROUP o200k_base eng_Latn 1093.5 -532.0 433.5 41.0 -124.0 919.0 924.5 503.5 -3540.0
DIRECT_COVERAGE o200k_base zho_Hans 14594 3988 16231 5179 56 5171 5171
DIRECT_GROUP o200k_base zho_Hans 3959.5 6302.0 88.0 -3136.5 3783.0 7959.0 11498.5 10974.5 10561.0
DIRECT_COVERAGE o200k_base jpn_Jpan 19837 5249 21613 7082 38 7069 7069
DIRECT_GROUP o200k_base jpn_Jpan 4672.5 10846.5 -596.0 -4123.0 6609.0 11360.0 15123.0 16461.5 13938.5
DIRECT_COVERAGE o200k_base arb_Arab 24625 4393 30005 11216 2174 11205 11205
DIRECT_GROUP o200k_base arb_Arab 5998.0 -2059.0 6638.5 -5386.0 -831.5 4898.5 10133.0 3177.0 7421.0
PAIR_ASM recognized_scalar_to_pair_raw conditional_jumps 59 u16_loads 1
cl100k_base DIRECT_TABLE 102 90 38 5254 7168 17280 22656 5876 9728 2578476 94679
DIRECT_COVERAGE cl100k_base eng_Latn 15506 3210 13714 10 2 10 10
DIRECT_GROUP cl100k_base eng_Latn 1206.0 -726.0 588.0 31.5 138.0 1295.5 1251.0 889.0 -3141.5
DIRECT_COVERAGE cl100k_base zho_Hans 14594 5947 16240 5179 56 5173 5173
DIRECT_GROUP cl100k_base zho_Hans 5141.0 5786.5 -1032.0 -2979.5 2846.5 7493.5 10205.0 10424.0 10229.5
DIRECT_COVERAGE cl100k_base jpn_Jpan 19837 7203 21616 7082 38 7072 7072
DIRECT_GROUP cl100k_base jpn_Jpan 5295.0 10186.0 -391.0 -3754.5 4958.0 10586.0 14502.0 15920.0 13035.0
DIRECT_COVERAGE cl100k_base arb_Arab 24625 9602 30251 11345 2174 11334 11334
DIRECT_GROUP cl100k_base arb_Arab 4413.5 4283.5 6860.5 -5323.5 5601.5 10718.5 16018.0 9153.0 10796.0
o200k_base DIRECT_TABLE 118 106 49 9578 7168 23360 31104 7732 12544 2735275 116919
DIRECT_COVERAGE o200k_base eng_Latn 15506 3187 13684 10 2 10 10
DIRECT_GROUP o200k_base eng_Latn 1143.0 -544.0 535.5 71.0 -31.0 1199.5 836.0 449.0 -3289.5
DIRECT_COVERAGE o200k_base zho_Hans 14594 3988 16231 5179 56 5171 5171
DIRECT_GROUP o200k_base zho_Hans 4720.0 7660.5 -408.5 -3419.5 4244.0 7707.0 11408.5 11733.5 10782.0
DIRECT_COVERAGE o200k_base jpn_Jpan 19837 5249 21613 7082 38 7069 7069
DIRECT_GROUP o200k_base jpn_Jpan 4209.5 9972.5 -474.0 -3832.0 6264.0 11319.5 15089.0 15220.5 13832.0
DIRECT_COVERAGE o200k_base arb_Arab 24625 4393 30005 11216 2174 11205 11205
DIRECT_GROUP o200k_base arb_Arab 5920.0 -1724.5 7349.0 -6685.5 -1477.5 4506.0 11276.5 3550.0 5847.5
```
