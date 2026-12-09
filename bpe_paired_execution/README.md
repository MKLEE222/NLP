# Exact BPE paired execution receipts

Compare flat_fused (strong native backtracking), lean_feed (ICML eager prefix
solve with reduced state writes), and on_demand (same ICML decisions, solve
prefix states on demand). Original icml_flat is a useful optional upstream
control. Never rename icml_flat to lean_feed or the old lazy cut solver to
on_demand.

Use bpe_router_loop/confirmation.json as the document manifest. For each
vocabulary use the same rust-gems pretokenizer in every arm. Separately run:

- cache off: no result cache.
- cache on: forced on for every document, 1024 exact-byte direct slots,
  admission <=32 bytes, cleared at each request. Same slot hash, ID span
  reuse and dictionary bypass across arms. Original 4096-byte threshold
  can be a supplementary replay. It cannot replace either primary condition.

All requests return fresh owned, complete u32 IDs. The audit pass computes
direct-reference IDs and compares every ID and byte span. Receipt digests
must be SHA-256 over little-endian u32 IDs, not a token count. Each piece key
includes document hash, piece ordinal, and both byte bounds. Run once over
identical prepared pieces to isolate kernel work and again through the real
frontend for session timings. Audit instrumentation is kept out of timing.

## Measurement protocol

- Piece work includes result-cache admission and lookup, dictionary bypass,
  raw matcher bytes, distinct prefix states solved and logical candidate /
  compatibility checks. States with no analogue in the backtracking engine
  are null, not zero. State count and matcher scans are separate counters.
- Piece hardware counters come from isolated replay of the same logical
  piece and starting state, only if PMU counts are supported. Restore fixture
  state outside the measured region, use fixed CPU binding, and report
  iterations and counter availability. If too short to isolate credibly,
  report null and measure per-request hardware events separately. Software
  cache misses, address traces and CPU cache counters are different quantities.
- Piece memory reports retained request cache, scratch capacity and owned
  output capacity after each piece. Session memory reports model bytes and
  process peak RSS from a fresh process per arm. Peak RSS and logical bytes
  overlap, and are never summed.
- A session is one fresh process, one tokenizer initialization and an ordered
  set of complete document requests. Each session row reports model build,
  pretokenization, raw/cache execution, ID materialization when independently
  measurable, and total elapsed time. Fused materialization can be null and
  remains inside total. Never sum per-piece microbenchmarks as session time.
  Run paired sessions on the same machine in permuted arm order, with one
  output consumed for every request and with the same retained-output policy.
- Compute benefit on actual raw misses and on matched full sessions. Report
  by vocabulary, language and file, and keep any result claiming a win in
  streaming append outside this benchmark.

## Table generator

Run `python3 join.py receipts.jsonl paired.csv`. It emits one table with
three arm blocks per row. Each JSONL record has `kind`, `run` (paired machine
and repetition identifier), `vocab`, `cache` (off/on), `session`, `arm`,
`ids_sha256`, `io` (owned-full-u32), and `metrics` (object). Piece records
also have `doc_sha256`, `ordinal`, `start`, `end`, and `path` (result_hit,
dictionary, kernel). Session records have `manifest_sha256` over the same
ordered input manifest. Session IDs digest hashes the concatenation of
length-prefixed per-request u32 output vectors, in session order. Provide all
metric keys listed in join.py. Use JSON null only when unavailable or
inapplicable. Requests must emit piece records only in the audit pass.
The generator only validates and aligns receipts and performs no benchmark.

Current status: no aligned three-arm receipts as of this design. Router
receipts contain flat_fused and upstream icml_flat but no lean_feed or
on_demand arm. The Router uses the original threshold and measures fresh
documents rather than total sessions with model build.
