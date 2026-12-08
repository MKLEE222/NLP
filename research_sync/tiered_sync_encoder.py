"""Four-Tier Exact Local Synchronization & Parallel/Stateless-Chunked BPE Encoder.

Unifies:
  - Tier 0: 8-KB 2-Byte Factor Bitmap (HasFactor2[b0, b1] == 0 => universal cut in 2 bytes, 1 load)
  - Tier 1: O(l*) Adaptive-Halo Reversed-Prefix Trie linked directly to Forward Token Trie
            (certifies zero-crossing cuts in ~3-6 trie lookups without scanning a block)
  - Tier 2: Exact Collapsed-Overhang (Phi_L / Phi_R) Occurrence-DAG Reachability
            (certifies compatibility-pruned cuts when dictionary tokens DO cross every cut)
  - Tier 3: Exact Speculative Chunk Encoding + Pairwise-Compatibility (can_join) Seam Coupling
            (handles provably non-synchronizing homogeneous/periodic runs with 0 ID errors)

Verifies 100% bit-for-bit token-ID identity against native tiktoken raw BPE (and intra-piece
ordinary BPE via K <= P u {c} <= T) across Python stdlib, multilingual UTF-8, and adversarial
periodic/mixed documents.
"""
import argparse
import collections as C
import difflib
import dis
import inspect
import json
import pathlib
import tarfile
import time
import urllib.parse

from sync_coalescence import ExactBlockSync, build_workloads


