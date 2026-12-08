"""Exact mathematical analysis of Markov overhang collapse (Phi_L, Phi_R) on production BPE vocabularies.

For every proper suffix s of a dictionary token (left overhang) and every proper prefix p
(right overhang), computes the EXACT forbidden partner set:
    F_L(s) = intersection_{u in S_L(s)} Incomp_R(u)   (as disjoint Y-intervals)
    F_R(p) = intersection_{v in S_R(p)} Incomp_L(v)   (as disjoint X-intervals)

Theorem:
    Phi_L(s, v) := exists u in S_L(s) s.t. compatible(u, v)  <==>  Y[v] not in F_L(s).
    Phi_R(u, p) := exists v in S_R(p) s.t. compatible(u, v)  <==>  X[u] not in F_R(p).

Verifies 100% agreement against independent native tiktoken raw pairwise encoding.
"""
import argparse
import bisect
import collections as C
import json
import pathlib
import random
import time
import tiktoken


def merge_intervals(ivs):
    """Merge a list of closed integer intervals [(a, b), ...] into canonical disjoint sorted intervals."""
    if not ivs:
        return []
    ivs.sort()
    out = [ivs[0]]
    for a, b in ivs[1:]:
        pa, pb = out[-1]
        if a <= pb + 1:
            if b > pb:
                out[-1] = (pa, b)
        else:
            out.append((a, b))
    return out


def intersect_intervals(A, B):
    """Intersect two canonical sorted lists of disjoint closed integer intervals."""
    if not A or not B:
        return []
    out = []
    i = j = 0
    la, lb = len(A), len(B)
    while i < la and j < lb:
        a0, a1 = A[i]
        b0, b1 = B[j]
        lo = a0 if a0 > b0 else b0
        hi = a1 if a1 < b1 else b1
        if lo <= hi:
            out.append((lo, hi))
        if a1 < b1:
            i += 1
        else:
            j += 1
    return out


def in_intervals(x, ivs):
    """Return True iff integer x is in canonical sorted disjoint closed intervals ivs."""
    if not ivs:
        return False
    lo, hi = 0, len(ivs) - 1
    while lo <= hi:
        mid = (lo + hi) >> 1
        a, b = ivs[mid]
        if x < a:
            hi = mid - 1
        elif x > b:
            lo = mid + 1
        else:
            return True
    return False


