# Bounded digit endpoint results

[GitHub Actions run 48718494716](https://github.com/MKLEE222/NLP/actions/runs/48718494716), benchmark commit `1159b003d6f8ddddc1797f426a16e5d4a14f7f17`. Both runner jobs succeeded. They reused the same 32 FLORES documents in two panels; each runs both vocabularies. Full IDs and experimental piece ranges matched, and the 1,600 dedicated edge cases per vocabulary had zero stock/tiktoken differences.

Both general matchers are start-anchored. The factorial varies full match versus half match and the bounded ASCII digit rule. B/D is the speed ratio for adding the digit rule to the current half-match baseline. Ranges span two panels, two vocabularies and two runners, each point the median over four documents.

| Language | Full output B/D | Frontend B/D | Negative full-output interactions |
| --- | --- | --- | --- |
| eng_Latn | 0.9811–1.0103× | 0.9634–0.9988× | 7/8 |
| zho_Hans | 1.0011–1.0180× | 0.9961–1.0161× | 8/8 |
| jpn_Jpan | 0.9991–1.0064× | 0.9986–1.0150× | 5/8 |
| arb_Arab | 0.9889–1.0018× | 0.9816–0.9948× | 8/8 |

The original half-match remains the baseline. English and Arabic lose in frontend-only timing in all eight groups; Chinese complete-output medians stay positive in all eight groups but are small and frontend effects are mixed. Japanese declines 109 of 170 ASCII digit starts because a non-ASCII byte could continue the numeric run before the bound, versus 0 of 102 for English. These are descriptive results. Negative interaction means a smaller absolute savings on half-match, and can include costs and timing variation. Raw paired rounds and per-document counters are in the Actions artifacts. This run fixes the piece cache off and does not measure hardware counters or cold session costs.
