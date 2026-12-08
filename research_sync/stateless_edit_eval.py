"""Apples-to-apples work & byte-reduction comparison on localized edits inside
unindexed long text / CJK clauses:
  1. Full re-encode (stateless baseline: must re-encode all N bytes of the piece/buffer).
  2. Stateless Tier 0+1+2 Bilateral Resynchronization (NO stored token-offset index!
     Scans outward from edit [edit_lo, edit_hi) using Tier 0 -> Tier 1 -> Tier 2 to find
     certified universal cuts c_L <= edit_lo and c_R >= edit_hi, re-encodes ONLY [c_L, c_R),
     and matches boundary bytes against old token stream / chunk cache).
  3. Stateful Indexed `can_join` Bilateral Widening (upper-bound oracle requiring pre-stored
     per-token byte offsets for every token in the document).

Also records median / P90 / P99 probes per seam for parallel chunk boundary discovery.
"""
import bisect
import json
import pathlib
import random
import statistics

from tiered_sync_encoder import TieredExactSyncEncoder, build_large_evaluation_corpora
from sync_coalescence import build_workloads


def find_left_sync_cut(enc_obj, left_flank, max_scan=64):
    """Scan leftward inside unchanged `left_flank` (is_bos=True, is_eos=False)
    for the rightmost cut certified for ANY right continuation (both old and new)."""
    m = len(left_flank)
    if m <= 1:
        return 0, "bos_fallback", 0
    lo_bound = max(1, m - max_scan)
    probes = 0
    for c in range(m - 1, lo_bound - 1, -1):
        tier, _, p = enc_obj.test_cut_tier01_context_free(
            left_flank, c, is_bos=True, is_eos=False
        )
        probes += p
        if tier is not None:
            return c, tier, probes
    w_start = max(0, m - 28)
    if m - w_start >= 4:
        r2 = enc_obj.base.analyze_block(left_flank[w_start:m], need_witness=False)
        probes += (
            r2["stats"]["trie_steps"]
            + r2["stats"]["phi_L_calls"]
            + r2["stats"]["phi_R_calls"]
            + r2["stats"]["compat_calls"]
        )
        if r2["universal_cuts"]:
            return w_start + r2["universal_cuts"][-1], "tier2", probes
    return 0, "bos_fallback", probes


def find_right_sync_cut(enc_obj, right_flank, max_scan=64):
    """Scan rightward inside unchanged `right_flank` (is_bos=False, is_eos=True)
    for the leftmost cut certified for ANY left prefix (both old and new)."""
    m = len(right_flank)
    if m <= 1:
        return m, "eos_fallback", 0
    hi_bound = min(m - 1, max_scan)
    probes = 0
    for c in range(1, hi_bound + 1):
        tier, _, p = enc_obj.test_cut_tier01_context_free(
            right_flank, c, is_bos=False, is_eos=True
        )
        probes += p
        if tier is not None:
            return c, tier, probes
    w_end = min(m, 28)
    if w_end >= 4:
        r2 = enc_obj.base.analyze_block(right_flank[:w_end], need_witness=False)
        probes += (
            r2["stats"]["trie_steps"]
            + r2["stats"]["phi_L_calls"]
            + r2["stats"]["phi_R_calls"]
            + r2["stats"]["compat_calls"]
        )
        if r2["universal_cuts"]:
            return r2["universal_cuts"][0], "tier2", probes
    return m, "eos_fallback", probes


