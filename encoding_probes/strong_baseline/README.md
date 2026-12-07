# Strong BPE baseline attribution on multilingual text

Compare the whole tokenizer and the individual front- and back-end
choices. The result is an attribution experiment, not a claim that the
FLORES translation split is representative of all real workloads.

## Versions and contracts

- OpenAI tiktoken commit `79dc2c0533685b893616c78160b5d9e40876e724`,
  with the real short array / large heap split at 100 bytes. The historical
  0.12.0 release used to export pattern strings had no large-piece heap;
  its kernel is not the one timed here. The exported patterns match the
  pinned source's pattern literals.
- github/rust-gems commit `f8f43ad7e7684dc70575b105e03fb01e3832d28c`,
  stock bpe-openai interface; its verified vocabularies from the built-in
  rank files agree with the official cl100k/o200k hashes. The fast split
  rewrites lookahead using regex-automata and a small lookahead wrapper.
- Our packed-vector cold-cut implementation from `f33814a`, through a
  Rust/C++ ABI. Both our modes use the exact same dictionary-hit bypass
  in the Rust harness as the controlled comparison and only invoke C++
  on misses. The bridge copies all output IDs into the Rust output,
  reuses a C++ output vector, and builds the usual cut-search state.
  This is the implementation-integration cost; the gap is not an isolated
  estimate for FFI overhead or an inherent lower bound on cut algorithms.

Data: DGME/FLORES-200 devtest at `3cb4c84`, English, simplified Chinese,
Japanese, Arabic. 1,012 lines per language, joined in original order into
32 documents (32 lines except the last), preserving newline separators.
All timed modes use the same raw text and complete ordinary token IDs.
Pretokenization and output materialization are included in whole-document
timing; cold start, special-token handling, dictionary construction and
index memory comparisons are outside scope. Hashes in `inputs.sha256`
cover the rank files, data, and patterns. Corpus copies are not included.

Each full stock or controlled arm matched its entire token-ID vector
against the native tiktoken run for every document (256
vocabulary/document cases). The two pretokenizers also produced
identical piece boundaries for those 256 cases. In total there are
364,095 native reference IDs across the eight vocabulary/language cells.
This equivalence is empirical for this panel; it is not proof for
arbitrary Unicode inputs.

## Reading the controls

| CSV arm | Frontend | Ordinary path |
|---|---|---|
| 0 | stock tiktoken | stock tiktoken |
| 1 | stock bpe-openai | stock bpe-openai |
| 2 | tiktoken regex | shared exact hit; tiktoken on miss |
| 3 | tiktoken regex | shared exact hit; rust-gems backtrack on miss |
| 4 | bpe-openai split | shared exact hit; tiktoken on miss |
| 5 | bpe-openai split | shared exact hit; rust-gems backtrack on miss |
| 6 | tiktoken regex | shared exact hit; precomputed exact miss IDs |
| 7 | bpe-openai split | shared exact hit; precomputed exact miss IDs |
| 8 | tiktoken regex | shared exact hit; our cut solver on miss |
| 9 | bpe-openai split | shared exact hit; our cut solver on miss |

Rows 2–5, 8 and 9 keep exactly the same dictionary-hit branch and output
interface. The stock libraries have their own output allocation and
control flow, so compare the stock modes for deployment and the matched
modes for attribution. Arms 6 and 7 replay precomputed IDs, not a
deployable cache or a mathematically exact bound. Nonlookup raw bins
exclude regex, direct hit probing, and grouping work. They time all
three exact solvers over each length/language/vocabulary bucket with at
least 25 pieces. The same Rust/C++ bridge is retained.

Native single CPU pinned to CPU 2, three process seeds, nine randomized
arm-order rounds. Rust 1.100.1, GCC 14.2.0, Intel Xeon Platinum 8573C.
Throughput is the median ns/byte of repeated whole-document batches;
changes are medians of paired reductions, not ratios of pooled medians.
Bins time ns/piece. Scripts verify that all compared checksums match and
the Rust executable first checks entire vectors. Run
`bash reproduce.sh /path/to/empty/workdir 2` with Rust, g++, ar, Python
with regex, and the pinned dependencies in the provided Cargo.lock.

