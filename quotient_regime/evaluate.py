"""Evaluate adaptive quotient_regime calibration selection and 4-panel held-out confirmation."""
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
    "a1_moore_only",
    "a1_utf8_adapt",
    "a12_lazy_memo",
    "a123_moore_kfast",
    "a123_adapt_kfast",
)
ALL_ARMS = CONTROLS + CANDIDATES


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

    print("# Adaptive-State Quotient-Regime Results\n")
    print(f"Runners: {', '.join(seeds)} | Suites: {', '.join(suites)}\n")

    print("## 1. Automaton, Attractor & Unconditional-Gate Static Tables\n")
    print("| Runner | Vocab | Raw | Live | Q1 Mealy | A1 Moore16 | DenseA B | Q1 B | A1 B | CJK3 triples | UTF2 pairs | AC uncond / total | Vocab arena B | Verify (strings / raw / non-canon) |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|")
    for (s, v), vals in sorted(tables.items()):
        (
            raw_st,
            live_st,
            q1_min,
            _n_cls,
            da_b,
            q1_b,
            _q1_ns,
            voc_b,
            _voc_ns,
            a1_st,
            a1_b,
            cjk3_cnt,
            utf2_cnt,
            ac_tot,
            ac_uncond,
        ) = vals
        ver = verifies[s, v]
        print(
            f"| {s} | {v} | {raw_st:,} | {live_st:,} | {q1_min:,} | {a1_st:,} | "
            f"{da_b:,} | {q1_b:,} | {a1_b:,} | {cjk3_cnt:,} | {utf2_cnt:,} | "
            f"{ac_uncond:,} / {ac_tot:,} ({100.0 * ac_uncond / ac_tot:.1f}%) | "
            f"{voc_b:,} | {ver[0]:,} / {ver[1]:,} / {ver[2]} |"
        )

    chosen = {}
    if "calibration" in suites:
        print("\n## 2. Calibration Selection (vs `dense_a_eager`, Disjoint from Held-Out Panels)\n")
        print("| Vocab | Candidate | Worst cohort median | Mean cohort median | vs `q123_sentinel` (mean) |")
        print("|---|---|---:|---:|---:|")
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
                vs_q = [
                    ratio_summary(m, seeds, ds, cand, lambda ts: ts["q123_sentinel"])["median"]
                    for ds in cal_docs_by_cohort.values()
                ]
                score = (min(meds), sum(meds) / len(meds))
                print(f"| {v} | `{cand}` | {score[0]:.3f}× | {score[1]:.3f}× | {sum(vs_q) / len(vs_q):.3f}× |")
                if score > best_score:
                    best_score = score
                    best_c = cand
            chosen[v] = best_c
        print(f"\n**Frozen Calibration Selection:** cl100k_base -> `{chosen['cl100k_base']}`, o200k_base -> `{chosen['o200k_base']}`\n")
    else:
        chosen = {v: "a123_adapt_kfast" for v in VOCABS}

    heldout = [s for s in suites if s != "calibration"]
    print("## 3. Held-Out Multi-Cohort Confirmation (Frozen Selection vs Controls & Previous `q123_sentinel`)\n")
    print("| Vocab | Cohort | n | Frozen arm | vs Best control | Wins | P95 slow | vs `q123_sentinel` | vs `DenseA+Eager` | A1 Moore/Q123 | +UTF8 | +Lazy | +KAdapt | Runner medians (vs Best) |")
    print("|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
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
                r_prev = ratio_summary(m, seeds, ds, cand, lambda ts: ts["q123_sentinel"])
                r_dae = ratio_summary(m, seeds, ds, cand, lambda ts: ts["dense_a_eager"])
                r_m0 = ratio_summary(m, seeds, ds, "a1_moore_only", lambda ts: ts["q123_sentinel"])
                r_m1 = ratio_summary(m, seeds, ds, "a1_utf8_adapt", lambda ts: ts["a1_moore_only"])
                r_m2 = ratio_summary(m, seeds, ds, "a12_lazy_memo", lambda ts: ts["a1_utf8_adapt"])
                r_m3 = ratio_summary(m, seeds, ds, "a123_adapt_kfast", lambda ts: ts["a12_lazy_memo"])
                rmeds = " / ".join(f"{s}:{r_best['seed_medians'][s]:.3f}×" for s in seeds)
                print(
                    f"| {v} | {coh} | {r_best['n']} | `{cand}` | "
                    f"**{r_best['median']:.3f}×** | {r_best['wins']}/{r_best['n']} | {r_best['p95_slow']:.3f}× | "
                    f"**{r_prev['median']:.3f}×** | {r_dae['median']:.3f}× | "
                    f"{r_m0['median']:.3f}× | {r_m1['median']:.3f}× | {r_m2['median']:.3f}× | {r_m3['median']:.3f}× | {rmeds} |"
                )
                all_summary[f"{v}:{coh}"] = dict(
                    best=r_best["median"],
                    wins=r_best["wins"],
                    n=r_best["n"],
                    vs_q123=r_prev["median"],
                    vs_dense_a_eager=r_dae["median"],
                )

    print("\n## 4. Cache-Forced-OFF Held-Out Contrast\n")
    nc_arms = ("nc_dense_a_bt", "nc_dense_a_eager", "nc_q123_sentinel", "nc_a123_moore_kfast", "nc_a123_adapt_kfast")
    print("| Vocab | Cohort | n | nc_a123_moore / nc_dense_a_eager | nc_a123_adapt / nc_dense_a_eager | nc_a123_adapt / nc_q123_sentinel |")
    print("|---|---|---:|---:|---:|---:|")
    for v in VOCABS:
        for st in heldout:
            st_docs = sorted({d for (_, s2, v2, d) in docs if s2 == st and v2 == v})
            m = doc_medians(nc_times, seeds, st, v, st_docs, nc_arms)
            by_coh = defaultdict(list)
            for d in st_docs:
                by_coh[cohort_of(st, d)].append(d)
            for coh, ds in sorted(by_coh.items()):
                r1 = ratio_summary(m, seeds, ds, "nc_a123_moore_kfast", lambda ts: ts["nc_dense_a_eager"])["median"]
                r2 = ratio_summary(m, seeds, ds, "nc_a123_adapt_kfast", lambda ts: ts["nc_dense_a_eager"])["median"]
                r3 = ratio_summary(m, seeds, ds, "nc_a123_adapt_kfast", lambda ts: ts["nc_q123_sentinel"])["median"]
                print(f"| {v} | {coh} | {len(ds)} | {r1:.3f}× | {r2:.3f}× | {r3:.3f}× |")

    print("\n## 5. Frontend-Only Held-Out Contrast (`A1_moore16` & `A1_adapt` vs `DenseA`, `Q1_pure`, and `meta::Regex`)\n")
    f_arms = ("f_split", "f_half", "f_dense_a", "f_q1_pure", "f_a1_moore16", "f_a1_adapt")
    print("| Vocab | Cohort | n | f_a1_moore16 / f_dense_a | f_a1_adapt / f_dense_a | f_a1_adapt / f_q1_pure | f_a1_adapt / f_half |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for v in VOCABS:
        for st in heldout:
            st_docs = sorted({d for (_, s2, v2, d) in docs if s2 == st and v2 == v})
            m = doc_medians(front_times, seeds, st, v, st_docs, f_arms)
            by_coh = defaultdict(list)
            for d in st_docs:
                by_coh[cohort_of(st, d)].append(d)
            for coh, ds in sorted(by_coh.items()):
                r_m = ratio_summary(m, seeds, ds, "f_a1_moore16", lambda ts: ts["f_dense_a"])["median"]
                r_a = ratio_summary(m, seeds, ds, "f_a1_adapt", lambda ts: ts["f_dense_a"])["median"]
                r_q = ratio_summary(m, seeds, ds, "f_a1_adapt", lambda ts: ts["f_q1_pure"])["median"]
                r_h = ratio_summary(m, seeds, ds, "f_a1_adapt", lambda ts: ts["f_half"])["median"]
                print(f"| {v} | {coh} | {len(ds)} | {r_m:.3f}× | {r_a:.3f}× | {r_q:.3f}× | {r_h:.3f}× |")

    (out_dir / "summary.json").write_text(json.dumps({"chosen": chosen, "cohorts": all_summary}, indent=2) + "\n")


if __name__ == "__main__":
    main()
