# Eager BPE convergence on real edits

This pilot tests the native ICML eager path, including its stable output schedule, against replay from a supplied old suffix. The coordinate-aware bilateral comparator is used as a work counter, not as the denominator of the native timing.

## Frozen inputs and eligibility

- Original ICML crate: `6fcbe980ebb77c0e840169eefe9a368fae547bab`, byte normalization, same cl100k/o200k dictionaries and reference. The native patch only adds an exact equality comparator and a standalone driver. At every byte, call feed and drain the iterator; at EOF follow the upstream tests and feed TokenId::MAX, then drain.
- Editing traces: `josephg/editing-traces@762fa6c51605c88a05ebe5c4b9d4540caca30b97`, all eight top-level sequential traces. Natural: 12 consecutive transactions at each of 1/4, 1/2, 3/4, 288 per vocab. Enriched: coarse local whitespace/nonwhitespace prefilter on single-patch transactions, keep 80 ranked candidates per trace (longest right run up to 64 chars with deterministic tie-breaking); exclude natural transactions; take up to 16 per trace with a certified unchanged suffix of at least 16 bytes inside corresponding actual pretokens. This is a targeted convenience sample, not an estimate of prevalence, nor an exhaustive search for every long edit.
- Only consider a dirty new pretoken whose terminal suffix has exact coordinate provenance and maps to the identical suffix of an old pretoken. Both pretokens must have bytes before the aligned suffix. The full old/new ordinary token stream agrees with stock tiktoken before extraction. Where regex partitions differ, only the matched piece end is eligible; do not restart a regex inside a pretoken. For each eligible pair the bilateral repair receives all edit spans and old token runs. Its piece IDs must match full-reference IDs and its actual raw input intervals are recorded.
- Exact merge point: first equality of all logical queue fields, frontier fields and matcher state after draining. Allocator capacity and absolute input/output positions are irrelevant to the source implementation. Actual point: earliest checkpoint after the last mismatching subsequent per-byte batch or EOF batch on the observed continuation. At exact equality, compare every remaining batch through EOF, then reconstruct the complete new piece IDs using the old output offset and check against reference. The observed continuation is not a universal equivalence test.

## What was measured

1. Natural: cl100k 29 eligible pairs, o200k 25, across 288 transactions each. Just one pre-EOF convergence per vocabulary; two feed calls avoided. The bilateral baseline's raw read union intersected these skippable suffixes by two bytes in total per vocabulary.
2. Enriched: 16 eligible pairs per vocabulary, all ASCII-art punctuation runs from json-crdt-patch (12 distinct old/new byte pairs per vocabulary). All converge before EOF. 1,637 feeds avoided out of 1,780 shared suffix bytes, with 107 feeds avoided at the median. Bilateral raw input intersections sum to 62 unique-position bytes counted per edit per vocabulary, across six pairs; maximum 12. This is an overlap metric, not a claim that a combined repair algorithm removes those calls. The baseline has already skipped most of the same unchanged text. Its counted calls may include whole-slice dictionary hits.
3. Every case with a pre-EOF actual match also had exact state equality at the very same checkpoint, including all 32 enriched vocab/pair observations. This leaves no observed earlier merge point for a quotient to recover **on cases that can skip at least one feed**, under this per-byte output schedule and this panel.
4. Native single-pretoken timing: seven paired rounds, alternate arm order, median per case, two local pinned processes. Excludes old replay, provided checkpoint discovery, allocation of the old record and document delivery; includes eager replay from the beginning of the *new pretoken* to the checkpoint, EOF drain in the control, and full new piece ID construction with copying in the oracle. On enriched cases, full-eager/control vs provided-checkpoint copy path median: cl100k 5.008x/5.074x, o200k 5.625x/5.148x (process 1/2). Do not compare these numbers to bilateral wall time; no end-to-end editable-tokenizer speed claim. Since the strongest baseline leaves little overlap, this result does not justify persistent production checkpoints for these ordinary edits.

## Reproduce

Use a checkout of `MKLEE222/NLP@e857c8e4e49e312896b88d6b2a50d6d1be707e20` as ROUTER. Use `warm_reuse/probe.py` from `MKLEE222/NLP@5de5c95dc56d458c5faa05c0d4cec0011341385c` as the Python module `probe`. Set PYTHONPATH to that module's directory, install tiktoken 0.12.0 and regex 2026.12.6, and supply the pinned original sequential trace directory as TRACE. BUILD and OUT should be absolute, writable directories; use an empty BUILD and create OUT before running.

    bash "$ROUTER/bpe_router_loop/build.sh" "$BUILD"
    python install.py "$BUILD"
    cargo +1.100.1 build --locked --release --manifest-path "$BUILD/probe/Cargo.toml"
    python prepare.py "$TRACE" "$OUT"
    for vocab in cl100k_base o200k_base; do
      EAGER_EDIT=1 EAGER_TIME=1 "$BUILD/probe/target/release/bpe-boundary-baseline" "$vocab" "$BUILD/bundle" "$OUT/$vocab.tsv" 401 5 icml > "$OUT/$vocab.csv"
    done
    python summary.py "$OUT/"*.csv

The per-case receipt CSV fields are trace, cohort, transaction index, new pretoken index, old/new byte length, matched suffix byte length, exact/actual offset inside suffix (exact -1 if absent, actual suffix length plus one if EOF still differs), old/new already emitted IDs at suffix entry, old/new emitted IDs at exact checkpoint, old tail IDs, unique-position bilateral raw-read overlap after checkpoint, bilateral calls and repeated-byte count, full/skip native timing in ns (zero if not timed). Timing receipts are suffixed by process number.
