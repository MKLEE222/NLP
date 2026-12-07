# Static cut-death program for BPE encoding

One exploratory encoder following BPE_RESEARCH.md. Not a new main line, a speed claim, or an assumption that all further research must use cut programs. The earlier subtree survival criterion and cut projection in bpe-math-repro motivate this direct construction.

## Derivation

Raw byte-rank BPE, distinct token spellings/ranks, singleton byte coverage, greedy smallest rank and leftmost occurrence on ties. Require each nonbyte vocabulary spelling to encode to its own ID in isolation, with all internal merges strictly earlier in rank than its final merge. The probe checks this for every nonbyte token of both official dictionaries. For each t store its isolated final split s(t). For an occurrence x[a:b]=t, define e=(a,c=a+s(t),b,r(t)), ordered by the key p=(r(t),a).

Restriction lemma: before either endpoint of an interval is erased, all merges inside it are exactly a prefix of the isolated greedy trace, since outside merges do not alter inside candidates or their relative priorities. Thus any actual occurrence has its canonical final split and lower-ranked child merges. The global event keys cannot decrease: after a merge any newly enabled adjacent merge has the newly created token as a child; its rank is strictly greater by restriction and the isolated-token hypothesis. Existing candidates were already ordered. Equal-rank occurrences use their original left positions.

For an occurrence e, at its key p, if both outer cuts survive, its interval has evolved independently; its two canonical children must already exist (otherwise an earlier internal greedy event is still eligible). Its internal root cut remains alive until p. So it executes. Conversely an actual merge requires both endpoints alive. If tau(i) is the actual key erasing cut i, or infinity, this gives
    active(e) iff p(e) < min(tau(a),tau(b)).
    tau(c) = min { p(e) : root_cut(e)=c, active(e) }, empty minimum=infinity.
Each cut has at most one active erasing event. The system is well founded when evaluated as queries "is cut i erased strictly before key p?", which recurse only to smaller keys. Final surviving cuts recover exact token IDs by dictionary lookup.

Two actual solvers:
- ranked: enumerate all matching nonbyte token occurrences using a dictionary prefix set; sort event keys and keep only a cut array. Skip a candidate if its central cut is already dead; explicitly assert at least one outer cut is also dead in that case.
- demanded: use the same static occurrence lists sorted separately per central cut. Evaluate before(c,p) recursively with cached first successful event and a monotone tested-prefix cursor; no global event sort or active adjacency/merge queue. Test all final cuts in left-to-right, right-to-left, and seeded shuffled order. Recursion strictly decreases keys, so a nested request cannot require the currently unresolved entry of its own list. Compare all output IDs and exact erasure keys to independent literal greedy reference. Total tested candidates for full output equal ranked with central-cut skip; not a claim of lower total work than ranked. Both still enumerate every occurrence.

For L=max token bytes, at most n(L-1) occurrences; prefix scanning, sorting, recursion, and output materialization all have costs. The recorded static gate depth counts a particular NOR/OR prefix circuit, not a tight parallel span or a latency measurement. In particular the periodic group has gate depth up to 1050 and recursive stack up to 384 on 384-byte inputs. No claim of universally shallow dependence.

## Completed local evidence

Python 3.13.5, regex 2026.5.9. Four toy rank dictionaries, all nonempty binary strings of lengths 1..10: 8184 inputs and 65552 internal cuts. Official cl100k_base and o200k_base: 299742 isolated nonbyte canonical roots checked; 3678 input/vocabulary combinations, 47006 internal cut keys compared, exact IDs and event keys for all four evaluation orders. All assertions pass, including the stronger dead-target assertion in ranked. Vocab SHA256s pinned in script. Regex groups use copied ordinary patterns and 1600 sampled piece occurrences per vocab from four installed Python stdlib files; input file hashes recorded. The 2963 direct-vocabulary-lookup pieces are separate because native BPE can bypass the merge kernel for them. Nonlookup sample 237 pieces. Raw code chunks are 64 256-byte excerpts; token concatenations, periodic and multilingual cases are constructed stress, not independent real corpus evidence.

Group / cases / potential occurrences / tested occurrences / actual merges:
    regex_nonlookup       237     2990   2381   1238
    raw_code_chunks        64    43555  22225  12578
    periodic               48   121851  19230   6629

The static representation eliminates mutable token adjacency, but candidate enumeration is substantial and test counts can exceed actual merges. Even though the update condition is only two outer cuts, this is not an operation-count comparison against an optimized native encoder. No timings, no claim of stronger performance or general novelty. Full tokenizer pretokenization, direct lookup, special-token contract and native validation are not established by this raw-kernel probe. The actual production reference used here is literal Python greedy on the rank files, not native tiktoken. The ordinary regex samples are pieces only, not a tokenizer end-to-end benchmark.

The result suggests a concrete encoding question: can candidate generation itself be avoided or reduced, e.g. by retrieving relevant erasure candidates only at a requested cut/priority using dictionary split indexes? It may also be useful to compare to prefix/suffix DP, rather than optimizing this representation by default. Keep the other existing encoding approaches open; there is no forced follow-up.

## Reproduce

local_probes.tar.xz contains the exact completed script, results.json and run.log. Archive SHA256 b51de74cc8a9e1f02522f2c87f041b5cbf92df8f909f0a4482f24d6e2854a7fe, Git blob c4d700b26ffc95f61636b0ed8e30228cc836c84f. Script SHA256 e85897ef2e8cff39b57efa2073f931c880677f31003423211f95f7e8c5e69d19. Results SHA256 496a275a572fe8e0ce48bd80b66e240d04e13f99de9220dfad8cbba417478e0f.

    python -m pip install regex==2026.5.9
    python encoding_probes/static_cut/run.py cl100k_base
    python encoding_probes/static_cut/run.py o200k_base

Fresh output is under cut-program-output/<vocab>/; the archived data is immutable. Run-request.txt change triggers only this two-job workflow, not the old editor benchmark. Local run already completed; GitHub rerun is optional. Earlier branches, frozen protocols and main unchanged.
