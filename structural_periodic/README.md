# Exact periodic raw-BPE queries by repeated recurrence state

The six frozen independent-block configurations were reproduced by
[Actions 47302098532](https://github.com/MKLEE222/NLP/actions/runs/47302098532).
Each JSON matches the corresponding archived JSON byte for byte. The
new probe is separate and does not modify those experiments.

Fix a raw-BPE dictionary with canonical-token and pairwise-composition
properties. Fix a periodic input *given by* a primitive byte motif of
length p, a starting phase j, and a length n; this is not automatic
detection of periodicity in an explicit string. Use no pretokenizer.
Let f_j(n) be the first ID of the canonical output (empty at n=0).
All viable initial tokens of byte length d match the motif at j;
the list of matching candidates depends only on phase. A candidate
is the first token precisely when d<=n and either d=n or it can be
adjacent to f_{(j+d) mod p}(n-d). Necessity follows by truncating at a
canonical boundary; sufficiency follows by composing compatible
canonical tokens. Determinism gives a unique first ID. This is a
specialization of suffix-first dynamic programming, not a new general
BPE recurrence.

Let M be the longest token matching any motif phase. Once n>=M,
the *same* update rule computes the next vector of first IDs from the
last M vectors. Exact equality of two M-vector states is therefore a
certificate of repetition for all future lengths. Checking just one
equal first-ID vector is insufficient. This is a finite-state argument,
not a useful polynomial bound on when a repeat must be detected.
The probe aborts extended queries if a cycle has not been observed
within the fixed limit; it does not extrapolate from approximate matches.

In the repeated region, generating the next ID is deterministic on
(phase, remaining length mod certified period). On revisiting a state
with a smaller remaining length, the intervening emitted ID word can
be repeated as long as the whole next cycle stays in the certified
region. Preserve a finite lead and exact terminal tail. For a fixed
motif and dictionary after certification, the number of token steps
needed to produce this compressed response is bounded independently
of n (apart from the bit complexity of outputting a repeat count).
Explicitly materializing all IDs still costs at least the number of IDs.

All 32 motif/vocabulary combinations (16 constructed motifs) settle
to period 1 in the **length-indexed table**, after computing through
at most length 276. The output phase walk can still cycle through
several IDs. This is consistent with bounded right lookahead for proper
dictionaries in [Formalizing BPE Tokenization](https://doi.org/10.4204/EPTCS.388.4).
It does not bound left-context propagation: see
[The Left Ripple of Byte-Pair Encoding](https://arxiv.org/abs/2611.13061)
for that different question. Finite-state models and prefix/suffix
computations also have direct precedents; the probe investigates the
constructive compressed-output query on production vocabularies.

1,199 exact comparisons with tiktoken's raw encoder across motifs,
lengths and phases, including lengths 2,048, produced no differences.
For 82 queries of length 10^12+17 the exact cycle certificate and
per-chunk byte/length checks were used; the full vectors were not
expanded or compared with native. The largest symbolic answer stored
19 IDs and integer multiplicities. For the cl100k space example the
representation stores four IDs for 7,812,500,001 explicit IDs; for
o200k it stores three. Sizes here count stored IDs only, not dictionary,
compiled table, bytes, or measured CPU time. No arbitrary-text,
regex-interface, throughput, or universality claim.

Reproduce with Python 3.12 and tiktoken==0.12.0:
```sh
python -B structural_periodic/length_cycles.py --out /tmp/periodic_results.json
```
The next open question is compositional, rather than a speed benchmark
on an already periodic input: how much of a periodic interior can be
kept exact between arbitrary prefix/suffix bytes or after a defect,
and which phase states have to travel across a join? This remains
separate from the independent-block common-cut method.
