# G2 · History representation and query closure

[Source and protocol](https://github.com/MKLEE222/NLP/tree/d1d0dec727d80133ff1c2e84bb155d6adb2b8b67/history) · [run](https://github.com/MKLEE222/NLP/actions/runs/48949128769) · [initial generation failure](https://github.com/MKLEE222/NLP/actions/runs/48949027204) (bounded the source clone before the seeded method). Development replay only. All full ID assertions passed. Both jobs report Intel Xeon 6975P-C. Same 32 transfer documents, two vocabularies, nine rounds, no independent text or architecture replication.

[Earlier run](https://github.com/MKLEE222/NLP/actions/runs/48948297776) at 4242d00 generated history_ab from research_bytes_adaptive with a packed emit table. Its forest-only arm wins 54/128 vs dual on that path. Density-A1 dispatches research_bytes_fast. The new run retains that earlier pair and adds a dual clone of the actual A1 method. It stores a (skip, id) pair for every residual prefix and reads that pair during output. The original A1 reads from forest nodes during output. This measures the net change including allocation, early decoding, writes and final reads. Code generation and layout can also affect the gap. No hardware cause identified.

## Time ratios

Geometric mean over documents of median matched round ratios. Above 1 favors the denominator. One cell is one document × vocabulary × job. Official matched here is the extended-crate public API adapter, not the pristine dependency replay.

| Job | Vocab | A1 dual / A1 | A1 wins | official matched / A1 dual | official matched / A1 | A1 dual / Root3 |
|---|---|---:|---:|---:|---:|---:|
|401|cl100k|0.9656|3/32|1.2640|1.2188|1.0213|
|973|cl100k|0.9639|3/32|1.2923|1.2427|1.0217|
|401|o200k|0.9668|4/32|1.1936|1.1481|1.0114|
|973|o200k|0.9642|3/32|1.2170|1.1738|1.0130|

The predeclared positive history-elimination prediction fails in all four cells. A1 wins 13/128; its dual variant wins 128/128 against official_matched. The extra history is recoverable, yet its elimination cannot explain the system lead here. Keep dual as an internal control. Root3 versus dual is a joint change. No default selection from this ablation.

## Residual positions covered

Both runners agree exactly on the following summed counts. No double counting of jobs.

| Vocab | End | +stride 8 | +stride 4 | +stride 2 | All |
|---|---:|---:|---:|---:|---:|
|cl100k|44503|53746|65952|89177|115037|
|o200k|25015|36762|50478|73103|100778|

## Query contract and scope

Fix one independently encoded, byte-normalized piece of n bytes. The forward solver has already computed F[1..n]. Positive skips no larger than their positions give a rooted tree on prefix positions, with parent π(i)=i−skip(F[i]) and root 0. For complete prefix arrays queried at Q, mark the paths to 0, stopping at the first marked position. At each insertion the marked set is ancestor closed: the invariant holds for the empty set and the newly marked path links to an already closed path or to 0. Therefore the marked positions equal D(Q). Discovering the union takes O(|Q|+|D(Q)|) parent probes with constant-time membership (plus initialization). A shared decoded record per marked position suffices; materializing independent arrays still writes the sum of their individual depths. This statement concerns backward recovery after forward computation.

For position i let S_i contain all positive descendant positions including i. Then |D(Q)| = Σ_i 1[Q intersects S_i]. Adding q costs exactly the previously unmarked part of its ancestor path, so marginal work is nonincreasing under set inclusion. For independent inclusion probabilities p_q the expected union is Σ_i (1 − ∏_{q in S_i}(1−p_q)). This is a tree coverage identity, not a BPE novelty claim. Without independence, the indicator identity still holds.

D counts **positions**, not distinct forest IDs or a universal decode lower bound. For n copies of one byte in a dictionary with no merges, the single terminal path contains n positions but only one distinct forest ID. Memoizing by ID could decode once while still writing n outputs. Querying every prefix also need not retain a second history array: it is possible to decode F[i] when queried or emit online. For last-token-only queries the requested positions themselves suffice. Arbitrary byte prefixes here are internal to one fixed piece; tokenizing a truncated document may change regex boundaries.

The untimed probe uses nested Q = {n} ∪ {positive multiples of stride ≤ n}, in order endpoint, 8, 4, 2, 1. It counts actual residual solver calls after direct lookup, short-piece solving and memoization. The probe checks endpoint coverage against emitted ID count and all-prefix coverage against n. Positions reset per invocation. No multi-query execution times are inferred.


Run `python3 analysis/g2_history.py path/to/results-401.zip path/to/results-973.zip` on the two original downloads from this run. The Actions summary includes the primary comparison, with supplemental controls recomputed from raw times.
