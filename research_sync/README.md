# Exact Block-Local BPE Synchronization & Four-Tier Adaptive-Halo Encoding

> **Correctness erratum (2026-12-08, implementation 3166293).** The full-ordinary universal claim for o200k Rule B is falsified. Split `a猫亚洲AVx` after `猫`: the raw gate accepts, but ordinary IDs are [64,48091,6199,5345,87] whole and [64,48091,193819,87] split. Restarting the regex changes a later piece. With ASCII zero padding to 32,768 bytes and cut 2,048 this is also a scheduled native cut. Treat the affected parallel/CDC timings as panel observations, not a generally exact encoder. The raw overhang result has a separate contract. New exact-edit experiments must keep the ordinary regex semantics and check all IDs, including this witness.

Research suite on branch `bpe-overhang-sync`, adhering to `BPE_RESEARCH.md`.

## Scope & Scientific Distinctions

- **Proved mathematical results** (conditional on isolated canonical tokens and pairwise composition, verified for all 100,256 tokens of `cl100k_base` and 199,998 tokens of `o200k_base`):
  1. **Theorem 1 (Markov Overhang Interval Collapse):** In the block-local context-free path space $\mathcal{P}(B)$, all overhanging left tokens sharing proper suffix $s = B[0:j]$ and all overhanging right tokens sharing proper prefix $p = B[k:|B|]$ collapse without loss of exactness into existential predicates characterized by intersections of fringe-coordinate intervals:
     $$\neg\Phi_L(s, v) \iff Y[v] \in \mathcal{F}_L(s) := \bigcap_{u \in S_L(s)} \mathrm{Incomp}_R(u), \qquad \neg\Phi_R(u, p) \iff X[u] \in \mathcal{F}_R(p) := \bigcap_{v \in S_R(p)} \mathrm{Incomp}_L(v).$$
  2. **Theorem 2 (Adaptive-Halo Reversed-Prefix Soundness — Tier 0 & Tier 1):** Walking $\mathcal{T}_{\mathrm{rev\text{-}pref}}$ leftward from $c-1$ up to first trie miss $\ell^* \le H_{\max}$ (with overflow bit at $H_{\max}$) bounds all possible crossing dictionary tokens to the subset of visited proper-prefix nodes, each linked directly to its forward-trie node in $\mathcal{T}_{\mathrm{fwd}}$. When no linked forward walk crosses $c$, cut $c$ is a universal $\forall u, v$ raw-BPE boundary. For any regular pretokenization piece $P$, inserting such a universal cut $c$ inside $P$ satisfies $K \subseteq P \cup \{c\} \subseteq T$ (`bpe-barrier-interval`), preserving full ordinary tokenizer IDs bit-for-bit.
  3. **Constructive Impossibility on Homogeneous Runs:** When $\mathcal{P}(B)$ admits crossing witnesses for every interior cut $c \in (0, |B|)$ (e.g., long space runs `b" " * N`), no context-free local inspection of $B$ can certify an exact cut; Tier 3 speculative chunk encoding with exact `compatible(u, v)` bilateral seam widening restores 100% exact global output.
- **Empirical observations vs. native speed claims:** All probe counts, byte-span reductions, and $>800,000$ token-ID equality checks below are exact Python algorithmic measurements against native `tiktoken 0.12.0`. They establish algorithmic work and parallel-span bounds, **not** native C++/Rust wall-clock throughput claims until ported into the `strong_baseline` Rust harness.

## Scripts & Archived Results

- `overhang_collapse.py` -> `overhang_collapse_results.json`: Exact $\mathcal{F}_L(s)$ and $\mathcal{F}_R(p)$ interval collapse across all proper suffixes/prefixes of `cl100k_base` and `o200k_base`, with 16,000 independent `tiktoken` pairwise checks (0 errors).
- `sync_coalescence.py` -> `sync_coalescence_results.json`: Exact Tier 2 forward/backward reachability on `python_code`, `chinese_utf8`, `japanese_utf8`, `arabic_utf8`, and `periodic_stress` ($W \in \{16,24,32,48,64\}$), with 10,360 positive context checks and 173 constructive negative crossing witnesses verified against `tiktoken` (0 errors).
- `tiered_sync_encoder.py` -> `tiered_sync_results.json`: Full Four-Tier (`Tier 0` 8-KB 2-byte bitmap -> `Tier 1` linked reversed-prefix trie -> `Tier 2` $\Phi_L/\Phi_R$ DAG -> `Tier 3` speculative `can_join` seam repair) parallel chunked encoder across 180 KB Python stdlib, 90 KB multilingual CJK/Arabic, 110 KB adversarial mixed stress, and full-ordinary long CJK clauses (0 ID errors).
- `stateless_edit_eval.py` -> `stateless_edit_eval_results.json`: Seam probe quantiles (P50/P90/P99) and head-to-head localized edit comparison between full re-encoding, stateless Tier 0+1+2 universal-cut resynchronization, and stateful indexed `can_join` widening (400/400 exact ID matches).
- `full_tokenizer_sync.py` -> `full_tokenizer_sync_results.json`: Full-ordinary-tokenizer (`Regex + BPE`) local synchronization certificate $\Psi_{\mathrm{full}}$ (`Rule A1/A2` regex resets + `Rule B` intra-piece `\p{Lo}` Tier 0/1 universal cuts) verified across 26,232 adversarial fuzz splits (0 errors) plus **Stateless Exact Tokenizer-CDC** (99.93% byte reuse under 51-byte prefix prepend at byte 0).
- Native pure-Rust multi-core & CDC benchmark harness: `../encoding_probes/parallel_sync/` + `../.github/workflows/bpe-parallel-sync.yml`.

## Reproduce

```bash
python research_sync/overhang_collapse.py --verify 4000
python research_sync/sync_coalescence.py --blocks 40
python research_sync/tiered_sync_encoder.py
python research_sync/stateless_edit_eval.py
python research_sync/full_tokenizer_sync.py
```
