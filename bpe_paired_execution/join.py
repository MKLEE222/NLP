"""Reject mismatched experiment receipts and emit one wide, paired CSV."""
import csv
import json
import re
import sys

ARMS = ("flat_fused", "lean_feed", "on_demand")
BASE = ("kind", "run", "vocab", "cache", "session")
PIECE = ("doc_sha256", "ordinal", "start", "end")
EXTRA = {
    "piece": (*PIECE, "path"),
    "session": ("manifest_sha256",),
}
METRICS = {
    "piece": ("work_matcher_bytes", "work_prefix_states", "work_candidates",
              "work_compat_checks", "cycles", "instructions", "l1d_load_misses",
              "llc_load_misses", "hardware_iterations", "scratch_capacity_bytes",
              "cache_capacity_bytes", "output_capacity_bytes"),
    "session": ("model_build_ns", "pretoken_ns", "kernel_cache_ns", "output_ns",
                "total_ns", "model_bytes", "peak_rss_bytes", "cycles",
                "instructions", "l1d_load_misses", "llc_load_misses"),
}
DIGEST = re.compile("[0-9a-f]{64}")


def collect(src):
    groups = {}
    for line_number, raw in enumerate(src, 1):
        rec = json.loads(raw)
        kind, arm = rec["kind"], rec["arm"]
        if kind not in EXTRA or arm not in ARMS:
            raise ValueError(f"row {line_number}: unknown kind or arm")
        if rec["cache"] not in ("off", "on") or rec["io"] != "owned-full-u32":
            raise ValueError(f"row {line_number}: incompatible request contract")
        key = tuple(rec[field] for field in BASE + (PIECE if kind == "piece" else ()))
        evidence = [rec["ids_sha256"]]
        evidence.append(rec["doc_sha256"] if kind == "piece" else rec["manifest_sha256"])
        if not all(DIGEST.fullmatch(digest) for digest in evidence):
            raise ValueError(f"row {line_number}: invalid SHA-256")
        if kind == "piece" and (
            rec["path"] not in ("result_hit", "dictionary", "kernel")
            or not (0 <= rec["start"] < rec["end"])
            or rec["ordinal"] < 0
            or (rec["cache"] == "off" and rec["path"] == "result_hit")
        ):
            raise ValueError(f"row {line_number}: invalid piece or cache path")
        for field in METRICS[kind]:
            value = rec["metrics"][field]
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError(f"row {line_number}: invalid counter {field}")
        if kind == "session" and not rec["metrics"]["total_ns"]:
            raise ValueError(f"row {line_number}: required total_ns unavailable")
        pair = groups.setdefault(key, {})
        if arm in pair:
            raise ValueError(f"row {line_number}: duplicate {arm} receipt for {key}")
        pair[arm] = rec
    return groups


def paired(groups):
    if not groups:
        raise ValueError("no receipts")
    for key, group in groups.items():
        if set(group) != set(ARMS):
            raise ValueError(f"{key}: missing arms {sorted(set(ARMS) - set(group))}")
        kind = key[0]
        shared = BASE + EXTRA[kind] + ("ids_sha256",)
        first = group[ARMS[0]]
        if any(other[name] != first[name] for other in group.values() for name in shared):
            raise ValueError(f"{key}: outputs or shared request metadata disagree")
        row = {name: first[name] for name in shared}
        for arm in ARMS:
            for name in METRICS[kind]:
                value = group[arm]["metrics"][name]
                row[f"{arm}.{name}"] = value if value is not None else "NA"
        yield row


def write(src, dst):
    rows = list(paired(collect(src)))
    names = dict.fromkeys(name for row in rows for name in row)
    writer = csv.DictWriter(dst, fieldnames=names)
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as src, open(
        sys.argv[2], "w", encoding="utf-8", newline=""
    ) as dst:
        write(src, dst)