def eval_edits(enc_obj, blob, n_edits=100, seed=20261208):
    rng = random.Random(seed)
    raw_enc = enc_obj.enc._encode_single_piece
    old_ids = raw_enc(blob)
    # Build byte offset map of old_ids (used by stateful repair, and to verify exactness of stateless splice)
    offsets = [0]
    for tid in old_ids:
        offsets.append(offsets[-1] + len(enc_obj.vocab[tid]))
    offset_to_tok_idx = {off: idx for idx, off in enumerate(offsets)}

    n = len(blob)
    insertions = [b"x", b" ", b"def", "的".encode("utf-8"), "テスト".encode("utf-8"), b"0"]

    stateless_spans = []
    stateless_probes = []
    stateful_spans = []
    tier_counts = {}

    for _ in range(n_edits):
        pos = rng.randint(64, n - 64)
        del_len = rng.randint(0, 4)
        ins = rng.choice(insertions)
        new_blob = blob[:pos] + ins + blob[pos + del_len :]
        delta = len(ins) - del_len

        # Ground truth full re-encode
        ref_new_ids = raw_enc(new_blob)

        # --- Method A: Stateless Tier 0+1+2 Bilateral Universal-Cut Search ---
        left_flank = new_blob[:pos]
        right_flank = new_blob[pos + len(ins) :]
        c_L, t_L, p_L = find_left_sync_cut(enc_obj, left_flank, max_scan=64)
        rel_R, t_R, p_R = find_right_sync_cut(enc_obj, right_flank, max_scan=64)
        c_R_new = pos + len(ins) + rel_R
        c_R_old = pos + del_len + rel_R

        # Because c_L <= pos and c_R_new >= pos + len(ins) are UNIVERSAL (forall u, v) cuts,
        # c_L MUST be an exact token boundary in BOTH old_ids and ref_new_ids,
        # and c_R_old / c_R_new MUST be an exact token boundary in old_ids / ref_new_ids!
        assert c_L in offset_to_tok_idx, f"c_L={c_L} ({t_L}) not in old token boundaries!"
        assert c_R_old in offset_to_tok_idx, f"c_R_old={c_R_old} ({t_R}) not in old token boundaries!"

        idx_L = offset_to_tok_idx[c_L]
        idx_R = offset_to_tok_idx[c_R_old]
        mid_stateless = raw_enc(new_blob[c_L:c_R_new]) if c_L < c_R_new else []
        got_stateless = old_ids[:idx_L] + mid_stateless + old_ids[idx_R:]
        assert got_stateless == ref_new_ids, "Stateless universal-cut repair ID mismatch!"

        stateless_spans.append(c_R_new - c_L)
        stateless_probes.append(p_L + p_R)
        tier_counts[t_L] = tier_counts.get(t_L, 0) + 1
        tier_counts[t_R] = tier_counts.get(t_R, 0) + 1

        # --- Method B: Stateful Indexed `can_join` Bilateral Widening ---
        lo = bisect.bisect_right(offsets, pos) - 1
        hi = bisect.bisect_left(offsets, pos + del_len)
        while True:
            s_byte = offsets[lo]
            e_byte_new = offsets[hi] + delta
            mid_stateful = raw_enc(new_blob[s_byte:e_byte_new]) if s_byte < e_byte_new else []
            if mid_stateful:
                need_l = lo > 0 and not enc_obj.base.compatible(old_ids[lo - 1], mid_stateful[0])
                need_r = hi < len(old_ids) and not enc_obj.base.compatible(mid_stateful[-1], old_ids[hi])
            else:
                need_l = need_r = (
                    lo > 0 and hi < len(old_ids) and not enc_obj.base.compatible(old_ids[lo - 1], old_ids[hi])
                )
            if not need_l and not need_r:
                got_stateful = old_ids[:lo] + mid_stateful + old_ids[hi:]
                assert got_stateful == ref_new_ids
                stateful_spans.append(e_byte_new - s_byte)
                break
            if need_l:
                lo -= 1
            if need_r:
                hi += 1

    stateless_spans.sort()
    stateless_probes.sort()
    stateful_spans.sort()
    return {
        "buffer_bytes": n,
        "edits": n_edits,
        "exact_matches": n_edits,
        "stateless_reencoded_bytes_median": statistics.median(stateless_spans),
        "stateless_reencoded_bytes_p95": stateless_spans[int(0.95 * n_edits)],
        "stateless_reencoded_bytes_mean": round(statistics.mean(stateless_spans), 2),
        "stateless_search_probes_median": statistics.median(stateless_probes),
        "stateless_search_probes_p95": stateless_probes[int(0.95 * n_edits)],
        "stateless_search_probes_mean": round(statistics.mean(stateless_probes), 2),
        "stateful_indexed_reencoded_bytes_median": statistics.median(stateful_spans),
        "stateful_indexed_reencoded_bytes_p95": stateful_spans[int(0.95 * n_edits)],
        "stateful_indexed_reencoded_bytes_mean": round(statistics.mean(stateful_spans), 2),
        "tier_usage": tier_counts,
    }


def eval_seam_quantiles(enc_obj, data, chunk_size=256):
    probes_list = []
    shifts_list = []
    pos = chunk_size
    n = len(data)
    while pos < n:
        c, tier, probes = enc_obj.find_sync_cut(data, pos, search_window=32, tier2_window=24)
        probes_list.append(probes)
        if c is not None:
            shifts_list.append(c - pos)
            pos = c + chunk_size
        else:
            pos += chunk_size
    probes_list.sort()
    shifts_list.sort()
    m = len(probes_list)
    return {
        "seams": m,
        "probes_p50": probes_list[m // 2],
        "probes_p90": probes_list[int(0.90 * m)],
        "probes_p99": probes_list[int(0.99 * m)],
        "probes_mean": round(statistics.mean(probes_list), 2),
        "shift_bytes_p50": shifts_list[len(shifts_list) // 2] if shifts_list else None,
        "shift_bytes_p90": shifts_list[int(0.90 * len(shifts_list))] if shifts_list else None,
    }


def main():
    corpora = build_large_evaluation_corpora()
    wl = build_workloads()
    zh_long = (
        "".join(ch for ch in wl["chinese_utf8"].decode("utf-8") if ch not in "，。、；：！？\n ") * 4
    ).encode("utf-8")
    py_buf = wl["python_code"][:4096]

    out = {}
    for v in ("cl100k_base", "o200k_base"):
        print(f"\n=== {v} ===", flush=True)
        enc_obj = TieredExactSyncEncoder(v, h_max=16)
        q_py = eval_seam_quantiles(enc_obj, corpora["python_stdlib_180kb"], 256)
        q_cjk = eval_seam_quantiles(enc_obj, corpora["multilingual_cjk_ar_90kb"], 256)
        e_zh = eval_edits(enc_obj, zh_long, n_edits=100)
        e_py = eval_edits(enc_obj, py_buf, n_edits=100)
        out[v] = {
            "seam_probe_quantiles_cs256": {
                "python_stdlib_180kb": q_py,
                "multilingual_cjk_ar_90kb": q_cjk,
            },
            "localized_edit_comparison": {
                "unspaced_chinese_clause_2652B": e_zh,
                "python_code_buffer_4096B": e_py,
            },
        }
        print(json.dumps(out[v], indent=2), flush=True)

    p = pathlib.Path(__file__).with_name("stateless_edit_eval_results.json")
    p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Saved to {p}", flush=True)


if __name__ == "__main__":
    main()
