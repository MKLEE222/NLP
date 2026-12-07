# Output-directed BPE cut queries and lazy root matching

Follow-up to encoding_probes/static_cut. The question is whether exact encoding needs to decide every actual merge and enumerate every possible occurrence. This is a diagnostic of the BPE encoding kernel, not an editor/UI optimization or a performance promotion. No one candidate is designated the research main line.

## Derivation

Same raw-byte canonical-rank assumptions as static_cut: each vocabulary token has an isolated canonical root, its internal merge ranks strictly precede the root rank, singleton coverage, and ties resolved by leftmost start. For a matched nonbyte token t=x[a:b], event e has key p=(rank(t),a). The prior cut theorem gives active(e) iff p<tau(a),tau(b). If a is a final surviving boundary, tau(a)=infinity, so the only necessary activity query is whether tau(b)<p. Equality with tau(b) cannot occur for this root: its eliminated cut is strictly inside [a,b).

All active occurrences beginning at a are nested; the longest is the final token beginning there. If it were not final it could only grow to the right, because a survives forever. Therefore test matching token prefixes in decreasing length, accepting the first whose outer right cut has not died before p. The singleton is always available. Starting at a=0, induction proves that each selected end is a surviving cut. This is not greedy longest dictionary matching alone. The algorithm needs neither a full cut-death array nor explicit replay of all canonical internal merges, although this prototype allocates O(n) arrays. Recursive before(k,p) uses only lower-priority events and the same monotone cache as static_cut.

## Six paired modes

- eager_all: full occurrence enumeration and all cut queries.
- lazy_all: identical all-cut queries, but candidate discovery is lazy. Index canonical roots by left operand and right-prefix trie. Each prefix has minimum descendant rank. At requested cut match left suffixes and maintain a heap of right-prefix lower bounds and actual terminal events; expand only below the current priority threshold. Events returned in exact (rank,start) order.
- eager_output: same full occurrence rows, but only output-directed queries.
- lazy_output: output-directed queries with lazy prefix matching.
- certified_output: also record accepted actual token spans (laminar). An internal cut of a certified span has its exact death in the dictionary canonical subtree, retrievable by one root-to-cut walk; final boundary certificates bypass queries. The prototype uses sorted arrays for maximal certified spans and counts tail shifts, not a claim of fast interval updates.
- bitmap_output: independent discovery representation with rank postings for left and right canonical operands. Find the longest matched operand on either side of a queried cut. The set of all matching operand types is the suffix/prefix-ancestor chain of this longest match; the union of their postings gives the eligible ranks on that side. A rule matches at the cut iff its rank belongs to both unions. Sparse 256-bit rank blocks are intersected in ascending block/rank order. Each rank determines the root offsets, including the tie key. Cache operand-union masks only inside the current input. No fully precomputed ancestor-union index. Count all mask ORs, block key probes, ANDs, operand scans and cache hits. This is a reduction of occurrence discovery to rank-set intersection, not a proof of an efficient priority index.

The independent literal greedy reference and eager occurrence rows are used only for verification/control, not passed to lazy solvers. All six modes return the exact IDs; full modes verify all death keys, output-only modes verify every explicitly recorded finite death. The eager/lazy all modes and eager/lazy/bitmap output modes must respectively have identical explicit event-loop test counts. There is no timing result. Prefix probes, bit operations, heap operations and event tests are different primitives and must not be summed as equivalent units. Dictionary preprocessing and storage costs are not in the event counts.

## Completed local run

Python 3.13.5, regex 2026.5.9. Both official rank files verified, same 3,678 vocabulary/input combinations as the previous static-cut probe, plus 8,184 exhaustive nonempty strings over four toy dictionaries. All six modes passed. No independent new corpus confirmation.

group / all cut-event tests / output-directed cut-event tests / output-directed + span certificates
    regex_nonlookup           2381     704     698
    raw_code_chunks          22225    3350    3309
    constructed_token_concat 13676     726     720
    periodic                 19230   11244   11244
    constructed_unicode        853      40      40

Reference actual merges / explicit events accepted by lazy_output:
    regex_nonlookup          1238 / 352
    raw_code_chunks         12578 / 1643
    constructed_token_concat 7993 / 324
    periodic                 6629 / 5066
    constructed_unicode       768 / 24

The difference called unneeded_actual_events in the JSON means not accepted in the recursive event loop, not events provably irrelevant to all encoders. Selecting and verifying output roots is separate work. Exact output determination can leave many real internal events implicit. The regex_lookup group is separate because a native encoder may already bypass the merge kernel with direct vocabulary lookup. Raw code chunks deliberately bypass regex, and constructed groups are not real workload estimates.

The lazy solver removes occurrence materialization but still pays for index walks. Example nonlookup group: 4290 full prefix probes versus 5826 output+left+right probes, plus 2548 heap pops and pushes, even though cut-event tests fall substantially. On periodic inputs the lazy prefix probes drop from 229476 to 162272, but this still entails 40179 heap pops; this is not a latency comparison. Span certificates only remove six, forty-one, and zero event tests in nonlookup, raw-code and periodic groups respectively. The 256-bit posting intersection reveals precisely the requested events, but costs 440083 posting-block ORs and 130930 block-key probes on the nonlookup group. It does not remove enough discovery work to establish a win. The index has substantial storage. Neither optimization is promoted.

## What remains open

The exact rank intersection can also be viewed geometrically: reverse the left-operand trie and use the forward right-operand trie. For every rule its two descendant sets define a rectangle of longest matched operand pairs. A matching-root query is a priority-ordered point-stabbing query on these rectangles. In contrast to the earlier fringe witness geometry, these are *potential* root matches and may overlap. The algorithm may need the second, third or later candidate after checking activity. This suggests exploring static rank-successor queries, compressed postings and/or a different direct-output computation; no obligation to optimize this representation if costs remain poor. No claims of theoretical novelty or advantage over native prefix DP. The reference is literal Python greedy raw-byte encoding; full pretokenization/special-token semantics and native throughput remain outside this probe.

## Reproduction

The archived exact lazy_cut.py and aggregate.json are in probe.tar.xz, SHA256 2acaf8a510082bbbd4f457d69c3dd97823593f9b0fa5a69be767840ec676b4aa, git blob d5321056186e7d75487478d9338ac951fbaabfbe. The parent static-cut archive is reused for cut_program.py. The complete per-input results were generated locally; the frozen aggregate includes their SHA256 8072f3626f2b991a25b59764ff6824e27710f7987f01ee8f726fbf5fe70b38ba. The runner regenerates the entire JSON (including each input hash and mode counters), keeps the old aggregate immutable, and verifies all comparable fields when source and environment hashes agree. On environment difference the toy and vocab-wide index statistics still have to agree, and fresh production results remain auditable. The locally delivered complete archive includes both scripts, aggregate, per-input JSON and log. The smaller GitHub archive includes source and exact aggregate, not every per-input row.

    python -m pip install regex==2026.5.9
    python encoding_probes/lazy_cut/run.py

Commit a change to encoding_probes/lazy_cut/run-request.txt to trigger a rerun (or workflow_dispatch when available). Earlier branches, main and frozen protocols are untouched.
