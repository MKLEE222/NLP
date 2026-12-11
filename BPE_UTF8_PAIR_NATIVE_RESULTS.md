# Native UTF-8 pair timing

[Actions run 48753180820](https://github.com/MKLEE222/NLP/actions/runs/48753180820) passed on both runners. Benchmark `5f273b2bdc3ffb9eeb6dffafb62d7126de395da3` froze keys using 16 panel A documents and ran paired timing on the 16 disjoint panel B documents, four per language. Both runners reuse the same documents. The release recognition-only matcher retained the two indexed u16 loads in the compiled path. Assertions verified both full representations and the recognition-only arm admitted the same positions and exact pair events. All arms matched the native raw endpoints, rules and owned ID outputs.

| Language | Recognition B−A (us) | Indexed result C−B (us) | Indexed result C−A (us) |
| --- | ---: | ---: | ---: |
| English | +0.65 to +0.84 | −0.05 to +0.25 | +0.75 to +0.93 |
| Chinese | +2.01 to +2.35 | +5.49 to +5.80 | +7.69 to +8.07 |
| Japanese | +1.76 to +2.15 | +9.43 to +10.49 | +11.18 to +11.99 |
| Arabic | +5.90 to +6.49 | −2.24 to +3.75 | +3.95 to +10.15 |

All timing entries are medians of paired per-round differences within a document, then medians across a language's documents. Ranges span the two vocabularies and two runners. Index recognition alone costs time despite only ten English hits per vocabulary. Japanese hits were 7,072/7,069 of 7,082, versus 2,283/2,282 with the two-outcome limit; full indexed coverage did not translate to an end-to-end gain. The interval alternative for Japanese was another 3.71–4.95 us slower than the indexed row. Arabic o200k was the only condition where the indexed arm beat recognition-only on both runners, by 1.84–2.24 us, and it remained slower than A.

Exact row deduplication reduced 90/106 active logical keys to 38/49 physical rows. Allocated index 5,254/9,578 B; row headers including selectors 7,168 B each; outcome arenas 17,280/23,360 B. Diagnostic intervals account separately for 22,656/31,104 B. These are Rust capacity-derived payloads excluding allocator overhead. Building the packed table took 0.018–0.025 ms, and collecting/validating training rows took about 1.98–2.08 ms, excluding base matcher initialization. Both representations were resident in this experiment. No hardware events were measured.

Raw group summaries. Coverage columns: input bytes, IDs, residual scalar steps, all fusion-eligible visits, first-byte stops, frozen full-table hits, <=2-row hits. Group timing columns: recognition minus A, indexed minus recognition, indexed minus A, interval minus A, <=2 minus A, interval minus indexed, <=2 minus indexed, indexed minus native (all ns).

```text
PAIR_ASM recognized_scalar_to_pair_raw conditional_jumps 60 u16_loads 2
cl100k_base PAIR_TABLE 102 90 38 5254 7168 17280 22656 1993690 18721
PAIR_COVERAGE cl100k_base eng_Latn 15506 3210 13714 10 2 10 0
PAIR_GROUP cl100k_base eng_Latn 835.0 -15.0 781.5 806.5 936.5 -59.0 146.0 -2137.0
PAIR_COVERAGE cl100k_base zho_Hans 14594 5947 16240 5179 56 5173 4358
PAIR_GROUP cl100k_base zho_Hans 2276.0 5488.5 7807.0 8030.0 6864.5 -113.0 -885.5 10335.5
PAIR_COVERAGE cl100k_base jpn_Jpan 19837 7203 21616 7082 38 7072 2283
PAIR_GROUP cl100k_base jpn_Jpan 2145.5 9797.5 11256.0 16184.5 11272.0 4717.5 124.5 13484.0
PAIR_COVERAGE cl100k_base arb_Arab 24625 9602 30251 11345 2174 11334 10332
PAIR_GROUP cl100k_base arb_Arab 6019.5 2956.0 9193.5 13692.5 9312.5 4776.0 -8.5 12100.0
o200k_base PAIR_TABLE 118 106 49 9578 7168 23360 31104 2081533 24683
PAIR_COVERAGE o200k_base eng_Latn 15506 3187 13684 10 2 10 0
PAIR_GROUP o200k_base eng_Latn 649.5 249.0 752.5 871.0 891.0 10.0 99.5 -2032.5
PAIR_COVERAGE o200k_base zho_Hans 14594 3988 16231 5179 56 5171 4353
PAIR_GROUP o200k_base zho_Hans 2006.5 5801.0 7943.0 7381.0 7206.5 -588.5 -867.5 10762.5
PAIR_COVERAGE o200k_base jpn_Jpan 19837 5249 21613 7082 38 7069 2282
PAIR_GROUP o200k_base jpn_Jpan 2052.0 10485.0 11969.0 15852.5 11827.0 3706.5 -306.0 13861.0
PAIR_COVERAGE o200k_base arb_Arab 24625 4393 30005 11216 2174 11205 8770
PAIR_GROUP o200k_base arb_Arab 5900.5 -2239.0 4175.0 11659.5 3153.0 7373.0 -644.0 10431.5
PAIR_ASM recognized_scalar_to_pair_raw conditional_jumps 60 u16_loads 2
cl100k_base PAIR_TABLE 102 90 38 5254 7168 17280 22656 1983694 18273
PAIR_COVERAGE cl100k_base eng_Latn 15506 3210 13714 10 2 10 0
PAIR_GROUP cl100k_base eng_Latn 838.0 101.0 854.0 939.5 806.0 121.0 -101.5 -2406.5
PAIR_COVERAGE cl100k_base zho_Hans 14594 5947 16240 5179 56 5173 4358
PAIR_GROUP cl100k_base zho_Hans 2347.5 5629.5 7693.0 7815.5 7042.0 -3.0 -646.5 10378.5
PAIR_COVERAGE cl100k_base jpn_Jpan 19837 7203 21616 7082 38 7072 2283
PAIR_GROUP cl100k_base jpn_Jpan 1895.5 9425.0 11183.5 16223.5 11475.0 4949.5 308.5 12856.0
PAIR_COVERAGE cl100k_base arb_Arab 24625 9602 30251 11345 2174 11334 10332
PAIR_GROUP cl100k_base arb_Arab 6493.0 3748.5 10154.0 14109.5 10132.0 4203.0 516.5 12808.0
o200k_base PAIR_TABLE 118 106 49 9578 7168 23360 31104 2080311 24876
PAIR_COVERAGE o200k_base eng_Latn 15506 3187 13684 10 2 10 0
PAIR_GROUP o200k_base eng_Latn 815.0 -52.0 928.5 1002.0 869.5 158.0 92.5 -2147.5
PAIR_COVERAGE o200k_base zho_Hans 14594 3988 16231 5179 56 5171 4353
PAIR_GROUP o200k_base zho_Hans 2195.5 5553.0 8071.5 7337.5 7517.0 -598.0 -792.5 10585.5
PAIR_COVERAGE o200k_base jpn_Jpan 19837 5249 21613 7082 38 7069 2282
PAIR_GROUP o200k_base jpn_Jpan 1764.5 10262.0 11991.5 16050.0 11523.5 3997.5 -133.0 13909.0
PAIR_COVERAGE o200k_base arb_Arab 24625 4393 30005 11216 2174 11205 8770
PAIR_GROUP o200k_base arb_Arab 5922.5 -1844.0 3950.5 11602.5 3266.5 7737.0 -851.5 9943.0
```
