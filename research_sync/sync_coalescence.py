"""Exact block-local universal cut solver via Markov overhang collapse (Phi_L, Phi_R)
and forward/backward occurrence-DAG reachability.

Given ONLY a block B (no external left/right context), determines:
  1. Every interior cut c in (0, |B|) that survives in F_D(u B v) for ALL u, v in Sigma*.
  2. Constructive witnesses (u1 B v1) and (u2 B v2) for uncertified cuts, verified against native tiktoken.
  3. Live frontier width at the narrowest interior cut (1 => universal cut; k => k-state interface).
  4. Exact operation counts (trie probes, Phi_L/Phi_R checks, pair-compatibility checks, live edges).

Tests on cl100k_base and o200k_base across:
  - Python stdlib source windows (raw)
  - Multilingual CJK / Japanese / Arabic long raw pieces
  - Adversarial periodic / repetitive strings
"""
import argparse
import collections as C
import inspect
import json
import pathlib
import random
import time
import difflib
import tarfile
import dis
import urllib.parse

import tiktoken
from overhang_collapse import (
    build_vocab_geometry,
    in_intervals,
    intersect_intervals,
)


class ExactBlockSync:
    """Exact context-free block synchronizer using collapsed Phi_L / Phi_R tables."""

    def __init__(self, enc_name):
        t0 = time.perf_counter()
        self.enc_name = enc_name
        geo = build_vocab_geometry(enc_name)
        self.enc = geo["enc"]
        self.vocab = geo["vocab"]
        self.ranks = geo["ranks"]
        self.n = geo["n"]
        self.tree = geo["tree"]
        self.X = geo["X"]
        self.Y = geo["Y"]
        self.get_incomp_R = geo["get_incomp_R"]
        self.get_incomp_L = geo["get_incomp_L"]
        self.max_len = max(len(b) for b in self.vocab)

        # Build fast compatibility checker via right/left spine (exact, O(spine_len), zero tiktoken calls)
        self._rspine = [None] * self.n
        self._lspine = [None] * self.n
        for t in range(256):
            self._rspine[t] = (t,)
            self._lspine[t] = (t,)
        for t in range(256, self.n):
            a, b = self.tree[t]
            self._rspine[t] = self._rspine[b] + (t,)
            self._lspine[t] = self._lspine[a] + (t,)

        # Build forward token trie for O(L) substring token matching at any position
        self.trie_children = [{}]
        self.trie_tok = [-1]
        for t, b in enumerate(self.vocab):
            node = 0
            for byte in b:
                nxt = self.trie_children[node].get(byte)
                if nxt is None:
                    nxt = len(self.trie_children)
                    self.trie_children[node][byte] = nxt
                    self.trie_children.append({})
                    self.trie_tok.append(-1)
                node = nxt
            self.trie_tok[node] = t

        # Collect S_L (proper suffixes) and S_R (proper prefixes) and compute exact F_L, F_R
        self.S_L = C.defaultdict(list)
        self.S_R = C.defaultdict(list)
        for t in range(256, self.n):
            b = self.vocab[t]
            lb = len(b)
            for j in range(1, lb):
                self.S_L[b[j:]].append(t)
                self.S_R[b[:j]].append(t)

        # F_L[s] = None if s not in S_L; [] if universally open; [(y0, y1), ...] otherwise
        self.F_L = {}
        for s, toks in self.S_L.items():
            cur = self.get_incomp_R(toks[0])
            if cur:
                for u in toks[1:]:
                    cur = intersect_intervals(cur, self.get_incomp_R(u))
                    if not cur:
                        break
            self.F_L[s] = cur

        self.F_R = {}
        for p, toks in self.S_R.items():
            cur = self.get_incomp_L(toks[0])
            if cur:
                for v in toks[1:]:
                    cur = intersect_intervals(cur, self.get_incomp_L(v))
                    if not cur:
                        break
            self.F_R[p] = cur

        # Substring set for m=1 single-token cover check (only needed when |B| < max_len)
        self._compat_cache = {}
        self.init_s = time.perf_counter() - t0

    def compatible(self, u, v):
        key = (u, v)
        res = self._compat_cache.get(key)
        if res is not None:
            return res
        a = self._rspine[u]
        b = self._lspine[v]
        la, lb = len(a), len(b)
        i = j = 0
        n = self.n
        ranks = self.ranks
        vocab = self.vocab
        tree = self.tree
        while True:
            ln = a[i + 1] if i + 1 < la else n
            rn = b[j + 1] if j + 1 < lb else n
            cross = ranks.get(vocab[a[i]] + vocab[b[j]], n)
            if cross < ln and cross <= rn and tree[cross] == (a[i], b[j]):
                self._compat_cache[key] = False
                return False
            if ln == n and rn == n:
                self._compat_cache[key] = True
                return True
            if ln <= rn:
                i += 1
            else:
                j += 1

    def phi_L(self, s, v):
        """True iff exists u in S_L[s] with compatible(u, v)."""
        ivs = self.F_L.get(s)
        if ivs is None:
            return False
        if not ivs:
            return True
        return not in_intervals(self.Y[v], ivs)

    def phi_R(self, u, p):
        """True iff exists v in S_R[p] with compatible(u, v)."""
        ivs = self.F_R.get(p)
        if ivs is None:
            return False
        if not ivs:
            return True
        return not in_intervals(self.X[u], ivs)

    def has_spanning_token(self, B):
        """True iff B is a substring of some single dictionary token (m=1 case)."""
        if len(B) > self.max_len:
            return False
        # Fast check: if len(B) >= 2, B must be a substring of some token of len >= len(B)
        # Note: if B itself is in ranks, B is a spanning token!
        if B in self.ranks or B in self.S_L or B in self.S_R:
            return True
        # Check proper internal factors only if len(B) <= max_len - 2
        if len(B) <= self.max_len - 2:
            for t in range(256, self.n):
                if len(self.vocab[t]) >= len(B) + 2 and B in self.vocab[t]:
                    return True
        return False

    def analyze_block(self, B, need_witness=False):
        """Run exact forward/backward reachability on block B.
        Returns dict with universal cuts, min frontier width, and exact work counts.
        """
        m = len(B)
        stats = {
            "len": m,
            "trie_steps": 0,
            "tokens_matched": 0,
            "left_overhang_cuts": 0,
            "right_overhang_cuts": 0,
            "phi_L_calls": 0,
            "phi_R_calls": 0,
            "compat_calls": 0,
            "l_reach_tokens": 0,
            "live_tokens": 0,
        }

        # 1. Enumerate all matching tokens strictly inside B: starts[a] = [(b, tok), ...]
        starts = [[] for _ in range(m)]
        ends = [[] for _ in range(m + 1)]
        tc = self.trie_children
        tt = self.trie_tok
        for a in range(m):
            node = 0
            for b in range(a, m):
                stats["trie_steps"] += 1
                nxt = tc[node].get(B[b])
                if nxt is None:
                    break
                node = nxt
                tok = tt[node]
                if tok != -1:
                    starts[a].append((b + 1, tok))
                    ends[b + 1].append((a, tok))
                    stats["tokens_matched"] += 1

        # 2. Identify valid left overhang cuts j in [1, min(m-1, max_len-1)] and right overhang cuts k
        left_oh = set()
        for j in range(1, min(m, self.max_len)):
            if B[:j] in self.F_L:
                left_oh.add(j)
        stats["left_overhang_cuts"] = len(left_oh)

        right_oh = set()
        for k in range(max(1, m - self.max_len + 1), m):
            if B[k:] in self.F_R:
                right_oh.add(k)
        stats["right_overhang_cuts"] = len(right_oh)

        # 3. Forward pass: L_reach[(a, b, tok)]
        # Store reachable tokens ending at each position a: l_at_end[a] = [tok, ...]
        l_at_end = [[] for _ in range(m + 1)]
        l_reach = set()
        # For witness reconstruction: parent_L[(a, b, tok)] = ('BOS',) | ('OH_L', s) | ('TOK', pa, a, ptok)
        parent_L = {}

        for a in range(m):
            prev_toks = l_at_end[a]
            has_oh_l = a in left_oh
            if a != 0 and not prev_toks and not has_oh_l:
                continue
            s_key = B[:a] if has_oh_l else None
            for b, tok in starts[a]:
                ok = False
                if a == 0:
                    ok = True
                    if need_witness:
                        parent_L[(a, b, tok)] = ("BOS",)
                else:
                    if has_oh_l:
                        stats["phi_L_calls"] += 1
                        if self.phi_L(s_key, tok):
                            ok = True
                            if need_witness:
                                parent_L[(a, b, tok)] = ("OH_L", s_key)
                    if not ok:
                        for pa, ptok in prev_toks:
                            stats["compat_calls"] += 1
                            if self.compatible(ptok, tok):
                                ok = True
                                if need_witness:
                                    parent_L[(a, b, tok)] = ("TOK", pa, a, ptok)
                                break
                if ok:
                    l_reach.add((a, b, tok))
                    l_at_end[b].append((a, tok))
                    stats["l_reach_tokens"] += 1

        # 4. Backward pass: R_reach only over L_reach tokens!
        # r_at_start[b] = [(nb, ntok), ...] for tokens in live = L_reach & R_reach
        r_at_start = [[] for _ in range(m + 1)]
        live = set()
        parent_R = {}

        # Group l_reach by end position b descending
        l_by_end = [[] for _ in range(m + 1)]
        for a, b, tok in l_reach:
            l_by_end[b].append((a, tok))

        for b in range(m, 0, -1):
            next_toks = r_at_start[b]
            has_oh_r = b in right_oh
            if b != m and not next_toks and not has_oh_r:
                continue
            p_key = B[b:] if has_oh_r else None
            for a, tok in l_by_end[b]:
                ok = False
                if b == m:
                    ok = True
                    if need_witness:
                        parent_R[(a, b, tok)] = ("EOS",)
                else:
                    if has_oh_r:
                        stats["phi_R_calls"] += 1
                        if self.phi_R(tok, p_key):
                            ok = True
                            if need_witness:
                                parent_R[(a, b, tok)] = ("OH_R", p_key)
                    if not ok:
                        for nb, ntok in next_toks:
                            stats["compat_calls"] += 1
                            if self.compatible(tok, ntok):
                                ok = True
                                if need_witness:
                                    parent_R[(a, b, tok)] = ("TOK", b, nb, ntok)
                                break
                if ok:
                    live.add((a, b, tok))
                    r_at_start[a].append((b, tok))
                    stats["live_tokens"] += 1

        # 5. Check direct 2-overhang meeting at cut j (only possible if m <= 2*max_len - 2)
        # If u in S_L[B[:j]] and v in S_R[B[j:]] are compatible, that path crosses all cuts != j,
        # and splits at j!
        oh2_cuts = set()
        if m <= 2 * self.max_len - 2:
            for j in left_oh & right_oh:
                # Exists u in S_L[B[:j]], v in S_R[B[j:]] compatible?
                # Quick exact check: for each u in S_L[B[:j]], check phi_R(u, B[j:])
                p_key = B[j:]
                for u in self.S_L[B[:j]]:
                    if self.phi_R(u, p_key):
                        oh2_cuts.add(j)
                        break

        # 6. Check m=1 single spanning token
        spanning = self.has_spanning_token(B)

        # 7. For each interior cut c in 1..m-1, count crossing live tokens + overhanging tokens!
        # Also compute baseline: "no dictionary token crosses c" (within B or overhanging)
        # A live token (a, b, tok) crosses c iff a < c < b.
        # A left overhang ending at j (that reaches a live token starting at j, or is in oh2_cuts) crosses all c < j!
        # A right overhang starting at k (reached by a live token ending at k, or is in oh2_cuts) crosses all c > k!
        live_left_oh_max = 0
        for j in left_oh:
            if j in oh2_cuts:
                live_left_oh_max = max(live_left_oh_max, j)
            else:
                s_key = B[:j]
                for nb, ntok in r_at_start[j]:
                    if self.phi_L(s_key, ntok):
                        live_left_oh_max = max(live_left_oh_max, j)
                        break

        live_right_oh_min = m
        for k in right_oh:
            if k in oh2_cuts:
                live_right_oh_min = min(live_right_oh_min, k)
            else:
                p_key = B[k:]
                for a, b, tok in live:
                    if b == k and self.phi_R(tok, p_key):
                        live_right_oh_min = min(live_right_oh_min, k)
                        break

        # Crossing counts per interior cut c
        cross_live = [0] * m
        for a, b, tok in live:
            for c in range(a + 1, b):
                cross_live[c] += 1
        for c in range(1, live_left_oh_max):
            cross_live[c] += 1
        for c in range(live_right_oh_min + 1, m):
            cross_live[c] += 1
        if spanning:
            for c in range(1, m):
                cross_live[c] += 1

        # Baseline: no dictionary token (inside B, or left/right overhang) crosses c
        cross_dict = [0] * m
        for a in range(m):
            for b, tok in starts[a]:
                for c in range(a + 1, b):
                    cross_dict[c] += 1
        max_l_oh = max(left_oh) if left_oh else 0
        min_r_oh = min(right_oh) if right_oh else m
        for c in range(1, max_l_oh):
            cross_dict[c] += 1
        for c in range(min_r_oh + 1, m):
            cross_dict[c] += 1
        if spanning:
            for c in range(1, m):
                cross_dict[c] += 1

        universal_cuts = [c for c in range(1, m) if cross_live[c] == 0]
        dict_only_cuts = [c for c in range(1, m) if cross_dict[c] == 0]

        # Frontier width at each cut c: number of distinct live tokens crossing c + (1 if any live token ends at c)
        # Note: when cross_live[c] == 0, every live path splits at c (frontier width = 0 crossing, 1 split).
        min_crossing = min(cross_live[1:]) if m > 1 else 0

        res = {
            "universal_cuts": universal_cuts,
            "dict_only_cuts": dict_only_cuts,
            "has_universal_cut": len(universal_cuts) > 0,
            "has_dict_only_cut": len(dict_only_cuts) > 0,
            "min_crossing_live": min_crossing,
            "spanning": spanning,
            "stats": stats,
        }
        if need_witness:
            res["_live"] = live
            res["_parent_L"] = parent_L
            res["_parent_R"] = parent_R
        return res

    def reconstruct_crossing_witness(self, B, res, cut_c):
        """Given a live token crossing cut_c, reconstruct concrete (u_bytes, v_bytes) such that
        tiktoken raw encoding of (u_bytes + B + v_bytes) eliminates cut_c!"""
        live = res["_live"]
        parent_L = res["_parent_L"]
        parent_R = res["_parent_R"]
        m = len(B)
        # Find a live token (a, b, tok) with a < cut_c < b
        target = None
        for item in live:
            if item[0] < cut_c < item[1]:
                target = item
                break
        if target is None:
            return None

        # Walk left from target to BOS or OH_L
        cur = target
        while True:
            info = parent_L[cur]
            if info[0] == "BOS":
                u_bytes = b""
                break
            elif info[0] == "OH_L":
                s_key = info[1]
                # Find an actual u in S_L[s_key] compatible with cur[2]
                u_tok = None
                for u in self.S_L[s_key]:
                    if self.compatible(u, cur[2]):
                        u_tok = u
                        break
                assert u_tok is not None
                u_bytes = self.vocab[u_tok][:-len(s_key)]
                break
            else:
                _, pa, pb, ptok = info
                cur = (pa, pb, ptok)

        # Walk right from target to EOS or OH_R
        cur = target
        while True:
            info = parent_R[cur]
            if info[0] == "EOS":
                v_bytes = b""
                break
            elif info[0] == "OH_R":
                p_key = info[1]
                v_tok = None
                for v in self.S_R[p_key]:
                    if self.compatible(cur[2], v):
                        v_tok = v
                        break
                assert v_tok is not None
                v_bytes = self.vocab[v_tok][len(p_key):]
                break
            else:
                _, na, nb, ntok = info
                cur = (na, nb, ntok)

        return u_bytes, v_bytes


