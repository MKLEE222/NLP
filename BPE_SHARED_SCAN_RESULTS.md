# Shared-scan witness result

[Successful run 48726150060](https://github.com/MKLEE222/NLP/actions/runs/48726150060) checked 32 natural FLORES documents per vocabulary. Dense DFA half-match offsets and pattern IDs agreed with the pinned meta regex on every piece, and the explicit trace reproduced the same raw answers including EOF. The probe inspects ASCII lowercase, uppercase, digits, spaces and tabs.

o200k produced a witness in the uppercase class. In Arabic document arb_Arab__064 at byte 1703 (relative to its 32-line document) the run is HK at piece start. In Japanese document jpn_Jpan__064 at byte 1315 the second entrance follows このバンドの運営会社である within its piece. Both entrance states accept the same uniform class scan on HK, traverse at least one non-self-loop transition between them, and end in distinct states. The appended continuation a gives delivered offset 3 relative to the start of HK in both contexts. EOF gives offsets 2 and 0. The two entrances are natural; the common run and suffix are counterfactual for the second entrance. cl100k produced no witness in the tested classes and sampled entrances.

| Language | cl100k self-loop candidates | cl100k extra uniform transitions | o200k self-loop candidates | o200k extra uniform transitions |
| --- | ---: | ---: | ---: | ---: |
| English | 14,618 / 43,182 | 9,799 / 43,182 | 14,056 / 43,124 | 10,361 / 43,124 |
| Chinese | 428 / 32,849 | 383 / 32,849 | 322 / 32,832 | 489 / 32,832 |
| Japanese | 131 / 43,024 | 376 / 43,024 | 102 / 43,029 | 408 / 43,029 |
| Arabic | 60 / 60,410 | 266 / 60,410 | 45 / 59,862 | 281 / 59,862 |

The denominator is shadow byte transitions including lookahead reads but excluding the separate EOF transition. Extra uniform transitions are only an eligibility envelope: adjacent verified runs, two reachable entrances and inexpensive constant-time recovery have not been established over this count. No claim is made about the native meta engine's internal state, C-versus-B timing, or complete ID benchmarking in this probe.
