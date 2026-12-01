"""Public BPE compute experiment; frozen before held-out evaluation."""
import argparse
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
    return a + edits(a, 712), {"code": b, "mixed_edits": edits(b, 913), "stress": stress}

def methods(enc):
    pat = regex.compile(enc._pat_str)
    ranks = enc._mergeable_ranks
    def native(b):
        return tuple(enc._encode_single_piece(b))
    def build(kind, threshold=0, size=0):
        @functools.lru_cache(maxsize=32768)
        def compatible(a, b):
            return native(enc.decode_single_token_bytes(a)+enc.decode_single_token_bytes(b)) == (a,b)
        @functools.lru_cache(maxsize=32768)
        def piece(b):
            t = ranks.get(b)
            if t is not None:
                return (t,)
            if kind == "split" and len(b) >= threshold:
                j = len(b)//2 if size == 0 else min(len(b)-1, size)
                left, right = piece(b[:j]), piece(b[j:])
                if compatible(left[-1], right[0]):
                    return left + right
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
            actual = run(docs)
            elapsed = time.perf_counter()-start
            if actual != expected:
                failures[name] = {"first_mismatch":next(i for i,(a,b) in enumerate(zip(actual,expected)) if a!=b)}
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
    out={"protocol":"v1", "environment":{"tiktoken":tiktoken.__version__}, "vocabularies":{}}
    for name in ["r50k_base","cl100k_base","o200k_base"]:
        enc=tiktoken.get_encoding(name)
        specs=methods(enc)
        train=bench(specs,dev,3,123)
        valid={k:v for k,v in train["median_seconds"].items() if k.startswith("split_")}
        selected=min(valid,key=valid.get) if valid else None
        frozen={k:specs[k] for k in ["native","piece_native","piece_lru"]+([selected] if selected else [])}
        tests={k:bench(frozen,v,7,456) for k,v in held.items()}
        verdict=bool(selected) and not train["failures"] and all(not x["failures"] for x in tests.values())
        ratios={}
        for k,x in tests.items():
            t=x["median_seconds"]
            if selected and selected in t:
                ratios[k]=min(t["native"],t["piece_lru"],t["piece_native"])/t[selected]
            else: verdict=False
        # Candidate gate, not a scientific claim. Must improve real-code aggregate
        # and mixed edits, with no >5% stress regression. Independent replication needed.
        verdict=bool(verdict and ratios.get("code",0)>=1.1 and ratios.get("mixed_edits",0)>=1.1 and ratios.get("stress",0)>=.95)
        out["vocabularies"][name]={"development":train,"selected":selected,"heldout":tests,"ratios":ratios,"candidate_gate":verdict}
        pathlib.Path(args.output).write_text(json.dumps(out,indent=2))
        print(name, selected, ratios, verdict, flush=True)
    out["candidate_gate_all"]=all(v["candidate_gate"] for v in out["vocabularies"].values())
    pathlib.Path(args.output).write_text(json.dumps(out,indent=2))
if __name__=="__main__": main()
