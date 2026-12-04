# Integrated exact viewer: frozen development protocol

Parents: cross-stage viewer experiment fefa50d0d19dd6212550513ae165695c279d30a8 and Scan1 source 843db22f77093d20786d0f8cac8091413351ccd6 (piece kernel, guard and one-pass checkpoint placement). Prior runs 47264066320 and 47266348132 are separate evidence. Do not multiply their acceleration ratios.

## Exact contract
All arms receive only the new full JS string (snapshot interface). They return fresh full ID arrays, name, count, and every upstream display segment with absolute token indices; no patch-only output, caller-owned mutable records. Reference is the pinned dqbd/tiktokenizer implementation and tiktoken npm 1.0.15 encode(text,"all"). All output equality checked outside timing for every snapshot and stress case, including caller mutation. No oracle data used in candidate. Browser rendering is not included.

Native path is tiktoken 0.12.0 commit 97e49cbadd500b5cc9dbb51a486f0b42e6701bee, built as in-process Node N-API addon. Scan1 port preserves its actual guard, long-piece cache and scan-based checkpoints, uses UTF-8 byte coordinates rather than Python scalar offsets and keeps native ID state. Only snapshots containing "<|" (covers the pinned special strings) or malformed UTF-16 fall back to actual WASM all-mode; reset native state on fallback. All aligners retain the prior conservative BOM/replacement/UTF-16 fallback. Native and WASM versions may differ on Unicode; if any official ID differs, the experiment fails, not silently patches it.

## Cross-stage certificate
At an edit, strict stable checkpoints surround the changed text. Old IDs outside the replaced window survive. Let old interval [t,u) and new interval [t,v) be in token indices. The update certifies at least p=t and s=oldLen-u equal ID flanks. Optionally compare only replaced old/new ID slices to extend the certificate without overlap. Identical snapshot certifies all prefix IDs. The counts are content equality, not provenance; they need not equal the globally maximal LCP/LCS when repetitive text crosses a splice. The display algorithm still requires an ASCII grapheme reset inside these flanks, and can rescan a larger middle if needed. Correctness audit checks the certificate's actual disjoint equal slices, not that it guesses a minimum change set.

## Eight controls
- wasm_cursor: cached optimized upstream viewer, full WASM encoding.
- wasm_join and wasm_delta: prior strongest static and dynamic viewer arms.
- native_join and native_delta: same pinned native core, no incremental indexing.
- scan_join: native Scan1 with static boundary intersection.
- scan_delta: native Scan1 plus previous Delta (full ID matching), no hint computation.
- scan_hint: same native Scan1 and Delta, compare only local replaced ID slices in native kernel and use the emitted certificate.

The complete ID arrays are still materialized across N-API; previous ID copies remain in both Delta arms for this paired experiment. All methods use the same bounded alignment byte cache and WASM token-byte decoder. Include initialization, snapshot comparison, index maintenance, native binding conversions, ID copies, hint production, fallback, and full display materialization. Vocab model preparation separately reported; shared immutable model per vocab. Five seeded shuffled rounds, fresh index and viewer state each session; record first request, total, P50/P95 and actual window bytes / ID counts. No timing of reference generation. No external process or IPC during requests.

## Workload and gates
Pinned josephg/editing-traces 762fa6c51605c88a05ebe5c4b9d4540caca30b97. Rust code, blog, JSON CRDT blog and patch: two 16-consecutive-patch sessions at 2/5 and 3/5 of each history. Replay code-point coordinates and check end content. New session positions but previously used projects, not independent project confirmation. Separate deterministic Unicode, special-token, no-op, empty and repeated-long-piece stress. Three runners. Exact full output is mandatory. Integrated candidate must beat fastest full control by >=1.10 in every real cell; direct certificate must beat scan_delta by >=1.10 in every real cell for promotion, and report >=0.95 no-cell-regression gate separately. Negative or mixed results preserved; no retuning on panel. This tests an application composition and the certificate transfer mechanism, not general BPE novelty. Report limits: current native/WASM interface differences, fallback coverage, no browser render, no independent project holdout, and no memory profiling in this first integration. No text or rank data committed.