def get_token_cuts(enc, data):
    """Return set of interior byte boundary offsets in tiktoken raw encoding of data."""
    ids = enc._encode_single_piece(data)
    cuts = set()
    pos = 0
    for tid in ids:
        pos += len(enc.decode_single_token_bytes(tid))
        cuts.add(pos)
    return cuts


def build_workloads():
    # 1. Python stdlib source code (raw slices from real stdlib modules)
    src_texts = []
    for mod in (difflib, tarfile, inspect, dis, urllib.parse):
        src_texts.append(inspect.getsource(mod).encode("utf-8"))
    code_blob = b"\n".join(src_texts)

    # 2. Multilingual CJK / Japanese / Arabic long raw texts (realistic non-English runs)
    zh_para = (
        "自然语言处理中的字节对编码算法通过贪心合并高频相邻字节对构建词表，在多语言文本编码任务中，"
        "由于中文和日文字符通常由三个字节组成且缺乏空格分隔，预分词后往往形成较长的连续字节片段。"
        "如果仅依赖单线程从左到右回溯编码，长片段内部的左涟漪传播会阻碍并行化，因此研究仅依赖局部块字节"
        "即可严格认证的上下文无关同步边界具有重要的理论价值与工程意义。在固定规范词表与两两可复合条件下，"
        "我们可以把数万个可能伸入块内的首尾词元坍缩为极小禁止区间集合，从而在常数次比较内完成精确判定。"
    ).encode("utf-8")

    ja_para = (
        "自然言語処理におけるバイトペアエンコーディングの厳密な並列化と同期境界の解析は、"
        "日本語のように空白による分かち書きが存在しない言語において特に重要である。"
        "生産環境の語彙表では一文字が複数バイトで構成されるため、正規表現による事前分割の後でも"
        "長い連続バイト列が残存し、従来の逐次バックトラック手法では並列実行が困難となる。"
        "ブロック内部のバイト列のみから外部文脈に依存しない普遍的な境界を低コストで認証できれば、"
        "厳密な出力一致を保ったまま任意の長文を安全に分割して同時処理することが可能になる。"
    ).encode("utf-8")

    ar_para = (
        "تعتمد خوارزمية ترميز أزواج البايتات في معالجة اللغة الطبيعية على دمج الرموز المتجاورة وفق ترتيب أولوية ثابت. "
        "في النصوص متعددة اللغات مثل العربية والصينية واليابانية، تمثل الحروف بعدة بايتات مما يؤدي إلى مقاطع طويلة "
        "بعد التقسيم الأولي، ويجعل التزامن الدقيق للحدود الداخلية داخل الكتل مسألة رياضية أساسية للترميز المتوازي الدقيق."
    ).encode("utf-8")

    # 3. Periodic / repetitive stress strings
    periodic_blobs = [
        b" " * 256,
        b"a" * 256,
        b"ab" * 128,
        b"abc" * 90,
        b"0123456789" * 26,
        b"    \n" * 52,
        "中文测试".encode("utf-8") * 24,
        "テスト文字列".encode("utf-8") * 16,
    ]

    return {
        "python_code": code_blob,
        "chinese_utf8": zh_para,
        "japanese_utf8": ja_para,
        "arabic_utf8": ar_para,
        "periodic_stress": periodic_blobs,
    }


