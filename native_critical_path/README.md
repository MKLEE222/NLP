# Exact single-request BPE: share the output and backtrack scratch

This explores a different cost from split discovery. The tested public files
do not put a single long raw pretoken on the critical path. The strong
rust-gems backtracking engine is kept, while its transient representation
changes. This is a native systems optimization, with a correctness argument
by preservation of transitions; it is not a new canonical BPE semantics or
a new complexity result.

## What changes

After the stock rust-gems pretokenizer selects a piece, the original
backtrack loop builds a piece-local token Vec and visited-position bitfield,
then the document-level collector copies its IDs. The fused loop writes into
the caller's document Vec. A per-piece floor makes previously committed IDs
invisible to predecessor checks and rollback. Piece-relative positions and
token preference order are identical to the original. Up to four words of
visited bits are inline; larger pieces reuse the same scratch allocation,
resetting the relevant bits before each piece. There is no ordinary regex
restart at raw cuts.

A cache whose value is a range in the output can reuse already finalized
tokens without allocating a second Vec for them. An exact byte match on the
whole pretoken, in the same dictionary, suffices; hash collisions only drop
or replace entries. The winning cache variant indexes 1,024 fixed slots
(32 KiB payload on this 64-bit build), for complete pieces of up to 32 bytes
on documents of at least 4,096 bytes. It checks exact bytes even on a hash
hit, and includes both dictionary hits and BPE misses. It is rebuilt per
request. Ownership remains a fresh complete Vec per request.

## Controlled arms

- **tiktoken**: stock encode_ordinary, pinned current array/heap source.
- **rust_gems**: stock bpe-openai encode with backtracking.
- **direct**: the same fast pretokenizer with explicit dictionary hits; raw
  misses use unchanged rust-gems backtracking.
- **memo_vec**: direct plus a conventional per-document map of eligible
  (at least 4-byte) repeated misses, retaining owned ID vectors.
- **memo_span**: same stock raw kernel and admission, map points into final
  output, isolating the span representation.
- **fused** and **fused_span**: shared output/scratch, without and with the
  eligible-miss span map.
- **all_map**: shared output/scratch, hashmap for short pieces before falling
  back to dictionary and BPE. Includes dictionary hits. It is a stronger
  controlled counterpart to the fixed-slot map, not another literature method.
- **flat_fused**: same shared output/scratch and short-piece admission as
  all_map, using exact guarded direct slots (1,024 slots versus up to 4,096
  hashmap entries). Difference includes cache sizing/admission tradeoffs.
- **icml**: fixed ModelTC implementation from the earlier ICML evaluation.
  Same fast frontend and dictionary bypass as direct. It builds its
  normalized vocabulary once, resets state at independent pretokens, and
  delivers all IDs. This measures cold ordinary encoding, not its append
  API, eager streaming, or worst-case tradeoff.

All runtime arms emit fresh complete ID vectors. No repeated-request cache
is retained between copies in the timing loop. Tokenizer/vocabulary setup
is excluded equally; the output, per-request scratch and cache are counted.
Special tokens, streaming latency, patch-only outputs and editor sessions
are outside this contract.

## Panel and checks

The exact byte copies and hashes are in documents.json, selected by filesize
and extension among unmodified Git repository files (including existing
project fixtures), deduplicated before running. Natural reference context
uses 16 unchanged 32-line FLORES blocks and eight full editing-trace terminal
snapshots. Pilot: 48 source files/snapshots. Second iteration: a separate
12-file panel from Markdown-it and Tree-sitter added after freezing pilot,
two process invocations (randomized mode orders) and then all 60 documents
in one further process per vocabulary. No artificial no-space concatenation
was used. These are document comparisons across few project families, not
a deployment-weighted traffic sample or multi-machine replication.

A reference exact-ordinary comparator checks stock rust-gems IDs before a
file enters the performance results. All candidate/control whole IDs must
match the reference there. The executable also tests 1,605 inputs per
vocabulary per process, including seeded mixed scripts, the old o200k Rule B
witness, empty text and long periodic inputs. These tests do not prove
that two independent Unicode regex implementations agree on every input.
The candidate uses the same pretokenizer as stock rust-gems by construction.
Native profile separately times the raw miss sequence and checks for 256+
byte misses, so a long input is not mistaken for a dominant raw pretoken.

