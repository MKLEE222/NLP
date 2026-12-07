"""Independent public-trace sample. Only the temporary fixture contains IDs."""
import argparse
from array import array
from functools import lru_cache
import gzip
import json
from pathlib import Path
import random
import struct
import sys

import tiktoken


def build(traces, target):
    files = sorted(traces.glob("*.json.gz"))
    assert len(files) == 8 and sys.byteorder == "little" and array("I").itemsize == 4
    encs = [tiktoken.get_encoding(v) for v in ("cl100k_base", "o200k_base")]
    sizes = [lru_cache(None)(lambda t, e=e: len(e.decode_single_token_bytes(t))) for e in encs]
    rows = []
    with target.open("wb") as f:
        f.write(struct.pack("<I", 1024))
        for trace_i, file in enumerate(files):
            with gzip.open(file, "rt", encoding="utf-8") as fd:
                trace = json.load(fd)
            edits = [patch for txn in trace["txns"] for patch in txn["patches"]]
            eligible = [j for j, (_, n, w) in enumerate(edits) if (n, len(w)) in ((0, 1), (1, 0))]
            sample = set(random.Random(98171 + trace_i).sample(eligible, 64))
            old = trace["startContent"]
            for j, (p, n, w) in enumerate(edits):
                new = old[:p] + w + old[p+n:]
                if j in sample:
                    left = len(old[:p].encode())
                    old_right = left + len(old[p:p+n].encode())
                    new_right = left + len(w.encode())
                    for v, (e, size) in enumerate(zip(encs, sizes, strict=True)):
                        before, after = e.encode_ordinary(old), e.encode_ordinary(new)
                        prefix = suffix = offset = 0
                        for x, y in zip(before, after):
                            if x != y or offset + size(x) > left:
                                break
                            offset += size(x)
                            prefix += 1
                        u, z = len(old.encode()), len(new.encode())
                        for x, y in zip(reversed(before), reversed(after)):
                            if (prefix + suffix >= min(len(before), len(after)) or x != y or
                                    u-size(x) < old_right or z-size(x) < new_right):
                                break
                            u -= size(x)
                            z -= size(x)
                            suffix += 1
                        middle = after[prefix:len(after)-suffix]
                        assert before[:prefix] + middle + before[len(before)-suffix:] == after
                        f.write(struct.pack("<6I", v, trace_i, len(before), len(after), prefix, suffix))
                        f.write(array("I", before).tobytes())
                        f.write(array("I", after).tobytes())
                        rows.append(dict(trace=file.name, edit=j, vocab=e.name,
                                         ids=len(after), middle=len(middle)))
                old = new
            assert old == trace["endContent"]
    target.with_suffix(".json").write_text(json.dumps(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("traces", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    build(args.traces, args.out)
