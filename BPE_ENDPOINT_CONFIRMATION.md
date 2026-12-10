# Anchored endpoint confirmation

[Paired runner receipts](https://github.com/MKLEE222/NLP/actions/runs/48588391033). Both runners passed Panel A and completed the predeclared Panel B on separate FLORES dev text. Each panel contains four English, four Chinese, four Japanese and four Arabic blocks. The runners reuse the same input documents. Exact ID and pretoken checks passed.

English cohort median speed ratios across the two runners and two panels:

- half_paper vs original ICML: 1.203–1.281×.
- half_paper vs strongest measured nonanchored baseline per file: 1.169–1.238×.
- lean_half vs strongest measured nonanchored baseline per file: 1.190–1.275×.
- anchored splitter alone vs original splitter: 1.151–1.208×.

Each English cohort is 4/4 against the envelope for both anchored ICML arms on each runner. Pooling would count identical input twice. Other languages do not justify the same effect size. Models are warm, full IDs are owned, and no streaming or memory claim is made.

The matched lean pair holds the encoder and dictionary bypass fixed and uses no result cache in either arm. Its contrast demonstrates that the frontend change survives the stronger inner kernel. Split-only ratios should not be interpreted as an additive fraction of request speedup.

Next test: separate anchoring from the half-only search and from regex cache lifetime. Keep stock versus anchored frontend on independent English prose from a different corpus, use the same lean kernel and a forced-off/forced-on shared cache layer, and add a mixed-script regression panel. Check pretoken partitions as well as IDs. Report boundary-computation work and complete-request paired timing; add cache and model memory measurements before combining with a deployment claim.