Each document, vocabulary and process is its own paired comparison.
Use within-process medians. For confirmation, aggregate the two paired
process ratios per file before taking the median across 12 files; this is
one CPU, not two machines. The "best control per case" chooses the fastest
among stock and strengthened controls per file, a conservative descriptive
envelope that includes timing selection noise; it is not a deployed oracle.

## Reproduce

Rust 1.100.1; stock and paper commit IDs pinned in reproduce.sh. Copy
archives named by the six keys in prepare.py from GitHub codeload at the
specified commits; use the earlier pinned editing-traces and FLORES sources
in documents.json. Run reproduce.sh with a new work directory and one CPU
allowed by taskset. The script hashes selected bytes via exact reproduction
of documents.json, incorporates fused.inc.rs only into a temporary source
copy, uses the checked-in Cargo.lock, and generates complete CSV logs and
a comparison summary. The pilot CSVs are the original ordinary/regex,
per-miss-cache and fusion comparison before the ICML and all-piece controls.

## Results, 2026-12-08

Two process invocations per vocabulary on the 12 new Markdown-it / Tree-sitter
files, pinned to CPU 2, Intel Xeon Platinum 8573C. Ratios are baseline time /
flat_fused time. The count is files with the paired ratio greater than one.

| Baseline | cl100k | o200k |
| --- | ---: | ---: |
| Stock tiktoken | 3.745× (12/12) | 2.189× (12/12) |
| Stock rust-gems | 1.434× (12/12) | 1.387× (12/12) |
| ICML kernel, same fast frontend and complete IDs | 1.161× (10/12) | 1.078× (11/12) |
| Dictionary bypass and stock backtracking | 1.195× (11/12) | 1.170× (11/12) |
| Conventional per-miss ID cache | 1.062× (9/12) | 1.067× (10/12) |
| Stock backtracking with span-valued miss cache | 1.067× (9/12) | 1.025× (7/12) |
| Fused with pre-dictionary all-piece hashmap | 1.117× (10/12) | 1.075× (10/12) |
| Fastest strengthened control per file | 1.030× (7/12) | 1.005× (7/12) |

The weakest comparison is the longest Markdown-it file: 0.755× / 0.783×
against the descriptive best-control envelope. No broad dominance claim.
Against a single controlled baseline, the fixed-slot map is modestly useful
and competes well with the stock cold implementations on the new project
panel. The broad archive replay matched all 4,009,682 IDs (60 files × 2
vocabularies, counting each file/vocabulary once). Every channel in the
measurements validates full-ID equality. The probe also observed zero
full-reference mismatches across its 1,605 regression inputs per vocabulary.

The native profile finds **zero 256-byte raw misses**, across all 120
file/vocabulary cases. Maximum reference pretoken length was 192 bytes.
An internal split fast path is not needed in this panel.

ICML is the remaining substantive competitor: in the broad replay
ICML time divided by flat_fused time is only 0.878 / 0.926 across the
24 public context snapshots or text blocks per vocabulary. It loses
to ICML on all four Japanese, four Chinese and four Arabic blocks
for each vocabulary. On eight editor-end snapshots it instead wins
6/8 and 5/8. Median repeat opportunity among dictionary misses:
0–1% on Chinese/Japanese blocks, versus approximately 55% / 52% on
editor terminal snapshots (same byte input, repeated eligible misses
within a single request). This is a workload signature, not a causal
timing decomposition or a ready-to-deploy router. A useful next
comparison is a lossless selector based on the raw work and repeat
evidence that is available inside a request; assess the same output
contract against both candidates, including selector cost, tail
regressions and fresh workloads. Streaming and arbitrary editing are
separate tasks with different state and stronger tailored baselines.

[Confirmation summary](confirmation_summary.json) · [60-file replay](full_summary.json)
· [Raw v2 CSVs, FILE-delimited](receipts/v2.csv.gz)
· [Pilot summary](pilot_summary.json) · [Pilot source snapshot](receipts/pilot-main.rs)
