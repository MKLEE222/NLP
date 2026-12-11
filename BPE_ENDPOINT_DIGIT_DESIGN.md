# Exact BPE endpoint interaction experiment

Measure whether a direct bounded digit endpoint adds value after anchored endpoint search, with cl100k and o200k. The same digit routine is used in both treatment arms.

| Arm | General matcher | Direct digit endpoint |
| --- | --- | --- |
| A | Existing forward search | off |
| B | Existing anchored half-match | off |
| C | Existing forward search | on |
| D | Existing anchored half-match | on |

Use the same lean ICML kernel, dictionary bypass, disabled software piece cache and complete owned ID vector. Compare D to B as the deployment contrast. Compute the additive interaction (B − D) − (A − C) in nanoseconds from paired rounds. Keep stock ICML and rust-gems timings for context. Use the four-language parallel FLORES development panel and both vocabularies. Treat two runner seeds over the same documents as execution replication.

The first implementation accepts an ASCII digit at the current UTF-8 position. Follow the bounded native numeric branch up to three digits. If a non-ASCII byte could continue the run before that limit, decline and retry at the original start. Never move the cursor on a declined probe. Verify the rule and its priority against both pinned vocabulary patterns. Include ASCII and Unicode numbers, mixed runs, whitespace, combining marks, CRLF and EOF. Compare all ordered pretoken ranges and full token IDs to the references before timing.

Report eligibility and successful bypass counts alongside frontend and complete output timing. Short numeric kernels can lose on the entry check. Keep ordinary prose results separate from targeted correctness stress strings. If D loses to B, use the frontend timings and bypass frequency to decide whether the direct rule is worth pursuing. Continuous-letter rules are an independent follow-up after this initial experiment.
