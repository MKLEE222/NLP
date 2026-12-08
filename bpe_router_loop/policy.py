"""Prespecified loop: select on calibration, report on confirmation."""
import argparse
import csv
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import median

ROOT = Path(__file__).parent
VOCABS = ("cl100k_base", "o200k_base")
CONTROLS = ("tiktoken", "rust_gems", "direct", "memo_vec", "fused", "fused_span",
            "memo_span", "all_map", "flat_fused", "icml", "icml_flat")
CANDIDATES = ("route_half", "route_one", "route_two", "route_non_ascii_12", "route_non_ascii_24")
TRACE = ("pieces", "dictionary", "hits", "completed", "budget_fallbacks",
         "direct_icml", "checks", "fallback_bytes")
ROUNDS = {"calibration": 5, "confirmation": 7}


def manifest(phase):
    items = json.loads((ROOT / (phase + ".json")).read_text())
    return {x["name"]: x["group"] for x in items}


def parse(root, phase, modes, replicas):
    documents = manifest(phase)
    out = {}
    for path in sorted(root.rglob(f"{phase}-*.csv")):
        _, replica, vocab = path.stem.split("-")
        if vocab not in modes or not 1 <= int(replica) <= replicas or (replica, vocab) in out:
            raise ValueError(f"unexpected or duplicate receipt: {path}")
        captures, ids, route = {}, {}, {}
        checks = []
        with path.open(newline="") as f:
            for k, v, *rest in csv.reader(f):
                assert v == vocab, path
                if k == "CHECK":
                    assert int(rest[0]) >= 1605 and rest[1] == "0"
                    checks.append(rest)
                elif k == "DOC_MISMATCH":
                    raise ValueError(f"full ordinary reference mismatch: {path} {rest}")
                elif k == "DOC":
                    d, n = rest
                    assert d in documents and d not in ids
                    ids[d] = int(n)
                elif k == "ROUTE":
                    d, m, *counts = rest
                    assert d in documents and m in modes[v] and m in CANDIDATES
                    assert (d, m) not in route and len(counts) == len(TRACE)
                    s = dict(zip(TRACE, map(int, counts)))
                    assert s["pieces"] == sum(s[k] for k in
                        ("dictionary", "hits", "completed", "budget_fallbacks", "direct_icml"))
                    route[d,m] = s
                elif k == "TIME":
                    d, rnd, m, ns = rest
                    key = (d, m, int(rnd))
                    assert d in documents and m in modes[v] and key not in captures and int(ns) > 0
                    captures[key] = int(ns)
                else:
                    raise ValueError(f"unexpected CSV record: {k}")
        assert len(checks) == 1 and set(ids) == set(documents), path
        assert len(captures) == len(documents) * len(modes[v]) * ROUNDS[phase], path
        assert len(route) == len(documents) * len(set(modes[v]) & set(CANDIDATES)), path
        out[replica,v] = {
            "ids": ids, "route": route,
            "median": {d:{m:median(captures[d,m,i] for i in range(ROUNDS[phase]))
                          for m in modes[v]} for d in documents},
        }
    assert len(out) == replicas*len(VOCABS), f"incomplete {phase} receipts"
    for v in VOCABS:
        assert all(out[str(i),v]["ids"] == out["1",v]["ids"] for i in range(1, replicas+1))
    return out


def contrast(data, phase, vocab, method, replicas):
    groups = defaultdict(list)
    for d, g in manifest(phase).items():
        ratios = []
        for i in range(1, replicas+1):
            ts = data[str(i),vocab]["median"][d]
            ratios.append(min(ts[k] for k in CONTROLS) / ts[method])
        groups[g].append((median(ratios), ratios))
    return {g:dict(n=len(rows), median=median(a for a,_ in rows),
                   wins=sum(a > 1 for a,_ in rows),
                   p95_slowdown=sorted(1/a for a,_ in rows)[math.ceil(.95*len(rows))-1],
                   replica_medians=[median(r[i] for _,r in rows) for i in range(replicas)])
            for g,rows in sorted(groups.items())}


def route_sum(data, v, mode, replica):
    vals = data[str(replica),v]["route"]
    return {k:sum(s[k] for (_,t),s in vals.items() if t == mode) for k in TRACE}


def check_sha(sha):
    assert len(sha) == 40 and all(x in "0123456789abcdef" for x in sha)