def slice_blocks(blob, width, max_blocks, rng):
    if isinstance(blob, list):
        out = []
        for b in blob:
            if len(b) >= width:
                out.append(b[:width])
                if len(b) >= 2 * width:
                    out.append(b[width // 2 : width // 2 + width])
        return out[:max_blocks]
    n = len(blob)
    if n < width:
        return []
    step = max(1, (n - width) // max_blocks)
    starts = list(range(0, n - width + 1, step))[:max_blocks]
    return [blob[s : s + width] for s in starts]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vocabs", nargs="+", default=["cl100k_base", "o200k_base"])
    ap.add_argument("--widths", nargs="+", type=int, default=[16, 24, 32, 48, 64])
    ap.add_argument("--blocks", type=int, default=40)
    ap.add_argument("--out", default=str(pathlib.Path(__file__).with_name("sync_coalescence_results.json")))
    args = ap.parse_args()

    workloads = build_workloads()
    rng = random.Random(20261208)
    all_results = {}

    for v in args.vocabs:
        print(f"\n================ {v} ================", flush=True)
        syncer = ExactBlockSync(v)
        print(f"Init {v} in {syncer.init_s:.2f}s", flush=True)

        # 1. Constructive Verification against native tiktoken on 30 real blocks (width=32)
        ver_blocks = (
            slice_blocks(workloads["python_code"], 32, 10, rng)
            + slice_blocks(workloads["chinese_utf8"], 32, 10, rng)
            + slice_blocks(workloads["japanese_utf8"], 32, 10, rng)
        )
        pos_verified = 0
        neg_witness_verified = 0
        random_contexts = [
            b"", b" ", b"e", b"the ", b"\n    ", b"def ", b"000",
            "的".encode("utf-8"), "の".encode("utf-8"), b"\xe4\xb8", b"\xe3\x81",
        ]
        for B in ver_blocks:
            res = syncer.analyze_block(B, need_witness=True)
            # Check positive universal cuts under 20 random (u, v) pairs with native tiktoken
            if res["universal_cuts"]:
                for _ in range(20):
                    u = rng.choice(random_contexts)
                    w = rng.choice(random_contexts)
                    cuts = get_token_cuts(syncer.enc, u + B + w)
                    for c in res["universal_cuts"]:
                        assert (len(u) + c) in cuts, f"Universal cut {c} violated by u={u!r}, w={w!r}!"
                pos_verified += len(res["universal_cuts"]) * 20
            # Check negative (uncertified) cuts by reconstructing concrete crossing witness!
            uncert = [c for c in range(1, len(B)) if c not in res["universal_cuts"]]
            for c in uncert[:3]:
                wit = syncer.reconstruct_crossing_witness(B, res, c)
                if wit is not None:
                    u_b, v_b = wit
                    cuts = get_token_cuts(syncer.enc, u_b + B + v_b)
                    assert (len(u_b) + c) not in cuts, f"Witness failed to eliminate cut {c}!"
                    neg_witness_verified += 1
        print(
            f"Verification ({v}): {pos_verified} positive cut-context checks OK, "
            f"{neg_witness_verified} negative crossing witnesses OK (0 errors).",
            flush=True,
        )

        # 2. Full sweep across workloads and widths
        vocab_res = {
            "init_s": round(syncer.init_s, 2),
            "verification": {
                "positive_cut_context_checks": pos_verified,
                "negative_witness_checks": neg_witness_verified,
                "errors": 0,
            },
            "workloads": {},
        }

        for wname, blob in workloads.items():
            vocab_res["workloads"][wname] = {}
            for W in args.widths:
                blocks = slice_blocks(blob, W, args.blocks, rng)
                if not blocks:
                    continue
                n_blk = len(blocks)
                n_univ = 0
                n_dict_only = 0
                tot_univ_cuts = 0
                tot_dict_cuts = 0
                min_cross_dist = C.Counter()
                agg = C.Counter()
                for B in blocks:
                    r = syncer.analyze_block(B, need_witness=False)
                    if r["has_universal_cut"]:
                        n_univ += 1
                    if r["has_dict_only_cut"]:
                        n_dict_only += 1
                    tot_univ_cuts += len(r["universal_cuts"])
                    tot_dict_cuts += len(r["dict_only_cuts"])
                    min_cross_dist[r["min_crossing_live"]] += 1
                    for k, val in r["stats"].items():
                        agg[k] += val

                cell = {
                    "blocks": n_blk,
                    "certified_block_pct": round(100.0 * n_univ / n_blk, 1),
                    "dict_only_block_pct": round(100.0 * n_dict_only / n_blk, 1),
                    "avg_universal_cuts": round(tot_univ_cuts / n_blk, 2),
                    "avg_dict_only_cuts": round(tot_dict_cuts / n_blk, 2),
                    "min_crossing_live_hist": dict(sorted(min_cross_dist.items())),
                    "avg_left_oh_cuts": round(agg["left_overhang_cuts"] / n_blk, 2),
                    "avg_right_oh_cuts": round(agg["right_overhang_cuts"] / n_blk, 2),
                    "avg_live_tokens": round(agg["live_tokens"] / n_blk, 2),
                    "avg_l_reach_tokens": round(agg["l_reach_tokens"] / n_blk, 2),
                    "avg_compat_calls": round(agg["compat_calls"] / n_blk, 2),
                    "avg_phi_calls": round((agg["phi_L_calls"] + agg["phi_R_calls"]) / n_blk, 2),
                    "compat_calls_per_byte": round(agg["compat_calls"] / (n_blk * W), 2),
                }
                vocab_res["workloads"][wname][f"W={W}"] = cell
                print(
                    f"  {wname:15s} W={W:2d} | cert={cell['certified_block_pct']:5.1f}% "
                    f"(dict_only={cell['dict_only_block_pct']:5.1f}%) | "
                    f"univ_cuts={cell['avg_universal_cuts']:5.2f} | "
                    f"live_toks={cell['avg_live_tokens']:6.1f} | "
                    f"compat/B={cell['compat_calls_per_byte']:5.2f} | "
                    f"min_cross={cell['min_crossing_live_hist']}",
                    flush=True,
                )

        all_results[v] = vocab_res

    pathlib.Path(args.out).write_text(json.dumps(all_results, indent=2), encoding="utf-8")
    print(f"\nSaved to {args.out}", flush=True)


if __name__ == "__main__":
    main()
