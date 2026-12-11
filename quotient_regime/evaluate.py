"""Evaluate quotient_regime calibration selection and 4-panel held-out confirmation."""
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
from statistics import median
import sys

VOCABS = ("cl100k_base", "o200k_base")
CONTROLS = (
    "tiktoken",
    "rust_gems",
    "flat_fused",
    "byte_eager",
    "dense_a_bt",
    "dense_a_eager",
)
CANDIDATES = (
    "q123_sentinel",
    "q123_smooth_ascii",
    "q123_smooth_all",
    "q1c_sentinel",
    "q1c_smooth_ascii",
)
ALL_ARMS = CONTROLS + (
    "q1_pure_eager",
    "q1_coast_eager",
    "q12_arena_eager",
) + CANDIDATES


def cohort_of(suite: str, doc: str) -> str:
    if suite == "gutenberg":
        return "gutenberg"
    if suite == "wtq_tables":
        return "wtq_tables"
    if suite == "fresh":
        return "fresh_" + doc.split("__")[0]
    if doc.startswith("project__"):
        return f"{suite}_project"
    return f"{suite}_" + doc.split("__")[0]


def parse_logs(logs: list[Path]):
    tables = {}
    verifies = {}
    docs = {}
    # key -> [list of round ns values across all rounds]
    main_times = defaultdict(list)
    nc_times = defaultdict(list)
    front_times = defaultdict(list)
    for log_path in logs:
        seed_label = log_path.parent.name
        with log_path.open(newline="") as f:
            for row in csv.reader(f):
                if not row:
                    continue
                tag = row[0]
                if tag == "Q_TABLES":
                    vocab = row[1]
                    vals = list(map(int, row[2:]))
                    tables[seed_label, vocab] = vals
                elif tag == "Q_VERIFY":
                    vocab = row[1]
                    verifies[seed_label, vocab] = list(map(int, row[2:]))
                elif tag == "Q_DOC":
                    _, suite, vocab, name, b_len, p_len, id_len = row
                    docs[seed_label, suite, vocab, name] = (int(b_len), int(p_len), int(id_len))
                elif tag == "Q_TIME":
                    _, suite, vocab, name, rnd, arm, ns = row
                    main_times[seed_label, suite, vocab, name, arm].append(int(ns))
                elif tag == "Q_NC_TIME":
                    _, suite, vocab, name, rnd, arm, ns = row
                    nc_times[seed_label, suite, vocab, name, arm].append(int(ns))
                elif tag == "Q_FRONT":
                    _, suite, vocab, name, rnd, arm, ns = row
                    front_times[seed_label, suite, vocab, name, arm].append(int(ns))
    return tables, verifies, docs, main_times, nc_times, front_times


def doc_medians(times_dict, seeds, suite, vocab, doc_names, arms):
    out = {}
    for seed in seeds:
        for d in doc_names:
            out[seed, d] = {arm: median(times_dict[seed, suite, vocab, d, arm]) for arm in arms}
    return out


def ratio_summary(by_seed_doc, seeds, docs, cand, ref_fn):
    per_doc_ratios = []
    per_seed = defaultdict(list)
    for d in docs:
        r_seeds = []
        for s in seeds:
            ts = by_seed_doc[s, d]
            r = ref_fn(ts) / ts[cand]
            r_seeds.append(r)
            per_seed[s].append(r)
        per_doc_ratios.append(median(r_seeds))
    wins = sum(1 for r in per_doc_ratios if r > 1.0)
    slowdowns = sorted(1.0 / r for r in per_doc_ratios)
    p95_slow = slowdowns[math.ceil(0.95 * len(slowdowns)) - 1]
    return {
        "n": len(docs),
        "median": median(per_doc_ratios),
        "wins": wins,
        "p95_slow": p95_slow,
        "seed_medians": {s: median(per_seed[s]) for s in seeds},
    }