def load_selection(path, sha):
    check_sha(sha)
    d = json.loads(path.read_text())
    assert d["commit"] == sha and set(d["chosen"]) == set(VOCABS)
    assert all(mode in CANDIDATES for mode in d["chosen"].values())
    return d


def select(args):
    check_sha(args.sha)
    modes = {v: CONTROLS+CANDIDATES for v in VOCABS}
    d = parse(args.runs, "calibration", modes, args.replicas)
    rows = {v:{m:contrast(d,"calibration",v,m,args.replicas) for m in CANDIDATES} for v in VOCABS}
    # Maximize the worst cohort median, even if all candidates lose. Ties retain
    # the first predeclared arm. Confirmation does not rerank candidates.
    chosen = {v:max(CANDIDATES, key=lambda m:min(x["median"] for x in rows[v][m].values()))
              for v in VOCABS}
    packet = dict(commit=args.sha, candidates=list(CANDIDATES), controls=list(CONTROLS),
                  calibration_manifest_sha256=hashlib.sha256((ROOT/"calibration.json").read_bytes()).hexdigest(),
                  calibration=rows, replicas=args.replicas, chosen=chosen)
    args.out.write_text(json.dumps(packet, indent=2)+"\n")


def confirm(args):
    sel = load_selection(args.selection,args.sha)
    assert sel["replicas"] == args.replicas
    modes = {v:CONTROLS+(sel["chosen"][v],) for v in VOCABS}
    d = parse(args.runs,"confirmation",modes,args.replicas)
    rows = {v:contrast(d,"confirmation",v,sel["chosen"][v],args.replicas) for v in VOCABS}
    for g in rows.values():
        for r in g.values():
            r["passes"] = (r["median"] >= 1.05 and r["wins"] >= math.ceil(2*r["n"]/3)
                           and r["p95_slowdown"] <= 1.05 and min(r["replica_medians"]) > 1)
    gate = "PASS_REVIEW" if all(r["passes"] for g in rows.values() for r in g.values()) else "NO_PROMOTION"
    result = dict(commit=args.sha, chosen=sel["chosen"], gate=gate,
                  ids_verified=sum(sum(d["1",v]["ids"].values()) for v in VOCABS),
                  documents_per_vocab=len(manifest("confirmation")),
                  confirmation=rows, replicas=args.replicas,
                  routing={v:[route_sum(d,v,sel["chosen"][v],i) for i in range(1,args.replicas+1)]
                           for v in VOCABS})
    args.out.write_text(json.dumps(result,indent=2)+"\n")
    lines = ["# Native BPE router loop", "", f"**{gate}** · {result['ids_verified']:,} reference IDs.",
             "", "Speed ratio = fastest tested control / frozen router. P95 = paired per-file slowdown.",
             "", "| Vocabulary | Frozen arm | Cohort | Speed ratio | Wins | P95 slowdown | Pass |",
             "|---|---|---|---:|---:|---:|---|"]
    for v, groups in rows.items():
        for g,r in groups.items():
            lines.append(f"| {v} | {sel['chosen'][v]} | {g} | {r['median']:.3f}× | {r['wins']}/{r['n']} | "
                         f"{r['p95_slowdown']:.3f}× | {'yes' if r['passes'] else 'no'} |")
    args.markdown.write_text("\n".join(lines)+"\n")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command",required=True)
    plan = sub.add_parser("modes")
    plan.add_argument("vocab",choices=VOCABS)
    plan.add_argument("--selection",type=Path)
    plan.add_argument("--sha")
    for name in ("select","confirm"):
        q = sub.add_parser(name)
        q.add_argument("--runs",type=Path,required=True)
        q.add_argument("--sha",required=True)
        q.add_argument("--out",type=Path,required=True)
        q.add_argument("--replicas",type=int,choices=(1,2),default=2)
        if name == "confirm":
            q.add_argument("--selection",type=Path,required=True)
            q.add_argument("--markdown",type=Path,required=True)
    a = p.parse_args()
    if a.command == "modes":
        tail = (load_selection(a.selection,a.sha)["chosen"][a.vocab],) if a.selection else CANDIDATES
        print(",".join(CONTROLS+tail))
    elif a.command == "select":
        select(a)
    else:
        confirm(a)


if __name__ == "__main__":
    main()
