# Native Parallel Synchronization & Stateless Exact Tokenizer-CDC Probe

Only cl100k results are reported here. The o200k Rule B parallel and CDC results have been withdrawn.

Pure-Rust native benchmark pairing the local full-tokenizer synchronization certificate
$\Psi_{\mathrm{full}}$ (`Tier 0` 8-KB 2-byte bitmap + `Tier 1` flat CSR reversed-prefix/forward
linked tries + regex reset guards) with the pinned `bpe-openai` (`rust-gems` `f8f43ad7`) and
`tiktoken` (`79dc2c05`) engines from `encoding_probes/strong_baseline`.

## Experimental Controls

All timed arms preflight **100% full `Vec<u32>` equality** against stock `tiktoken::encode_ordinary`
before timing, and every timed call allocates and returns a fresh, complete, independently owned
`Vec<u32>` of the entire document's token IDs.

### 1. Single-Document Multi-Thread Scaling (`parallel` mode)
Evaluated on 4x-concatenated FLORES-200 documents (`eng_Latn`, `zho_Hans`, `jpn_Jpan`, `arb_Arab`)
plus continuous unspaced CJK passages (`zho_Hans_unspaced`, `jpn_Jpan_unspaced` — testing
**intra-piece** `\p{L}+` parallelization where inter-piece regex boundaries are absent):

| Arm | Description |
|---:|---|
| `0` | Stock `tiktoken` (`1` thread) |
| `1` | Stock `bpe-openai` (`rust-gems` fast split + backtracking, `1` thread) |
| `2` | `psi_sync_1t` (`1` thread chunked via $\Psi_{\mathrm{full}}$ — isolates boundary-finding overhead) |
| `3` | `psi_sync_2t` (`2` threads via `std::thread::scope` + $\Psi_{\mathrm{full}}$) |
| `4` | `psi_sync_4t` (`4` threads via `std::thread::scope` + $\Psi_{\mathrm{full}}$) |
| `5` | `rule_a_only_4t` (`4` threads with `Rule B` intra-piece BPE sync disabled — isolates `Rule B` necessity on unspaced CJK) |

### 2. Stateless Exact Tokenizer-CDC Incremental Updates (`cdc` mode)
Evaluated on a ~550 KB combined multilingual FLORES document (`eng + zho + jpn + arb`) with a warm
chunk-bytes $\to$ `Vec<u32>` map (zero per-token byte-offset index stored!), measuring full
`Vec<u32>` delivery time ($\mu\text{s/call}$, pinned to CPU 0) under:
- `prepend_68B`: 68-byte system instruction prepended at byte 0 (shifts all byte offsets),
- `single_mid_edit`: localized edit inside the middle CJK section,
- `five_scattered_edits`: 5 edits distributed across all 4 languages.

## Reproduce on Linux (`ubuntu-24.04`)

```bash
bash encoding_probes/parallel_sync/reproduce.sh /tmp/bpe-parallel-sync-work
```
