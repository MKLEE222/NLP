# Three exact views of a local raw-BPE endpoint relation

Companion to 0abc9d58ecf0f057b53c650063b03a796a1888c8. Its four archived
JSONs were reproduced byte-for-byte by [Actions 47279741301](https://github.com/MKLEE222/NLP/actions/runs/47279741301).
This separate experiment does not retune those probes.

## Path, token interface, and endpoint quotient

Fix bytes x, window [lo,hi), and canonical raw-BPE with pairwise
composition. The vertices are placed token occurrences (ID, start, end).
Edges are legal adjacencies. A local complete path begins with a vertex
covering lo and ends with a vertex covering hi-1. Let R contain its possible
(start,end) pairs. A fixed pair selects a fixed substring; compatibility
and canonical uniqueness imply at most one path per pair.

Fix a byte c in the window. For a vertex v covering c, let A_v be starts
that can reach v and B_v be ends reachable from v, respecting the window
source/sink rules. Then

    R = disjoint union over v covering c of A_v × B_v.

Each path covers c by precisely one vertex. Prefixes and suffixes meeting
at that vertex can be combined (the graph tests compatibility on edges).
Two different vertices cannot witness the same pair by path uniqueness.
This is a graph separator argument with disjointness supplied by canonical
semantics. It applies at every window byte. A universal placed token is
sufficient for a product, but not necessary. For the sole rule ab -> AB on
abab and window [1,3), starts {0,1} and ends {3,4} combine independently:
AB|a, AB|AB, b|a, b|AB. All paths share a cut at 2; none shares a token.
One rectangle describes R, but any byte-induced partition has two.

Grouping starts that have identical sets of possible ends gives a
different disjoint rectangle partition. Grouping ends by matching
start sets is symmetric. Either can use fewer rectangles than taking
the best byte in the window. A disjoint rectangle partition is a sum of
rank-one outer products of indicator vectors. Hence the rank of the 0/1
incidence matrix is a lower bound on its size. Modular rank over prime
65521 is a lower bound on the real rank; equality with an exhibited
partition certifies optimal rectangle count for this matrix. It does not
certify fewest bits, fastest queries, or a composable state across texts.

Since pair compatibility determines the entire placed occurrence graph
under the same assumptions, R and all these factors are invariant to
semantics-preserving rule reorders. The factors capture endpoint
feasibility. They do not carry the interior paths themselves, and merging
equal rows need not preserve the interface needed to recover a path
across a different or adjacent block.

## Executable diagnostic
Forward and backward masks keep at most L bits per vertex (L=max token
bytes), representing starts/ends. OR is enough for reachability. Count all
byte-partition widths with range additions over each viable token span.
Verify central rectangles are disjoint and total mass is invariant across
all bytes of the window. Compare against independently enumerated DFS
paths on 60 sampled windows including the large periodic examples. The
remaining tests use the masks; constructing occurrences and checking
compatibility here are not free. No throughput, parallel-span, or
production-pretokenizer claim.

The raw-byte examples are 32 old standard-library windows each of code
and docstrings plus 8 synthetic periodic inputs per vocabulary, five
window centers and three radii. At radius 32 the ordinary sample has
640 windows; every endpoint relation needs one rectangle although one
window has 528 feasible paths. At radius 4, 259 of 640 ordinary windows
have a product but no universal token. In a periodic space-run window
with cl100k radius 32, there are 5,945 feasible pairs/paths. The center
byte induces 1,634 rectangles, the best window byte 466, and quotienting
ends or starts by their endpoint sets gives 65 (the smaller of the two
constructions). Modular rank is also 65, certifying optimal disjoint
rectangle count for R in this one case. This is not an independent
corpus or an unbiased estimate of those frequencies.

Run (Python 3.12, tiktoken==0.12.0):
```sh
python structural_composition/endpoint_rectangles.py --out /tmp/endpoint_rectangles_results.json
```

## What remains open
* **Composition:** find which additional states or witnesses make an
  endpoint quotient exact under concatenation, including crossing tokens.
  Compare with token machines and products in
  [The Left Ripple of Byte-Pair Encoding](https://arxiv.org/abs/2611.13061)
  and with [BPE tokenization DFA](https://arxiv.org/abs/2405.07671).
* **Representation:** separate the representation of an endpoint relation
  from the representation of the full canonical map. Small rectangle
  count at a fixed x does not imply small dictionary-wide transducer.
* **Solving:** if sufficient interface states can actually be computed and
  composed cheaply, test independent block composition and adaptive
  synchronization. Those are separate tests from dynamic editing and
  from finding a better equivalent priority schedule.