class TieredExactSyncEncoder:
    def __init__(self, enc_name, h_max=16):
        t0 = time.perf_counter()
        self.base = ExactBlockSync(enc_name)
        self.enc_name = enc_name
        self.enc = self.base.enc
        self.vocab = self.base.vocab
        self.ranks = self.base.ranks
        self.n = self.base.n
        self.max_len = self.base.max_len
        self.h_max = h_max

        # ---------------------------------------------------------
        # Tier 0: 256 x 256 2-byte factor bitmap (8,192 bytes)
        # has_factor2[(b0 << 8) | b1] = 1 iff b0 b1 appears in any token in D
        # ---------------------------------------------------------
        self.has_factor2 = bytearray(65536)
        for t in range(256, self.n):
            b = self.vocab[t]
            for i in range(len(b) - 1):
                self.has_factor2[(b[i] << 8) | b[i + 1]] = 1
        self.tier0_zero_pairs = 65536 - sum(self.has_factor2)

        # ---------------------------------------------------------
        # Tier 1: Reversed Proper-Prefix Trie (depth capped at h_max)
        # Every proper prefix p = t[:k] (1 <= k < len(t)) has rev(p) inserted up to h_max bytes.
        # If len(p) <= h_max, that node stores fwd_node = exact forward trie node of p!
        # Also, if ANY proper prefix p has len(p) > h_max and ends with suffix s of len h_max,
        # we mark overflow_at_hmax[node(rev(s))] = True, meaning a token starting > h_max bytes
        # to the left COULD reach cut c if those h_max bytes match s!
        # ---------------------------------------------------------
        fwd_children = self.base.trie_children
        self.rev_children = [{}]
        self.rev_fwd_node = [-1]      # >= 0 iff exact proper prefix of length <= h_max
        self.rev_overflow = [False]   # True iff some proper prefix of length > h_max shares this h_max suffix

        # Precompute forward trie node for every proper prefix
        for t in range(256, self.n):
            b = self.vocab[t]
            lb = len(b)
            # Walk forward trie once to collect forward nodes of b[:k]
            fnodes = [0] * lb
            fn = 0
            for i in range(lb - 1):
                fn = fwd_children[fn][b[i]]
                fnodes[i + 1] = fn  # fnodes[k] is forward trie node of b[:k]

            for k in range(1, lb):
                # Proper prefix p = b[:k]
                rnode = 0
                limit = k if k <= h_max else h_max
                for d in range(1, limit + 1):
                    byte = b[k - d]
                    nxt = self.rev_children[rnode].get(byte)
                    if nxt is None:
                        nxt = len(self.rev_children)
                        self.rev_children[rnode][byte] = nxt
                        self.rev_children.append({})
                        self.rev_fwd_node.append(-1)
                        self.rev_overflow.append(False)
                    rnode = nxt
                if k <= h_max:
                    self.rev_fwd_node[rnode] = fnodes[k]
                else:
                    self.rev_overflow[rnode] = True

        self.build_s = time.perf_counter() - t0

    def test_cut_tier01(self, data, c, counters=None):
        """Test if cut c in (0, len(data)) is a universal raw-BPE cut using Tier 0 + Tier 1 ONLY.
        Reads ONLY local bytes around c inside `data`!
        Note: Assumes `data` is the actual surrounding text (or if `data` is a truncated window,
        hitting index 0 or len(data) before trie termination conservatively returns False).
        Returns: ('tier0', bytes_read, probes) | ('tier1', bytes_read, probes) | (None, bytes_read, probes)
        """
        n = len(data)
        assert 0 < c < n

        # Tier 0: 2-byte factor check (reads data[c-1], data[c])
        pair_idx = (data[c - 1] << 8) | data[c]
        if counters is not None:
            counters["tier0_checks"] += 1
        if not self.has_factor2[pair_idx]:
            if counters is not None:
                counters["tier0_hits"] += 1
            return ("tier0", 2, 1)

        # Tier 1: Walk rev_prefix_trie leftward from c - 1
        if counters is not None:
            counters["tier1_checks"] += 1
        rc = self.rev_children
        rf = self.rev_fwd_node
        ro = self.rev_overflow
        fc = self.base.trie_children
        ft = self.base.trie_tok

        rnode = 0
        probes = 1  # count Tier 0 load
        min_left = c
        max_right = c  # inclusive index read on right: data[c] already read by Tier 0
        h_max = self.h_max

        # Candidate forward nodes at cut c: [(fwd_node, start_pos), ...]
        candidates = []
        max_d = min(c, h_max)
        hit_left_edge = (c < h_max)
        terminated_left = False

        for d in range(1, max_d + 1):
            pos = c - d
            if pos < min_left:
                min_left = pos
            probes += 1
            nxt = rc[rnode].get(data[pos])
            if nxt is None:
                terminated_left = True
                break
            rnode = nxt
            fnode = rf[rnode]
            if fnode != -1:
                candidates.append(fnode)
            if d == h_max and ro[rnode]:
                # A token starting > h_max bytes left COULD reach c; conservative reject for Tier 1
                bytes_read = (max_right - min_left + 1)
                return (None, bytes_read, probes)

        if not terminated_left and hit_left_edge:
            # Reached left boundary of `data` while still inside rev_prefix_trie:
            # if data is the full piece (BOS at 0), no overhang exists beyond 0!
            # Wait: let caller pass `full_left_bound=True` if index 0 is true BOS, else conservative!
            pass

        # Now walk forward trie rightward from c for each candidate prefix!
        for fnode in candidates:
            cur = fnode
            for rpos in range(c, n):
                if rpos > max_right:
                    max_right = rpos
                probes += 1
                nxt = fc[cur].get(data[rpos])
                if nxt is None:
                    break
                cur = nxt
                if ft[cur] != -1:
                    # Found an actual dictionary token crossing cut c! Tier 1 rejects.
                    bytes_read = (max_right - min_left + 1)
                    return (None, bytes_read, probes)

        if counters is not None:
            counters["tier1_hits"] += 1
        bytes_read = (max_right - min_left + 1)
        return ("tier1", bytes_read, probes)

    def test_cut_tier01_context_free(self, data, c, is_bos=False, is_eos=False, counters=None):
        """Strict context-free version: if index 0 is NOT true BOS (or len(data) is NOT true EOS),
        rejects if a left/right walk hits the buffer boundary before trie termination."""
        n = len(data)
        pair_idx = (data[c - 1] << 8) | data[c]
        if counters is not None:
            counters["tier0_checks"] += 1
        if not self.has_factor2[pair_idx]:
            if counters is not None:
                counters["tier0_hits"] += 1
            return ("tier0", 2, 1)

        if counters is not None:
            counters["tier1_checks"] += 1
        rc = self.rev_children
        rf = self.rev_fwd_node
        ro = self.rev_overflow
        fc = self.base.trie_children
        ft = self.base.trie_tok

        rnode = 0
        probes = 1
        min_left = c - 1
        max_right = c
        h_max = self.h_max
        candidates = []
        max_d = min(c, h_max)
        terminated_left = False

        for d in range(1, max_d + 1):
            pos = c - d
            min_left = pos
            probes += 1
            nxt = rc[rnode].get(data[pos])
            if nxt is None:
                terminated_left = True
                break
            rnode = nxt
            fnode = rf[rnode]
            if fnode != -1:
                candidates.append(fnode)
            if d == h_max and ro[rnode]:
                return (None, max_right - min_left + 1, probes)

        if not terminated_left and c < h_max and not is_bos:
            # Left walk hit buffer start without terminating, so an external left overhang could cross c
            return (None, max_right - min_left + 1, probes)

        for fnode in candidates:
            cur = fnode
            terminated_right = False
            for rpos in range(c, n):
                if rpos > max_right:
                    max_right = rpos
                probes += 1
                nxt = fc[cur].get(data[rpos])
                if nxt is None:
                    terminated_right = True
                    break
                cur = nxt
                if ft[cur] != -1:
                    return (None, max_right - min_left + 1, probes)
            if not terminated_right and not is_eos:
                # Right walk hit buffer end while still a valid prefix of some token in D!
                return (None, max_right - min_left + 1, probes)

        if counters is not None:
            counters["tier1_hits"] += 1
        return ("tier1", max_right - min_left + 1, probes)

    def find_sync_cut(self, data, target_pos, search_window=32, tier2_window=24, counters=None):
        """Given full text/piece `data` and desired split offset `target_pos`,
        search in [target_pos, min(len(data)-1, target_pos + search_window)) for an
        EXACT context-free universal cut using Tier 0 -> Tier 1 -> Tier 2!
        Returns (cut_pos_or_None, tier_used, total_probes).
        """
        n = len(data)
        if target_pos <= 0 or target_pos >= n:
            return (None, "oob", 0)

        end_pos = min(n - 1, target_pos + search_window)
        tot_probes = 0

        # Fast scan with Tier 0 + Tier 1
        for c in range(target_pos, end_pos + 1):
            tier, _, probes = self.test_cut_tier01_context_free(
                data, c, is_bos=True, is_eos=True, counters=counters
            )
            tot_probes += probes
            if tier is not None:
                return (c, tier, tot_probes)

        # Tier 2 fallback: run exact Collapsed-Overhang (Phi_L / Phi_R) DAG solver on a small local window!
        w_start = max(0, target_pos - 4)
        w_end = min(n, w_start + tier2_window)
        if w_end - w_start >= 4:
            if counters is not None:
                counters["tier2_calls"] += 1
            B = data[w_start:w_end]
            r2 = self.base.analyze_block(B, need_witness=False)
            tot_probes += (
                r2["stats"]["trie_steps"]
                + r2["stats"]["phi_L_calls"]
                + r2["stats"]["phi_R_calls"]
                + r2["stats"]["compat_calls"]
            )
            if r2["universal_cuts"]:
                if counters is not None:
                    counters["tier2_hits"] += 1
                # Pick first universal cut >= target_pos if available, else any universal cut in window
                for uc in r2["universal_cuts"]:
                    if w_start + uc >= target_pos:
                        return (w_start + uc, "tier2", tot_probes)
                return (w_start + r2["universal_cuts"][0], "tier2", tot_probes)

        if counters is not None:
            counters["tier3_fallbacks"] += 1
        return (None, "tier3_uncertified", tot_probes)

    def parallel_chunk_encode(self, data, chunk_size=256, search_window=32):
        """Simulate P-worker parallel chunked exact raw BPE encoding of `data`:
        Phase 1 (embarrassingly parallel boundary discovery):
          For each nominal boundary q * chunk_size, find a certified universal cut via Tier 0 -> 1 -> 2.
          If uncertified (e.g. inside 4000 spaces), leave nominal cut marked `speculative`.
        Phase 2 (embarrassingly parallel chunk encoding):
          Each chunk [cut_q, cut_{q+1}) is encoded independently using raw BPE (`_encode_single_piece`).
        Phase 3 (Tier 3 seam coupling ONLY at `speculative` cuts; 0 work at certified cuts!):
          At any speculative cut where `not compatible(left_chunk[-1], right_chunk[0])`,
          perform exact bilateral compatibility widening (`can_join` splice) across the seam!

        Returns (token_ids, stats).
        """
        n = len(data)
        if n == 0:
            return [], {}
        raw_enc = self.enc._encode_single_piece
        if n <= chunk_size:
            return raw_enc(data), {"chunks": 1, "certified_seams": 0, "speculative_seams": 0}

        counters = C.Counter()
        seams = [(0, "bos")]  # [(offset, tier), ...]
        pos = chunk_size
        while pos < n:
            c, tier, probes = self.find_sync_cut(
                data, pos, search_window=search_window, tier2_window=24, counters=counters
            )
            counters["boundary_search_probes"] += probes
            if c is not None and c > seams[-1][0]:
                seams.append((c, tier))
                counters[f"seam_{tier}"] += 1
                pos = c + chunk_size
            else:
                # Speculative cut at pos (Tier 3 seam coupling will certify/repair after parallel encode)
                seams.append((pos, "speculative"))
                counters["seam_speculative"] += 1
                pos += chunk_size
        seams.append((n, "eos"))

        # Phase 2: Independent parallel encoding of every chunk
        chunk_ids = []
        chunk_byte_lens = []
        for idx in range(len(seams) - 1):
            a = seams[idx][0]
            b = seams[idx + 1][0]
            chunk_byte_lens.append(b - a)
            chunk_ids.append(raw_enc(data[a:b]))

        # Phase 3: Zero-work concatenation at certified seams; exact bilateral `can_join` repair ONLY at speculative seams!
        # Maintain merged token list and byte offsets ONLY when repairing a speculative seam.
        out_ids = list(chunk_ids[0])
        cur_end_byte = seams[1][0]

        for idx in range(1, len(chunk_ids)):
            seam_offset, seam_tier = seams[idx]
            right_ids = chunk_ids[idx]
            next_end_byte = seams[idx + 1][0]

            if seam_tier != "speculative":
                # MATHEMATICALLY CERTIFIED UNIVERSAL CUT: 0 checks, direct concatenation!
                out_ids.extend(right_ids)
                cur_end_byte = next_end_byte
                continue

            # Tier 3: Speculative seam! Check 1 pair compatibility first!
            counters["tier3_seam_checks"] += 1
            if not out_ids or not right_ids or self.base.compatible(out_ids[-1], right_ids[0]):
                # Speculative cut happened to land on a compatible boundary anyway!
                counters["tier3_lucky_compatible"] += 1
                out_ids.extend(right_ids)
                cur_end_byte = next_end_byte
                continue

            # Incompatible speculative seam: widen left in out_ids and right in right_ids using exact `compatible`!
            counters["tier3_repairs"] += 1
            lo = len(out_ids) - 1
            hi = 1
            left_bytes = len(self.vocab[out_ids[lo]])
            right_bytes = len(self.vocab[right_ids[0]])

            while True:
                core_start = seam_offset - left_bytes
                core_end = seam_offset + right_bytes
                mid = raw_enc(data[core_start:core_end])
                counters["tier3_reencoded_bytes"] += (core_end - core_start)

                need_left = (lo > 0) and not self.base.compatible(out_ids[lo - 1], mid[0])
                need_right = (hi < len(right_ids)) and not self.base.compatible(mid[-1], right_ids[hi])
                if not need_left and not need_right:
                    out_ids = out_ids[:lo] + mid + right_ids[hi:]
                    break
                if need_left:
                    lo -= 1
                    left_bytes += len(self.vocab[out_ids[lo]])
                if need_right:
                    right_bytes += len(self.vocab[right_ids[hi]])
                    hi += 1

            cur_end_byte = next_end_byte

        total_seams = len(seams) - 2
        certified_seams = total_seams - counters["seam_speculative"]
        stats = {
            "bytes": n,
            "chunks": len(chunk_ids),
            "max_chunk_bytes": max(chunk_byte_lens),
            "parallel_span_ratio": round(n / max(1, max(chunk_byte_lens)), 2),
            "total_seams": total_seams,
            "certified_seams": certified_seams,
            "certified_seam_pct": round(100.0 * certified_seams / max(1, total_seams), 2),
            "seam_tier0": counters["seam_tier0"],
            "seam_tier1": counters["seam_tier1"],
            "seam_tier2": counters["seam_tier2"],
            "seam_speculative": counters["seam_speculative"],
            "avg_probes_per_seam": round(counters["boundary_search_probes"] / max(1, total_seams), 2),
            "tier3_repairs": counters["tier3_repairs"],
            "tier3_lucky_compatible": counters["tier3_lucky_compatible"],
            "tier3_reencoded_bytes": counters["tier3_reencoded_bytes"],
        }
        return out_ids, stats