def main():
    out_dir = Path(sys.argv[1])
    logs = sorted(out_dir.rglob("*.log"))
    assert logs, f"No .log files found under {out_dir}"
    tables, verifies, docs, main_times, nc_times, front_times = parse_logs(logs)
    seeds = sorted({s for (s, _, _, _) in docs})
    suites = sorted({suite for (_, suite, _, _) in docs})

    print("# Quotient-Regime Operator Results\n")
    print(f"Runners: {', '.join(seeds)} | Suites: {', '.join(suites)}\n")

    print("## 1. Automaton & Stratified Vocab Static Tables\n")
    print("| Runner | Vocab | Raw states | Live states | Min states | Byte classes | Dense A bytes | Quotient bytes | Ratio (A/Q) | Vocab arena bytes | Verify strings / raw checks / non-canon |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for (s, v), vals in sorted(tables.items()):
        raw_st, live_st, min_st, n_cls, da_b, q_b, q_ns, voc_b, voc_ns, pruned = vals
        ver = verifies[s, v]
        print(
            f"| {s} | {v} | {raw_st:,} | {live_st:,} | {min_st:,} | {n_cls} | "
            f"{da_b:,} | {q_b:,} | {da_b / q_b:.2f}× | {voc_b:,} | {ver[0]:,} / {ver[1]:,} / {ver[2]} |"
        )

    # Select best candidate strictly on calibration
    chosen = {}
    if "calibration" in suites:
        print("\n## 2. Calibration Selection (vs `dense_a_eager`, Disjoint from Held-Out Panels)\n")
        print("| Vocab | Candidate | Worst cohort median | Mean cohort median |")
        print("|---|---|---:|---:|")
        cal_docs_by_cohort = defaultdict(list)
        cal_all = sorted({d for (s, st, v, d) in docs if st == "calibration" and v == "cl100k_base"})
        for d in cal_all:
            cal_docs_by_cohort[cohort_of("calibration", d)].append(d)
        for v in VOCABS:
            m = doc_medians(main_times, seeds, "calibration", v, cal_all, ALL_ARMS)
            best_c = None
            best_score = (-1.0, -1.0)
            for cand in CANDIDATES:
                meds = [
                    ratio_summary(m, seeds, ds, cand, lambda ts: ts["dense_a_eager"])["median"]
                    for ds in cal_docs_by_cohort.values()
                ]
                score = (min(meds), sum(meds) / len(meds))
                print(f"| {v} | `{cand}` | {score[0]:.3f}× | {score[1]:.3f}× |")
                if score > best_score:
                    best_score = score
                    best_c = cand
            chosen[v] = best_c
        print(f"\n**Frozen Calibration Selection:** cl100k_base -> `{chosen['cl100k_base']}`, o200k_base -> `{chosen['o200k_base']}`\n")
    else:
        chosen = {v: "q123_smooth_ascii" for v in VOCABS}

    heldout = [s for s in suites if s != "calibration"]
    print("## 3. Held-Out Multi-Cohort Confirmation (Frozen Selection vs Strongest Non-Quotient Controls)\n")
    print("| Vocab | Cohort | n | Frozen arm | vs Best control | Wins | P95 slow | vs DenseA+Eager | vs DenseA+BT | Q1 only | Q12/Q1 | Q123/Q12 | Runner medians (vs Best) |")
    print("|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    all_summary = {}
    for v in VOCABS:
        cand = chosen[v]
        for st in heldout:
            st_docs = sorted({d for (_, s2, v2, d) in docs if s2 == st and v2 == v})
            m = doc_medians(main_times, seeds, st, v, st_docs, ALL_ARMS)
            by_coh = defaultdict(list)
            for d in st_docs:
                by_coh[cohort_of(st, d)].append(d)
            for coh, ds in sorted(by_coh.items()):
                r_best = ratio_summary(m, seeds, ds, cand, lambda ts: min(ts[c] for c in CONTROLS))
                r_dae = ratio_summary(m, seeds, ds, cand, lambda ts: ts["dense_a_eager"])
                r_dab = ratio_summary(m, seeds, ds, cand, lambda ts: ts["dense_a_bt"])
                r_q1 = ratio_summary(m, seeds, ds, "q1_pure_eager", lambda ts: ts["dense_a_eager"])
                r_q12 = ratio_summary(m, seeds, ds, "q12_arena_eager", lambda ts: ts["q1_pure_eager"])
                r_q123 = ratio_summary(m, seeds, ds, cand, lambda ts: ts["q12_arena_eager"])
                rmeds = " / ".join(f"{s}:{r_best['seed_medians'][s]:.3f}×" for s in seeds)
                print(
                    f"| {v} | {coh} | {r_best['n']} | `{cand}` | "
                    f"**{r_best['median']:.3f}×** | {r_best['wins']}/{r_best['n']} | {r_best['p95_slow']:.3f}× | "
                    f"{r_dae['median']:.3f}× | {r_dab['median']:.3f}× | "
                    f"{r_q1['median']:.3f}× | {r_q12['median']:.3f}× | {r_q123['median']:.3f}× | {rmeds} |"
                )
                all_summary[f"{v}:{coh}"] = dict(
                    best=r_best["median"], wins=r_best["wins"], n=r_best["n"],
                    vs_dense_a_eager=r_dae["median"], vs_dense_a_bt=r_dab["median"],
                )

    print("\n## 4. Cache-Forced-OFF Held-Out Contrast\n")
    nc_arms = ("nc_dense_a_bt", "nc_dense_a_eager", "nc_q123_sentinel", "nc_q123_smooth_ascii", "nc_q1c_smooth_ascii")
    print("| Vocab | Cohort | n | nc_q123_sentinel / nc_dense_a_eager | nc_q123_smooth_ascii / nc_dense_a_eager | nc_q123_smooth_ascii / nc_dense_a_bt |")
    print("|---|---|---:|---:|---:|---:|")
    for v in VOCABS:
        for st in heldout:
            st_docs = sorted({d for (_, s2, v2, d) in docs if s2 == st and v2 == v})
            m = doc_medians(nc_times, seeds, st, v, st_docs, nc_arms)
            by_coh = defaultdict(list)
            for d in st_docs:
                by_coh[cohort_of(st, d)].append(d)
            for coh, ds in sorted(by_coh.items()):
                r1 = ratio_summary(m, seeds, ds, "nc_q123_sentinel", lambda ts: ts["nc_dense_a_eager"])["median"]
                r2 = ratio_summary(m, seeds, ds, "nc_q123_smooth_ascii", lambda ts: ts["nc_dense_a_eager"])["median"]
                r3 = ratio_summary(m, seeds, ds, "nc_q123_smooth_ascii", lambda ts: ts["nc_dense_a_bt"])["median"]
                print(f"| {v} | {coh} | {len(ds)} | {r1:.3f}× | {r2:.3f}× | {r3:.3f}× |")

    print("\n## 5. Frontend-Only Held-Out Contrast (`Q1` Quotient vs `DenseA` & `meta::Regex` Half-Match)\n")
    f_arms = ("f_split", "f_half", "f_dense_a", "f_q1_pure", "f_q1_coast")
    print("| Vocab | Cohort | n | f_q1_pure / f_dense_a | f_q1_coast / f_dense_a | f_q1_pure / f_half | f_q1_pure / f_split |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for v in VOCABS:
        for st in heldout:
            st_docs = sorted({d for (_, s2, v2, d) in docs if s2 == st and v2 == v})
            m = doc_medians(front_times, seeds, st, v, st_docs, f_arms)
            by_coh = defaultdict(list)
            for d in st_docs:
                by_coh[cohort_of(st, d)].append(d)
            for coh, ds in sorted(by_coh.items()):
                r_da = ratio_summary(m, seeds, ds, "f_q1_pure", lambda ts: ts["f_dense_a"])["median"]
                r_dac = ratio_summary(m, seeds, ds, "f_q1_coast", lambda ts: ts["f_dense_a"])["median"]
                r_h = ratio_summary(m, seeds, ds, "f_q1_pure", lambda ts: ts["f_half"])["median"]
                r_s = ratio_summary(m, seeds, ds, "f_q1_pure", lambda ts: ts["f_split"])["median"]
                print(f"| {v} | {coh} | {len(ds)} | {r_da:.3f}× | {r_dac:.3f}× | {r_h:.3f}× | {r_s:.3f}× |")

    (out_dir / "summary.json").write_text(json.dumps({"chosen": chosen, "cohorts": all_summary}, indent=2) + "\n")


if __name__ == "__main__":
    main()