def build_vocab_geometry(enc_name):
    t0 = time.perf_counter()
    enc = tiktoken.get_encoding(enc_name)
    ranks = enc._mergeable_ranks
    n = len(ranks)
    vocab = [None] * n
    for b, r in ranks.items():
        vocab[r] = b
    assert all(v is not None for v in vocab)
    assert all(len(vocab[i]) == 1 for i in range(256))

    # Build canonical merge tree for every nonbyte token
    tree = {}
    for t in range(256, n):
        b = vocab[t]
        # Exact canonical split via greedy merges restricted to rank < t
        parts = [ranks[bytes((x,))] for x in b]
        while len(parts) > 2:
            best_r = t
            best_i = -1
            for i in range(len(parts) - 1):
                r = ranks.get(vocab[parts[i]] + vocab[parts[i + 1]])
                if r is not None and r < best_r:
                    best_r = r
                    best_i = i
            assert best_i >= 0, (t, b, parts)
            parts[best_i:best_i + 2] = [best_r]
        a, c = parts[0], parts[1]
        assert ranks[vocab[a] + vocab[c]] == t
        tree[t] = (a, c)

    # Build left fringe forest (parent = right child) and right fringe forest (parent = left child)
    def build_forest(side):
        kids = [[] for _ in range(n)]
        for t in range(256, n):
            kids[tree[t][side]].append(t)
        # Note: iterating t in ascending order keeps kids[u] sorted by rank!
        lo = [0] * n
        pos = [0] * n
        order = []
        # Iterative DFS to avoid recursion limits
        for root in range(n):
            if root in tree:
                continue
            stack = [(root, 0)]
            while stack:
                u, state = stack.pop()
                if state == 0:
                    lo[u] = len(order)
                    stack.append((u, 1))
                    for ch in reversed(kids[u]):
                        stack.append((ch, 0))
                else:
                    pos[u] = len(order)
                    order.append(u)
        assert len(order) == n
        return kids, lo, pos, order

    lf = build_forest(1)  # left fringe: parent = right child (b)
    rf = build_forest(0)  # right fringe: parent = left child (a)

    def interval_for(f, t, r, strict):
        kids, lo, pos, _ = f
        ks = kids[t]
        i = (bisect.bisect_right if strict else bisect.bisect_left)(ks, r)
        return (lo[ks[i]] if i < len(ks) else pos[t], pos[t])

    # For each rule r=(a,b):
    #   x_iv(r) = interval in lf (tokens u whose right spine hits a before dying at > r)
    #   y_iv(r) = interval in rf (tokens v whose left spine hits b before dying at >= r)
    # Group by a (for Incomp_R) and by b (for Incomp_L), sorted by rule rank r
    byleft = [[] for _ in range(n)]   # a -> [(r, y0, y1), ...]
    byright = [[] for _ in range(n)]  # b -> [(r, x0, x1), ...]
    for r in range(256, n):
        a, b = tree[r]
        x0, x1 = interval_for(lf, a, r, True)
        y0, y1 = interval_for(rf, b, r, False)
        byleft[a].append((r, y0, y1))
        byright[b].append((r, x0, x1))

    # Extract rank lists for fast bisect
    byleft_r = [[x[0] for x in lst] for lst in byleft]
    byright_r = [[x[0] for x in lst] for lst in byright]

    # Precompute right-spine (for u -> Incomp_R) and left-spine (for v -> Incomp_L)
    # Right spine of u: [(node, death_rank), ...], where death_rank of top u is INF
    INF = n + 1
    incomp_R_cache = {}
    incomp_L_cache = {}

    def get_incomp_R(u):
        res = incomp_R_cache.get(u)
        if res is not None:
            return res
        ivs = []
        cur = u
        death = INF
        while True:
            lst = byleft[cur]
            if lst:
                idx = bisect.bisect_left(byleft_r[cur], death)
                for k in range(idx):
                    _, y0, y1 = lst[k]
                    ivs.append((y0, y1))
            if cur < 256:
                break
            death = cur
            cur = tree[cur][1]  # right child
        res = merge_intervals(ivs)
        incomp_R_cache[u] = res
        return res

    def get_incomp_L(v):
        res = incomp_L_cache.get(v)
        if res is not None:
            return res
        ivs = []
        cur = v
        death = INF
        while True:
            lst = byright[cur]
            if lst:
                # Note: right side uses r <= death (non-strict), and death is either INF or a distinct rank
                idx = bisect.bisect_right(byright_r[cur], death)
                for k in range(idx):
                    _, x0, x1 = lst[k]
                    ivs.append((x0, x1))
            if cur < 256:
                break
            death = cur
            cur = tree[cur][0]  # left child
        res = merge_intervals(ivs)
        incomp_L_cache[v] = res
        return res

    elapsed = time.perf_counter() - t0
    return {
        "enc": enc,
        "vocab": vocab,
        "ranks": ranks,
        "n": n,
        "tree": tree,
        "X": lf[2],
        "Y": rf[2],
        "get_incomp_R": get_incomp_R,
        "get_incomp_L": get_incomp_L,
        "build_s": elapsed,
    }


