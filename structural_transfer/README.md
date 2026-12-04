# Exact byte-cut transfers and the fixed-endpoint quotient

Companion to d212db370eb38e817e30dd70abaa18505ff05db8. The four
[archived probes](https://github.com/MKLEE222/NLP/actions/runs/47283502457)
succeeded, including residual live-state uniqueness assertions. Each
vocabulary's numeric JSON and stdlib hashes agree with the archives.

## Fixed-text transfer

Fix a complete raw byte string x and its dictionary-matching occurrences.
At the cut j, let the current occurrence be a token that has consumed
at least one byte but may have remaining bytes; include the exhausted
previous token when its end equals j. Emit the ID on the first consumed
byte of a token. All later bytes of that occurrence emit the empty word.
At the left boundary use a separate BOS state.

Use state (b, F_b(t)), where b is the end of the occurrence and
F_b(t) is the set of *matching placed successors at b* compatible with
its ID t. This is a text-relative key, not a dictionary-wide class.
Within the fixed x the residual bytes are x[j:b]. When j < b the next
step consumes exactly the next byte without output, preserving the key.
When j = b it can start exactly the successors in F_b(t), emitting each
selected ID and moving to that occurrence's key. The key therefore
preserves the labelled continuation transition at every byte cut.
BOS chooses a matching token starting at 0. Finish at an exhausted
token at n. Compare with the related established finite-state treatment
in [Tokenization as Finite-State Transduction](https://doi.org/10.1162/COLI.a.23).

Define T(l,r)[p,q] to be the emitted word(s) of paths consuming
x[l:r] between the two cut states. Then T(l,r)=T(l,m) T(m,r)
over word concatenation and alternate-path union. There is no duplicate
ID when a cut passes through a token: rightward continuation emits
nothing. Under canonical-token/pair-composition assumptions, an entry
between fixed quotient states has at most one witness. If the two cuts
are not within the same carried token, prepend a fixed representative
token of the starting state. The accepted continuation, completed
through the last selected token's fixed end, must be the unique legal
partition of those bytes. When consumption never leaves the carried
token, the transition is deterministic. The probe forbids a second
witness (including duplicates with equal output), rather than silently
combining one. Raw encoding is the ground-truth evaluator and is also
used as a slow compatibility-pair oracle in the implementation.

The suffix alone does not define the all-exits interface. In 'aba',
with ab ranked before ba, at byte cut 2 both previous 'b' and previous
'ab' are exhausted. The former cannot select 'a', since b|a would
merge. The latter can, since ab|a is the canonical encoding of aba.

## A stricter but less transferable query

If the right endpoint is fixed to EOF n, any continuation of an
already selected token ending at b must, after consuming x[j:b],
emit exactly F_D(x[b:n]) or reject. Once b is fixed, the only possible
future output is the canonical suffix encoding. It is feasible iff
the suffix is empty or its first token is compatible with the carried
token. Thus for this particular query one can prune dead states and
group the survivors by b. This is **not** a sufficient quotient for
arbitrary right boundaries. The probe verifies the surviving classes
and word values via an independent backward suffix calculation.

## Checks and magnitude

Across 16 fixed 128-byte strings and two production vocabularies:
32 complete raw output checks against tiktoken; 96 interval transfers
checked against a sequential independent propagation from every
admitted source state, comprising 2,917 feasible source/exit pairs.
All one-byte quotient transitions are checked against each placed
representative. Exact EOF acceptance is checked at every interior cut.

In a 128-space string at byte 64:

| vocabulary | placed states | all-exits quotient | feasible EOF remainder classes |
| --- | ---: | ---: | ---: |
| cl100k_base | 3,193 | 112 | 43 |
| o200k_base | 3,096 | 114 | 45 |

Both have 65 distinct residual lengths before EOF pruning. The 43/45
count is for the accepted EOF query only. None of these numbers is
comparable as an optimum to the 2,745 lifted rectangles (a different
relation/size metric) or proof of a runtime improvement. Aggregates
are sums over cuts, not distinct dictionary states. This uses the
same sample construction as the lifted experiment, not held-out data.

The main missing condition for independent block processing is:
how can each block compute those interface classes without using
the shared fixed whole-text occurrence graph? Across other
observables (trace history, other endpoint queries), additional
distinguishing states may be needed.

Run with Python 3.12, tiktoken==0.12.0:
```sh
python -B structural_transfer/transfer_probe.py --out /tmp/transfer_results.json
```
