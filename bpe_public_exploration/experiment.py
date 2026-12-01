"""Public BPE compute experiment; frozen before held-out evaluation."""
import argparse
from collections import Counter
import hashlib
import pydoc
import calendar
import decimal
import urllib.parse
import traceback
import functools
import json
import pathlib
import random
import statistics
import sysconfig
import time
import tiktoken
import regex

def workloads():
    root = pathlib.Path(sysconfig.get_path("stdlib"))
    dev = ["csv.py", "json/decoder.py", "fractions.py"]
    test = ["asyncio/tasks.py", "re/_parser.py", "pathlib.py", "pydoc.py"]
    def read(names):
        return [(root / n).read_text(encoding="utf-8") for n in names if (root / n).is_file()]
    a, b = read(dev), read(test)
    assert a and b
    # Deterministic stress fixtures, not naturally occurring user edits.
    stress = ["a" * 8192, " " * 8192, "0" * 8192, "ab" * 4096,
              ("漢字かなカナไทยالعربية🙂 " * 200),
              ("interoperability_undocumentedIdentifier123 " * 200)]
    def edits(docs, seed):
        rng = random.Random(seed)
        out = []
        for doc in docs:
            x = doc[:24000]
            for j in range(12):
                out.append(x)
                p = rng.randrange(len(x)+1)
                if j % 4 == 0:
                    x = x[:p] + doc[:2000] + x[p+min(1000,len(x)-p):]
                else:
                    x = x[:p] + rng.choice(["a", " ", "漢", "\n"]) + x[p+min(1,len(x)-p):]
        return out
    # V2 holdout frozen before any V2 timing. V1 partial outcomes are not reused.
    fresh = read(["argparse.py", "email/_header_value_parser.py", "urllib/parse.py",
                  "tokenize.py", "unittest/case.py"])
    assert len(fresh) == 5
    docs = [pydoc.render_doc(m, renderer=pydoc.plaintext)
            for m in (calendar, decimal, urllib.parse)]
    fresh_stress = ["a"*12289, " "*8193, "01"*4097, "abc"*4097,
                    ("日本語ไทยالعربية🙂" * 389), ("xyz_undocumentedIdentifier7 " * 301)]
    return a + edits(a, 712), {"code": fresh, "mixed_edits": edits(fresh, 27183),
                               "documentation": docs, "stress": fresh_stress}

def methods(enc, diagnostics=None):
    pat = regex.compile(enc._pat_str)
    ranks = enc._mergeable_ranks
    def native(b):
        return tuple(enc._encode_single_piece(b))
    def build(kind, threshold=0, size=0):
        stats = diagnostics if kind == "repair" else None
        def note(key, amount=1):
            if stats is not None:
                stats[key] += amount
        @functools.lru_cache(maxsize=32768)
        def compatible(a, b):
            return native(enc.decode_single_token_bytes(a)+enc.decode_single_token_bytes(b)) == (a,b)
        def repair(left, right, b):
            # Conditional on pair-local legality: certify both outer interfaces
            # after re-encoding a window; expand failed sides only.
            i, j = len(left)-1, 1
            note("incompatible_joins")
            note("incompatible_join_bytes", len(b))
            for step in range(5):
                window = b"".join(enc.decode_single_token_bytes(t)
                                  for t in left[i:] + right[:j])
                note("window_bytes", len(window))
                note("repair_rounds")
                mid = native(window)
                bad_l = i > 0 and not compatible(left[i-1], mid[0])
                bad_r = j < len(right) and not compatible(mid[-1], right[j])
                if not (bad_l or bad_r):
                    note("certified_repairs")
                    note("expanded_repairs", int(step > 0))
                    return left[:i] + mid + right[j:]
                if bad_l:
                    i = max(0, i-max(1, len(left)-i))
                if bad_r:
                    j = min(len(right), 2*j)
            note("fallback_joins")
            note("fallback_bytes", len(b))
            return native(b)
        @functools.lru_cache(maxsize=32768)
        def piece(b):
            t = ranks.get(b)
            if t is not None:
                return (t,)
            if kind in ("split", "repair") and len(b) >= threshold:
                # Bound fixed-width recursion; use balanced splitting for long inputs.
                j = len(b)//2 if size == 0 or len(b) > 128*size else min(len(b)-1, size)
                left, right = piece(b[:j]), piece(b[j:])
                if compatible(left[-1], right[0]):
                    if kind == "repair":
                        note("compatible_joins")
                    return left + right
                if kind == "repair":
                    return repair(left, right, b)
            return native(b)
        def run(docs):
            out = []
            for doc in docs:
                ids = []
                for match in pat.finditer(doc):
                    b = match.group().encode("utf-8")
                    if kind == "uncached":
                        ids.extend(native(b))
                    else:
                        ids.extend(piece(b))
                out.append(ids)
            return out
        return run
    specs = {"native": lambda: lambda docs:[enc.encode_ordinary(d) for d in docs],
             "piece_native": lambda: build("uncached"), "piece_lru":lambda:build("memo")}
    for threshold in (16, 32, 64, 128, 256):
        for size in (0, 16):
            specs[f"split_{threshold}_{size}"] = lambda t=threshold,s=size:build("split",t,s)
    specs["repair_64"] = lambda: build("repair",64,0)
    return specs