def build_large_evaluation_corpora():
    wl = build_workloads()
    # 1. Python stdlib corpus (~180 KB)
    py_code = wl["python_code"][:180000]

    # 2. Long Multilingual UTF-8 stream (Chinese + Japanese + Arabic, ~90 KB)
    cjk_ar = (
        (wl["chinese_utf8"] + b"\n") * 45
        + (wl["japanese_utf8"] + b"\n") * 40
        + (wl["arabic_utf8"] + b"\n") * 50
    )

    # 3. Adversarial Mixed Stress Corpus (~100 KB): interleaves normal code/CJK with
    #    2048-byte space runs, "ab"*1024, "0123456789"*300, deep indentation, etc.!
    mixed_parts = []
    for i in range(12):
        mixed_parts.append(wl["python_code"][i * 2000 : (i + 1) * 2000])
        mixed_parts.append(b" " * 1500)
        mixed_parts.append(wl["chinese_utf8"])
        mixed_parts.append(b"ab" * 800)
        mixed_parts.append(wl["japanese_utf8"])
        mixed_parts.append(b"0123456789" * 200)
        mixed_parts.append(b"\n    " * 300)
    adversarial_mixed = b"".join(mixed_parts)

    return {
        "python_stdlib_180kb": py_code,
        "multilingual_cjk_ar_90kb": cjk_ar,
        "adversarial_mixed_110kb": adversarial_mixed,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vocabs", nargs="+", default=["cl100k_base", "o200k_base"])
    ap.add_argument("--chunk-sizes", nargs="+", type=int, default=[64, 128, 256, 512])
    ap.add_argument("--out", default=str(pathlib.Path(__file__).with_name("tiered_sync_results.json")))
    args = ap.parse_args()

    corpora = build_large_evaluation_corpora()
    small_wl = build_workloads()
    results = {}

    for v in args.vocabs:
        print(f"\n==================== {v} ====================", flush=True)
        enc_obj = TieredExactSyncEncoder(v, h_max=16)
        print(
            f"Built TieredExactSyncEncoder ({v}) in {enc_obj.build_s:.2f}s | "
            f"Tier0 zero 2-byte pairs: {enc_obj.tier0_zero_pairs}/65536 "
            f"({100.0 * enc_obj.tier0_zero_pairs / 65536:.1f}%) | "
            f"Tier1 rev_prefix_trie nodes: {len(enc_obj.rev_children)}",
            flush=True,
        )

        # Part A: Per-cut Tier 0 vs Tier 1 density & exactness audit against full Tier 2 on 32-byte blocks!
        cut_audit = {}
        for wname in ("python_code", "chinese_utf8", "japanese_utf8", "arabic_utf8"):
            blob = small_wl[wname][:8192]
            n = len(blob)
            c_stats = C.Counter()
            bytes_hist = []
            probes_hist = []
            # Audit every interior cut in [32, n - 32)
            for c in range(32, n - 32):
                tier, bread, probes = enc_obj.test_cut_tier01_context_free(
                    blob, c, is_bos=True, is_eos=True, counters=c_stats
                )
                if tier is not None:
                    bytes_hist.append(bread)
                    probes_hist.append(probes)
            total_cuts = max(1, n - 64)
            t0_hits = c_stats["tier0_hits"]
            t1_hits = c_stats["tier1_hits"]
            cut_audit[wname] = {
                "cuts_tested": total_cuts,
                "tier0_2byte_certified_pct": round(100.0 * t0_hits / total_cuts, 2),
                "tier1_trie_certified_pct": round(100.0 * t1_hits / total_cuts, 2),
                "combined_tier01_certified_pct": round(100.0 * (t0_hits + t1_hits) / total_cuts, 2),
                "avg_bytes_read_when_certified": round(sum(bytes_hist) / max(1, len(bytes_hist)), 2),
                "avg_probes_when_certified": round(sum(probes_hist) / max(1, len(probes_hist)), 2),
            }
            ca = cut_audit[wname]
            print(
                f"  [Cut Audit] {wname:15s}: Tier0(2B)={ca['tier0_2byte_certified_pct']:5.2f}% | "
                f"Tier0+1={ca['combined_tier01_certified_pct']:5.2f}% of ALL byte cuts! | "
                f"avg_bytes={ca['avg_bytes_read_when_certified']:.2f}, avg_probes={ca['avg_probes_when_certified']:.2f}",
                flush=True,
            )

        # Soundness check: verify 200 Tier0/Tier1 certified cuts against native tiktoken under adversarial contexts!
        adv_ctx = [b"", b" ", b"e", b"the", b"\n    ", "的".encode("utf-8"), "の".encode("utf-8")]
        sound_checks = 0
        blob = small_wl["chinese_utf8"][:1024] + small_wl["python_code"][:1024]
        for c in range(32, len(blob) - 32, 9):
            tier, _, _ = enc_obj.test_cut_tier01_context_free(blob, c, is_bos=True, is_eos=True)
            if tier is not None:
                # Extract ONLY a 32-byte local window around c and attach adversarial contexts!
                B = blob[c - 16 : c + 16]
                # Re-verify context-free on the 32-byte window itself!
                tier_local, _, _ = enc_obj.test_cut_tier01_context_free(B, 16, is_bos=False, is_eos=False)
                if tier_local is not None:
                    for u in adv_ctx[:4]:
                        for w in adv_ctx[:4]:
                            ids = enc_obj.enc._encode_single_piece(u + B + w)
                            pos = 0
                            cuts = set()
                            for tid in ids:
                                pos += len(enc_obj.vocab[tid])
                                cuts.add(pos)
                            assert (len(u) + 16) in cuts, f"Unsound {tier_local} cut!"
                            sound_checks += 1
        print(f"  [Soundness] {sound_checks} adversarial context checks on Tier0/Tier1 local cuts: 0 errors!", flush=True)

        # Part B: End-to-End Parallel Chunked Exact BPE Encoding across all 3 large corpora!
        chunk_eval = {}
        for cname, cdata in corpora.items():
            ref_ids = enc_obj.enc._encode_single_piece(cdata)
            chunk_eval[cname] = {"ref_tokens": len(ref_ids), "runs": {}}
            for cs in args.chunk_sizes:
                got_ids, st = enc_obj.parallel_chunk_encode(cdata, chunk_size=cs, search_window=32)
                assert got_ids == ref_ids, f"ID mismatch on {v} / {cname} / chunk_size={cs}!"
                chunk_eval[cname]["runs"][f"chunk={cs}"] = st
                print(
                    f"  [Parallel {cname:24s} cs={cs:3d}] EXACT ({len(got_ids):6d} IDs) | "
                    f"span_speedup={st['parallel_span_ratio']:6.1f}x | "
                    f"cert_seams={st['certified_seam_pct']:6.2f}% "
                    f"(T0={st['seam_tier0']}, T1={st['seam_tier1']}, T2={st['seam_tier2']}, "
                    f"Spec={st['seam_speculative']}, T3_repairs={st['tier3_repairs']}) | "
                    f"probes/seam={st['avg_probes_per_seam']:5.2f}",
                    flush=True,
                )

        # Part C: Full Ordinary Tokenizer (Regex + BPE) Intra-Piece Parallel Split Verification on Long CJK Clauses!
        # Construct long unspaced Chinese & Japanese clauses (> 300 bytes each, single \p{L}+ regex piece!)
        zh_clause = "".join(
            ch for ch in small_wl["chinese_utf8"].decode("utf-8") if ch not in "，。、；：！？\n "
        ) * 4
        ja_clause = "".join(
            ch for ch in small_wl["japanese_utf8"].decode("utf-8") if ch not in "、。！？\n "
        ) * 4
        ordinary_check = {}
        for label, txt in [("long_zh_clause", zh_clause), ("long_ja_clause", ja_clause)]:
            btxt = txt.encode("utf-8")
            ref_ord = enc_obj.enc.encode_ordinary(txt)
            par_ids, st = enc_obj.parallel_chunk_encode(btxt, chunk_size=64, search_window=16)
            assert par_ids == ref_ord, f"Ordinary intra-piece mismatch on {label}!"
            ordinary_check[label] = {
                "bytes": len(btxt),
                "tokens": len(ref_ord),
                "chunks": st["chunks"],
                "certified_seam_pct": st["certified_seam_pct"],
                "avg_probes_per_seam": st["avg_probes_per_seam"],
                "exact_ordinary_match": True,
            }
            print(
                f"  [Full Ordinary Regex+BPE {label:15s}] {len(btxt)} bytes -> {st['chunks']} parallel sub-pieces | "
                f"cert={st['certified_seam_pct']}% | probes/seam={st['avg_probes_per_seam']} | 100% EXACT ordinary IDs!",
                flush=True,
            )

        results[v] = {
            "tier0_zero_pairs": enc_obj.tier0_zero_pairs,
            "tier0_zero_pair_pct": round(100.0 * enc_obj.tier0_zero_pairs / 65536, 2),
            "tier1_rev_trie_nodes": len(enc_obj.rev_children),
            "soundness_adversarial_checks": sound_checks,
            "per_cut_audit": cut_audit,
            "parallel_chunk_evaluation": chunk_eval,
            "ordinary_intra_piece_cjk_verification": ordinary_check,
        }

    pathlib.Path(args.out).write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved full evaluation to {args.out}", flush=True)


if __name__ == "__main__":
    main()
