# Boundary consumption results

[Actions run 48732173100](https://github.com/MKLEE222/NLP/actions/runs/48732173100) passed both jobs. Frozen benchmark `87e2ff389eaa60bc91c74a1d30a1f54998a4faa3`. Both jobs replayed the same eight FLORES English documents; order seeds differ. Each document used fifteen randomized rounds per vocabulary. All schedule arms agreed on full IDs and both stored paths agreed on observable endpoints. The raw matcher check also compared endpoint and pattern.

| Job | Vocabulary | Original C−A | Record+immediate C−A | Record+deferred C−A | Record only C−A | Identical replay C−A | Deferred minus immediate gap |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 149803886978 | cl100k | 3549.5 | 3637.0 | 2109.0 | 1917.0 | −5.5 | −1575.0 |
| 149803886978 | o200k | 3505.0 | 3482.5 | 2171.5 | 1812.0 | −3.0 | −1117.5 |
| 149803887541 | cl100k | 490.0 | 210.5 | 3442.0 | 3954.5 | +62.5 | +3415.0 |
| 149803887541 | o200k | 308.5 | 0.0 | 1928.5 | 1944.5 | +25.0 | +2207.5 |

Values are ns per document. Take paired differences per round, median within document, then median across documents. The last column is a paired difference of differences, not subtraction of tabulated medians. Positive C−A favors A. No deferred document-level median favored C (32/32 comparisons positive). The schedule change altered the relative gap in opposite ways between jobs. Recording alone favors A in all four runner/vocabulary group summaries, so the prior ~2% frontend edge under per-piece black-box consumption does not carry over to recording. These results do not isolate machine-level cache effects and do not support prioritizing deferred consumption as the performance fix.

Dense-only construction median 29.39–69.49 ms across jobs and vocabularies. Within the combined build, the separately measured recovery-table phase was 0.97–2.14 ms. Builds were paired in randomized order; this isolates the table phase and differs from the earlier total-constructor timer. It is a warmed in-process build measurement and excludes process startup and vocabulary loading. On this task full output does not repay additional setup against the scalar dense arm.

Raw group summaries:

```text
CON_BUILD_GROUP cl100k_base 29385929 29298479 967520 879890
CON_PAIRED_GROUP cl100k_base 3549.5 3637.0 2109.0 1917.0 -5.5 142.5 -1575.0
CON_BUILD_GROUP o200k_base 55623337 55619832 1709047 1331238
CON_PAIRED_GROUP o200k_base 3505.0 3482.5 2171.5 1812.0 -3.0 -18.5 -1117.5
CON_BUILD_GROUP cl100k_base 36705538 36635757 1185708 596161
CON_PAIRED_GROUP cl100k_base 490.0 210.5 3442.0 3954.5 62.5 -345.5 3415.0
CON_BUILD_GROUP o200k_base 69489259 69466727 2135841 1913256
CON_PAIRED_GROUP o200k_base 308.5 0.0 1928.5 1944.5 25.0 -225.5 2207.5
```
