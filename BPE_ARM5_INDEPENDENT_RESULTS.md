# Arm 5 independent English confirmation results

[Actions run 48755519013](https://github.com/MKLEE222/NLP/actions/runs/48755519013) passed both jobs. Benchmark `d427f43fe708ad3dc1a572786ce1eb11f35dda55`. NLTK Gutenberg pinned at 5f09e470fe339e1a119dd174ca284129a3c7a5bb. Eight prose works with two disjoint approximately 4 KiB excerpts each. Both runners reused the same texts, with 19 independently ordered paired rounds per window. Raw endpoints and pattern IDs were checked in the candidate and same-source scalar specializations against the pinned native matcher. All three arms emitted identical complete owned IDs. The original dense A and same-source scalar S are separate controls.

| Vocabulary | C−A runner 401 / 973 (ns) | C−S runner 401 / 973 (ns) | Works faster on both jobs vs A / S |
| --- | ---: | ---: | ---: |
| cl100k | +1683.0 / +1621.0 | +1648.0 / +1604.0 | 0/8 / 0/8 |
| o200k | +1522.5 / +1544.0 | +1553.25 / +1265.25 | 0/8 / 0/8 |

Take paired round differences, medians by excerpt and then work and across works. Positive means arm 5 C slower. Across 16 excerpts and in each runner/vocabulary combination every excerpt-level paired median favored A over C, and S over C. All 16 work/vocabulary pairs favored both scalars on both runners. Summed scalar transitions across the actual excerpts still fell from 96,737 to 68,077 (cl100k) and 96,427 to 67,767 (o200k), approximately 30% on both. Thus the reduction in work carries over, while the prior FLORES warm full-output win does not carry over to this independent English source. Do not advance arm 5 as an English default. Keep A. Warm timing excludes table construction, and the eight prose works are the unit of corpus replication; runner and excerpt repeats do not add independent works.

Group lines: C−A, C−S, S−A (ns), A/C and S/C paired ratios, then work wins against A and S.

```text
job benchmark (401) 149881830650
ARM_GROUP cl100k_base 1683.0 1648.0 227.5 0.9632342776292919 0.9637355519720597 0 0
ARM_GROUP o200k_base 1522.5 1553.25 25.75 0.9672753557487233 0.9652837416933684 0 0
job benchmark (973) 149881830979
ARM_GROUP cl100k_base 1621.0 1604.0 90.75 0.9632658775916423 0.9642220617744255 0 0
ARM_GROUP o200k_base 1544.0 1265.25 343.25 0.966103006576891 0.9740301909686075 0 0
```
