# Unified Quotient Automaton, Stratified Vocab Blocks & Smooth Heterogeneous BPE Operators

This experiment tests whether unifying exact DFA frontend minimization, stratified zero-pointer vocabulary/miss representation, and prefix-horizon/two-token exact BPE solving overcomes the microarchitectural branching cliff that limited prior block-batch (`Arm 5`) and UTF-8 pair (`C0`/`C1`/`C2`) prototypes.

## Mathematical Objects & Exactness Invariants

1. **`Q1` Minimal Immediate-Output Quotient Transducer ($\mathcal{M}_P^*$) + Dead-Sink Modulo-Delay Pruning:**
   - Exact incoming-match Mealy equivalence quotient of the pinned 1-byte delayed `regex-automata` DFA, retaining `m_in` on incoming transitions and `m_eoi` on EOI exits while collapsing all dead and no-future-match states (`!can_match_later`) directly to terminal sink `0`.
   - Compresses the alphabet by exact Myhill-Nerode byte equivalence classes `classes: [u8; 256]` into a compact power-of-2 strided `u32` transition table `((pat << 24) | next_q_base)`.
   - Optional calibration sub-variant **`Q1_coast`** applies branch-isolated 8-byte SWAR lowercase continuation only when already inside the absorbing lowercase loop state (`a..=z`). Calibration chooses between `Q1_pure` and `Q1_coast` without peeking at held-out panels.

2. **`Q2` Stratified Representation-Block Vocab & Stack Miss-Memo ($\mathcal{D}_V^* \oplus \mathcal{C}_{\text{miss}}$):**
   - `L = 1`: direct `byte_id: [u32; 256]` lookup (1 KiB).
   - `L = 2`: direct `pair_id: [u32; 65536]` lookup (256 KiB) with exact closed-form Theorem 3a fallback `[byte_id[b0], byte_id[b1]]`.
   - `3 <= L <= 8`: zero-loop `u64` register packing into a flat open-addressed table `short_table` with canonicality flag (`CANON_BIT`), plus exact closed-form 3-byte miss Theorem 3b (`min(rl, rr)` merge check).
   - `L >= 9`: 1-byte L1 horizon guard `max_len_by_first[b0]` followed by a contiguous-arena flat table (`long_arena` + `long_slots`), eliminating double-L3 `FxHashMap<Vec<u8>, u32>` pointer chasing and long-piece misses.
   - `C_miss`: miss-only memoization (`4 <= L <= 32`) separated from single-token hits (`L1` stack array for `< 16 KiB` docs, `1024`-slot vector for `>= 16 KiB` docs).

3. **`Q3` Sentinel-Unchecked Prefix-Horizon `byte_eager` ($\mathcal{K}_{\text{eager}}^*$) & Smooth 2-Token Certificate ($\mathcal{G}_2$):**
   - Theorem 4: At `i = 0` and `i = 1`, `longest_token_node` in `IncBpeTokenizer` requires zero `verify`/`search` checks; combined with 1-indexed sentinel `ws.eager[0] = FOREST_VIRTUAL_ROOT`, eliminates per-byte bounds checks and clear/push overhead.
   - Theorem 5 (`K_smooth_het`): For `4 <= L <= 16` misses, computes `t1 = bpe.next_match(b)` and checks canonical `t2` on `&b[len(t1)..]` in $O(1)$ (`CANON_BIT`) plus `is_valid_token_pair(t1, t2)`. Non-2-token ASCII misses run `t1`-seeded $L$-bounded backtracking (`limit = L`) falling back to linear $\mathcal{K}_{\text{eager}}^*$ on budget exhaustion.

4. **Adaptive-State Extensions (`A1 + A2 + A3`, targeting isolated CJK/Arabic/table weaknesses):**
   - **`A1` State-Ordered Unmasked 16-bit Moore Quotient (`AdaptiveMoore16`) + Machine-Verified UTF-8 `\p{Lo}` Attractor Loops:** Reorders Moore equivalence classes into contiguous bands (`0` dead sink, `1..=P` terminal matching sinks, `P+1..=max_live` live matching states, `> max_live` non-matching live states) using direct `(q << 8) + b` `u16` lookup (zero class table indirection, zero masking) and post-loop `state_to_pat` decoding. When a piece's leading byte enters multi-byte UTF-8 (`>= 0xC2`), verified `bmp_lo_mask` (`8 KiB`) and `utf2_lo_mask` (`240 B`) L1 bitmasks step 3-byte CJK and 2-byte Arabic letters at the stabilized attractor state in 1 codepoint per step.
   - **`A2` Lazy `Dormant -> Active` Miss Memo (`AdaptiveMissMemo`):** Starts unallocated (`0` bytes, `0` memset) until the 4th eligible `4 <= L <= 32` miss, dynamically sizing (`128` vs `512` slots) without hurting `< 4096 B` tables or unrepeated CJK clauses.
   - **`A3` Precomputed Unconditional-Gate & Packed-Emit AC Kernel (`AdaptiveKernel`):** Marks zero-dependency `IncBpeTokenizer` AC states (`verify()` reads zero predecessors) with `gate = u32::MAX` to skip `forest_data` pointer chases during scan and packs `(skip_len << 24) | repr_id` for single-read backward token emission.

## Non-Strawman Baseline & Confirmation Protocol

Every candidate emits 100% identical `(raw_endpoint, pattern_id, piece_end)` and full `Vec<u32>` token IDs verified against pinned `tiktoken`, `bpe-openai`, and `meta::Regex`.
Strengthened same-source controls include `C4_dense_A_backtrack` (prior `shared_batch` fastest English control) and `C5_dense_A_eager` (`DenseA` + piece cache + `c.encoder` + `byte_eager`).
Selection runs solely on Calibration (`24` docs: FLORES devtest + `nbformat/Prism`); confirmation evaluates on four disjoint held-out panels (`68` docs per vocabulary: `confirmation`, `fresh`, `gutenberg`, `wtq_tables`) across two independent `ubuntu-24.04` runners (`401`, `973`).