## Key results

| Workload | Miss bytes (two vocabularies) | Faster split alone (arm 4 vs 2) | Backtrack replacing tiktoken on common fast split (5 vs 4) |
|---|---:|---:|---:|
| English | 8.1–8.5% | 34.1–58.8% less total elapsed | 19.8–25.0% more total elapsed |
| Simplified Chinese | 93.3–94.4% | 3.9–16.3% less | 45.3–55.3% less |
| Japanese | 95.8–96.2% | 3.7–11.4% less | 50.1–56.5% less |
| Arabic | 57.5–93.8% | 13.4–27.6% less | 25.0–38.8% less |

Representative ns/byte medians, all phases included:

| Language | Vocabulary | Stock tiktoken | Stock bpe-openai | Fast split + tiktoken (4) | Fast split + backtracking (5) | Fast split + our cut solver (9) |
|---|---|---:|---:|---:|---:|---:|
| English | cl100k | 57.3 | 33.6 | 22.9 | 27.5 | 58.9 |
| English | o200k | 38.4 | 37.7 | 25.9 | 30.8 | 67.3 |
| Chinese | cl100k | 91.1 | 42.7 | 78.0 | 43.6 | 71.0 |
| Chinese | o200k | 102.2 | 45.4 | 95.6 | 42.6 | 98.0 |
| Japanese | cl100k | 88.6 | 38.6 | 79.0 | 39.2 | 52.1 |
| Japanese | o200k | 100.3 | 40.3 | 95.2 | 40.7 | 69.2 |
| Arabic | cl100k | 81.9 | 37.1 | 59.8 | 37.1 | 51.8 |
| Arabic | o200k | 60.7 | 36.7 | 53.0 | 40.2 | 127.5 |

Observed scope for improving the backtracking call: with the same fast
split/lookup/output path, replacing misses with ready exact IDs saves
roughly 38–42% for English, 84% for Chinese, 85–86% for Japanese, and
69–71% for Arabic. Those are costs removed in a deliberately oracle
intervention, not an engineering gain forecast or attribution to the
priority queue alone. The top-256 miss counts are measured in hindsight
as a workload characterization; any practical cache must use disjoint
warm/train documents and be included as a baseline.

The raw bins sharpen the conclusion: on the shared Chinese/Japanese
pieces, rust-gems generally beats tiktoken within length buckets (not
only because those languages have longer pieces). On Japanese
100-byte-and-up misses there are 185 cases per vocabulary; backtracking
saves 52–55% over tiktoken's large heap, and the current cut/ABI candidate
does not close the gap. The current cut/ABI candidate never beats
backtracking in the pooled paired median of any populated
vocabulary×language×length bucket on this panel. An English short-piece
backend can outperform backtracking at the whole pipeline level, but
raw short English pieces are close; this does not support one global
length threshold for selecting the backend.

## Decision

For one-shot throughput, inherit the two fast-split compositions and
stock bpe-openai as strong controls; keep tiktoken stock to measure
deployment relevance. Do not promote the packed cut solver or continue
tuning heap capacity as the default path. A backend router is an
engineering comparison candidate, not a novelty claim. Any rule must
be fixed on development documents, and beat both fixed fast-split
compositions on held-out documents with identical boundaries, IDs, and
counted branch costs. The oracle is useful for placing work, not ranking
implementations.

For a research claim, seek work removed that the strong backtracker
still performs: e.g. exact resynchronization after a localized edit on
previously tokenized text, with certified retained intervals and the
strong backtracker solving only the remainder. This needs separately
specified prefix-append versus interior-edit contracts and a strong
incremental or standard repair baseline. It must carry full token-ID
verification plus index/update/memory costs, distinguish patch output
from full materialization, and not rely on assuming arbitrary byte cuts
safe. This experiment has not made an edit or worst-case streaming claim.