def bench(specs, docs, repeats, seed):
    expected = specs["native"]()(docs)
    times = {k: [] for k in specs}
    failures = {}
    rng = random.Random(seed)
    for _ in range(repeats):
        keys = list(specs)
        rng.shuffle(keys)
        for name in keys:
            if name in failures: continue
            start = time.perf_counter()
            run = specs[name]() # include cache construction; each trial starts cold
            try:
                actual = run(docs)
            except Exception as exc:
                failures[name] = {"exception": repr(exc), "traceback": traceback.format_exc()}
                continue
            elapsed = time.perf_counter()-start
            if actual != expected:
                failures[name] = {"first_mismatch":next((i for i,(a,b) in enumerate(zip(actual,expected)) if a!=b), -1)}
            else:
                times[name].append(elapsed)
    return {"median_seconds":{k:statistics.median(v) for k,v in times.items() if v and k not in failures},
            "times":times, "failures":failures,"documents":len(docs),
            "bytes":sum(len(s.encode()) for s in docs),"tokens":sum(map(len,expected))}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--output",default="bpe-results.json")
    args=ap.parse_args()
    dev, held=workloads()
    def manifest(docs):
        return [{"bytes":len(d.encode()), "sha256":hashlib.sha256(d.encode()).hexdigest()} for d in docs]
    out={"protocol":"v2-bounded-local-repair", "environment":{"tiktoken":tiktoken.__version__},
         "development_manifest":manifest(dev), "holdout_manifest":{k:manifest(v) for k,v in held.items()},
         "vocabularies":{}}
    def save():
        pathlib.Path(args.output).write_text(json.dumps(out,indent=2))
    save()
    for name in ["r50k_base","cl100k_base","o200k_base"]:
        enc=tiktoken.get_encoding(name)
        specs=methods(enc)
        train=bench(specs,dev,3,123)
        valid={k:v for k,v in train["median_seconds"].items() if k.startswith("split_")}
        selected=min(valid,key=valid.get) if valid else None
        baseline_names=list(dict.fromkeys(["native","piece_native","piece_lru","split_64_0"]+([selected] if selected else [])))
        frozen={k:specs[k] for k in baseline_names+["repair_64"]}
        result={"development":train,"selected_split":selected,"heldout":{},"ratios":{},"diagnostics":{}}
        out["vocabularies"][name]=result
        save()
        for k, docs in held.items():
            x=bench(frozen,docs,7,456)
            result["heldout"][k]=x
            t=x["median_seconds"]
            if all(n in t for n in frozen):
                result["ratios"][k]=min(t[n] for n in baseline_names)/t["repair_64"]
            stats=Counter()
            try:
                actual=methods(enc,stats)["repair_64"]()(docs)
                result["diagnostics"][k]={"counts":dict(stats),"exact":actual==specs["native"]()(docs)}
            except Exception as exc:
                result["diagnostics"][k]={"exception":repr(exc),"exact":False}
            save()
            print(name,k,"ratio",result["ratios"].get(k),"failures",list(x["failures"]),
                  "diagnostics",result["diagnostics"][k],flush=True)
        ratios=result["ratios"]
        result["candidate_gate"]=bool(not train["failures"] and
              all(not x["failures"] for x in result["heldout"].values()) and
              all(x["exact"] for x in result["diagnostics"].values()) and
              ratios.get("code",0)>=1.1 and ratios.get("mixed_edits",0)>=1.1 and
              ratios.get("documentation",0)>=.95 and ratios.get("stress",0)>=.95)
        save()
        print(name,selected,ratios,result["candidate_gate"],flush=True)
    out["candidate_gate_all"]=all(v["candidate_gate"] for v in out["vocabularies"].values())
    save()
if __name__=="__main__": main()