def analyze_overhangs(geo, enc_name, verify_samples=5000):
    t0 = time.perf_counter()
    vocab = geo["vocab"]
    n = geo["n"]
    X = geo["X"]
    Y = geo["Y"]
    get_incomp_R = geo["get_incomp_R"]
    get_incomp_L = geo["get_incomp_L"]
    enc = geo["enc"]

    # Collect proper suffixes S_L(s) and proper prefixes S_R(p)
    # Iterating t in ascending rank order automatically puts smallest-rank (most permissive) tokens first!
    S_L = C.defaultdict(list)
    S_R = C.defaultdict(list)
    max_len = 0
    for t in range(256, n):
        b = vocab[t]
        lb = len(b)
        if lb > max_len:
            max_len = lb
        for j in range(1, lb):
            S_L[b[j:]].append(t)   # proper suffix of length lb - j
            S_R[b[:j]].append(t)   # proper prefix of length j

    def compute_side(S_map, get_incomp):
        F_map = {}
        stats_by_len = C.defaultdict(lambda: {
            "count": 0,
            "total_overhang_tokens": 0,
            "max_overhang_tokens": 0,
            "universally_open": 0,
            "nonempty_forbidden": 0,
            "total_forbidden_intervals": 0,
            "max_forbidden_intervals": 0,
            "total_forbidden_tokens": 0,
            "tokens_inspected_to_collapse": 0,
            "single_token_overhangs": 0,
            "multi_token_universally_open": 0,
            "multi_token_nonempty": 0,
        })
        for key, toks in S_map.items():
            lk = len(key)
            bucket = lk if lk <= 4 else 5  # 1, 2, 3, 4, 5+
            st = stats_by_len[bucket]
            nt = len(toks)
            st["count"] += 1
            st["total_overhang_tokens"] += nt
            if nt > st["max_overhang_tokens"]:
                st["max_overhang_tokens"] = nt
            if nt == 1:
                st["single_token_overhangs"] += 1

            # Intersect Incomp sets, stopping as soon as empty!
            cur = get_incomp(toks[0])
            inspected = 1
            if cur:
                for u in toks[1:]:
                    cur = intersect_intervals(cur, get_incomp(u))
                    inspected += 1
                    if not cur:
                        break
            st["tokens_inspected_to_collapse"] += inspected
            if not cur:
                st["universally_open"] += 1
                if nt > 1:
                    st["multi_token_universally_open"] += 1
            else:
                F_map[key] = cur
                st["nonempty_forbidden"] += 1
                if nt > 1:
                    st["multi_token_nonempty"] += 1
                ni = len(cur)
                st["total_forbidden_intervals"] += ni
                if ni > st["max_forbidden_intervals"]:
                    st["max_forbidden_intervals"] = ni
                st["total_forbidden_tokens"] += sum(b - a + 1 for a, b in cur)
        return F_map, stats_by_len

    F_L, stats_L = compute_side(S_L, get_incomp_R)
    F_R, stats_R = compute_side(S_R, get_incomp_L)
    compute_s = time.perf_counter() - t0

    # Independent verification against native tiktoken raw pairwise encoding!
    rng = random.Random(20261208)
    raw_enc = enc._encode_single_piece

    def verify_side(side_name, S_map, F_map, coord):
        all_keys = list(S_map.keys())
        nonempty_keys = list(F_map.keys())
        checked = 0
        positive_forbidden = 0
        # 1. Sample random keys and random partner tokens
        # 2. Focus half of samples on nonempty forbidden keys and partners inside/near forbidden intervals
        for idx in range(verify_samples):
            if idx < verify_samples // 2 and nonempty_keys:
                key = rng.choice(nonempty_keys)
                ivs = F_map[key]
                # Half inside a forbidden interval, half random
                if idx % 2 == 0:
                    a, b = rng.choice(ivs)
                    # Pick a token with coordinate in [a, b]
                    # Use random search or direct map; let's build inv coord lazily outside
                    target_y = rng.randint(a, b)
                    partner = inv_coord[target_y]
                else:
                    partner = rng.randrange(n)
            else:
                key = rng.choice(all_keys)
                partner = rng.randrange(n)

            pred_forbidden = in_intervals(coord[partner], F_map.get(key, ()))
            # Independent check against tiktoken raw BPE!
            toks = S_map[key]
            if not pred_forbidden:
                # Claim: EXISTS u in toks compatible with partner.
                # Verify by finding an actual witness u in toks!
                # Check first few (often hits on toks[0..5]), fallback to all toks
                found = False
                for u in toks:
                    if side_name == "L":
                        ids = raw_enc(vocab[u] + vocab[partner])
                        if ids == [u, partner]:
                            found = True
                            break
                    else:
                        ids = raw_enc(vocab[partner] + vocab[u])
                        if ids == [partner, u]:
                            found = True
                            break
                assert found, f"False open on {side_name}: key={key!r}, partner={partner}"
            else:
                # Claim: ALL u in toks are INCOMPATIBLE with partner.
                # If |toks| <= 64, exhaustively check EVERY u in toks; else check 64 sampled u!
                positive_forbidden += 1
                check_toks = toks if len(toks) <= 64 else rng.sample(toks, 64)
                for u in check_toks:
                    if side_name == "L":
                        ids = raw_enc(vocab[u] + vocab[partner])
                        assert ids != [u, partner], f"False forbidden on L: key={key!r}, u={u}, partner={partner}"
                    else:
                        ids = raw_enc(vocab[partner] + vocab[u])
                        assert ids != [partner, u], f"False forbidden on R: key={key!r}, u={u}, partner={partner}"
            checked += 1
        return {"checked": checked, "positive_forbidden_checked": positive_forbidden, "errors": 0}

    inv_Y = [0] * n
    for t, y in enumerate(Y):
        inv_Y[y] = t
    inv_coord = inv_Y
    ver_L = verify_side("L", S_L, F_L, Y)

    inv_X = [0] * n
    for t, x in enumerate(X):
        inv_X[x] = t
    inv_coord = inv_X
    ver_R = verify_side("R", S_R, F_R, X)

    def summarize(stats_by_len):
        tot = {
            "distinct_keys": sum(v["count"] for v in stats_by_len.values()),
            "total_overhang_tokens": sum(v["total_overhang_tokens"] for v in stats_by_len.values()),
            "universally_open": sum(v["universally_open"] for v in stats_by_len.values()),
            "nonempty_forbidden": sum(v["nonempty_forbidden"] for v in stats_by_len.values()),
            "total_forbidden_intervals": sum(v["total_forbidden_intervals"] for v in stats_by_len.values()),
            "max_forbidden_intervals": max(v["max_forbidden_intervals"] for v in stats_by_len.values()),
            "single_token_overhangs": sum(v["single_token_overhangs"] for v in stats_by_len.values()),
            "multi_token_universally_open": sum(v["multi_token_universally_open"] for v in stats_by_len.values()),
            "multi_token_nonempty": sum(v["multi_token_nonempty"] for v in stats_by_len.values()),
            "avg_tokens_inspected_to_collapse": round(
                sum(v["tokens_inspected_to_collapse"] for v in stats_by_len.values())
                / max(1, sum(v["count"] for v in stats_by_len.values())),
                3,
            ),
        }
        by_len_out = {}
        for k in sorted(stats_by_len):
            label = f"len={k}" if k <= 4 else "len>=5"
            v = dict(stats_by_len[k])
            v["open_pct"] = round(100.0 * v["universally_open"] / max(1, v["count"]), 2)
            v["avg_overhang_tokens"] = round(v["total_overhang_tokens"] / max(1, v["count"]), 2)
            v["avg_forbidden_intervals_when_nonempty"] = round(
                v["total_forbidden_intervals"] / max(1, v["nonempty_forbidden"]), 2
            )
            by_len_out[label] = v
        return {"total": tot, "by_length": by_len_out}

    return {
        "vocab": enc_name,
        "n_tokens": n,
        "max_token_bytes": max_len,
        "geometry_build_s": round(geo["build_s"], 2),
        "collapse_compute_s": round(compute_s, 2),
        "left_overhang_Phi_L": summarize(stats_L),
        "right_overhang_Phi_R": summarize(stats_R),
        "verification_L": ver_L,
        "verification_R": ver_R,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vocabs", nargs="+", default=["cl100k_base", "o200k_base"])
    ap.add_argument("--verify", type=int, default=4000)
    ap.add_argument("--out", default=str(pathlib.Path(__file__).with_name("overhang_collapse_results.json")))
    args = ap.parse_args()

    results = {}
    for v in args.vocabs:
        print(f"=== {v} ===", flush=True)
        geo = build_vocab_geometry(v)
        res = analyze_overhangs(geo, v, verify_samples=args.verify)
        results[v] = res
        print(json.dumps(res, indent=2), flush=True)

    pathlib.Path(args.out).write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved to {args.out}", flush=True)


if __name__ == "__main__":
    main()
