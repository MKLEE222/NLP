# State-first one-byte boundary guard

This adds a Python work-count probe to the raw-byte lazy cut solver from
`a7cd59184f6a3b04629816d4338d13b7f096f3a3`. It compares the same greedy
reference and longest-active-token scan with the one-byte guard off, used on
all eligible outer queries, or used only before creating the first search
state for the right cut. All use the same singleton/end-of-piece shortcut.
The guard only certifies the absence of early boundary elimination. A set
bit returns control to the original cut query; it does not reject a token.

For each matched token w, take the union, over its suffixes u, of leading
bytes of canonical right operands v for which the merge (u,v) has rank
strictly less than that of w. Because w starts at a final cut, any active
competitor reaching across its right edge starts inside w. At an equal
rank the competitor would start no earlier and cannot beat w's
(rank, start); otherwise a strictly lower-rank competitor sets the bit.
The sparse build retains the minimum rank for each (u, initial byte).
The state-first arm checks only when the existing death/order state
has not been created; it does not mark a boundary as permanently surviving
merely because the guard passed at one rank.

Per vocabulary: 128 ASCII nonlookup identifier pretokenization pieces,
16 raw 256-byte Python source chunks, 12 synthetic repeat strings. Source:
the four Python 3.12.16 stdlib files specified by static_cut; fixed seed
70613; same order for each arm. All 312 vocabulary/input pairs pass full ID
checks in all 3 arms, and all recorded finite cut deaths match the literal
greedy reference. This is a new small diagnostic panel, not a rerun of the
reported 512-identifier panel or a native timing experiment.

- Identifiers, cl100k: 229 -> 162 mask checks by gating on cold state; 340
  of 345 previously saved left/right index probes retained.
- Identifiers, o200k: 239 -> 154 mask checks; 145 of 149 saved probes retained.
- Repeats: no index or heap work saved under either vocabulary. In cl100k all
  109 clears in the ungated guard were on reused search/death state.
- Raw layout vs. interned: cl100k 3,208,192 -> 361,984 bytes (5,046 distinct
  masks); o200k 6,399,936 -> 608,060 bytes (6,502 masks). The narrower layout
  uses 2 bytes per rank and 32 per distinct mask, excluding alignment and
  the existing trie. No native cache or throughput claim follows.

Reproduction (with Python 3.12.16 and regex installed):

```sh
work=$(mktemp -d)
tar -xJf encoding_probes/lazy_cut/probe.tar.xz -C "$work" lazy_cut.py
tar -xJf encoding_probes/static_cut/local_probes.tar.xz -C "$work" cut_program.py
PYTHONPATH="$work" python encoding_probes/cold_boundary/cold_guard_probe.py \
  /path/to/cl100k_base.tiktoken /path/to/o200k_base.tiktoken
```

The official rank file hashes are checked by the script. The JSONL contains
raw counts and the mask layout calculation.
