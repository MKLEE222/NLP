"""Summarize paired medians for native parallel synchronization and Exact Tokenizer-CDC runs."""
import collections as C
import csv
import json
import pathlib
import statistics
import sys


PAR_ARMS = {
    0: "stock_tiktoken_1t",
    1: "stock_bpe_openai_1t",
    2: "psi_sync_1t",
    3: "psi_sync_2t",
    4: "psi_sync_4t",
    5: "rule_a_only_4t",
}

CDC_ARMS = {
    0: "stock_tiktoken_full",
    1: "stock_bpe_openai_full",
    2: "exact_cdc_sync",
}


def summarize_dir(res_dir: pathlib.Path):
    par_rounds = C.defaultdict(dict)  # (vocab, workload, seed, round) -> {arm: (val, ck)}
    cdc_rounds = C.defaultdict(dict)

    for p in sorted(res_dir.glob("*.parallel.csv")):
        seed = p.name.split(".")[1]
        with p.open() as f:
            for vocab, wname, rnd, arm, val, ck in csv.reader(f):
                if vocab == "o200k_base": continue  # withdrawn Rule B arm
                par_rounds[(vocab, wname, seed, int(rnd))][int(arm)] = (float(val), int(ck))

    for p in sorted(res_dir.glob("*.cdc.csv")):
        seed = p.name.split(".")[1]
        with p.open() as f:
            for vocab, sname, rnd, arm, val, ck in csv.reader(f):
                if vocab == "o200k_base": continue  # withdrawn Rule B arm
                cdc_rounds[(vocab, sname, seed, int(rnd))][int(arm)] = (float(val), int(ck))

    out = {"parallel_ns_per_byte": {}, "cdc_us_per_update": {}}

    # Verify checksums across arms and compute paired ratios
    par_grouped = C.defaultdict(list)
    for (vocab, wname, seed, rnd), amap in par_rounds.items():
        cks = {ck for _, ck in amap.values()}
        assert len(cks) == 1, f"Checksum mismatch in parallel {(vocab, wname, seed, rnd)}: {amap}"
        par_grouped[(vocab, wname)].append({a: v for a, (v, _) in amap.items()})

    for (vocab, wname), rows in sorted(par_grouped.items()):
        out["parallel_ns_per_byte"].setdefault(vocab, {})[wname] = {
            "medians_ns_per_byte": {
                name: round(statistics.median(r[a] for r in rows), 3)
                for a, name in PAR_ARMS.items()
            },
            "speedup_4t_vs_bpe_openai_1t": round(
                statistics.median(r[1] / r[4] for r in rows), 3
            ),
            "speedup_4t_vs_tiktoken_1t": round(
                statistics.median(r[0] / r[4] for r in rows), 3
            ),
            "speedup_4t_full_vs_rule_a_only_4t": round(
                statistics.median(r[5] / r[4] for r in rows), 3
            ),
            "overhead_1t_pct_vs_bpe_openai_1t": round(
                statistics.median(100.0 * (r[2] / r[1] - 1.0) for r in rows), 2
            ),
        }

    cdc_grouped = C.defaultdict(list)
    for (vocab, sname, seed, rnd), amap in cdc_rounds.items():
        cks = {ck for _, ck in amap.values()}
        assert len(cks) == 1, f"Checksum mismatch in CDC {(vocab, sname, seed, rnd)}: {amap}"
        cdc_grouped[(vocab, sname)].append({a: v for a, (v, _) in amap.items()})

    for (vocab, sname), rows in sorted(cdc_grouped.items()):
        out["cdc_us_per_update"].setdefault(vocab, {})[sname] = {
            "medians_us": {
                name: round(statistics.median(r[a] for r in rows), 2)
                for a, name in CDC_ARMS.items()
            },
            "speedup_cdc_vs_bpe_openai_full": round(
                statistics.median(r[1] / r[2] for r in rows), 2
            ),
            "speedup_cdc_vs_tiktoken_full": round(
                statistics.median(r[0] / r[2] for r in rows), 2
            ),
        }

    return out


if __name__ == "__main__":
    print(json.dumps(summarize_dir(pathlib.Path(sys.argv[1])), indent=2))
