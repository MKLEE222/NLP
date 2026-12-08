"""Pin unmodified public documents, plus only the previously fixed FLORES grouping."""
import argparse
from hashlib import sha256
import gzip
import json
from pathlib import Path
import tarfile

REPOS = {
    "nbformat": ("jupyter/nbformat", "cfb73afdd2a7f358953f2a34f747fd0d0e9d6288", "development"),
    "prism": ("PrismJS/prism", "321071a1ab3dd383ff89ca98fb3f1054c19bac57", "development"),
    "jupyterlab": ("jupyterlab/jupyterlab", "1c05deedf53b1f5be60bcfe940ba3d3c918d7e04", "holdout"),
    "markdownit": ("markdown-it/markdown-it", "a8c00d474ec9b304fad9b71c16d6fa8b4909279e", "confirmation"),
    "treesitter": ("tree-sitter/tree-sitter", "328fe22d576e52b9c471868a5fc077fb9ed3779f", "confirmation"),
    "monaco": ("microsoft/monaco-editor", "e9e9150579fa9c3681559eb8370e8df10d9f01b3", "holdout"),
}
ENDINGS = (".ipynb", ".json", ".md", ".txt", ".html", ".svg", ".js", ".ts", ".css")


def build(archive, traces, flores, target):
    target.mkdir(parents=True, exist_ok=True)
    result = []
    seen = set()

    def record(name, data, source):
        data.decode("utf-8")
        assert b"\x00" not in data
        digest = sha256(data).hexdigest()
        if digest in seen:
            return False
        seen.add(digest)
        (target / name).write_bytes(data)
        result.append({"file": name, "bytes": len(data),
                       "sha256": digest, "source": source})
        return True

    for name, (repo, sha, cohort) in REPOS.items():
        with tarfile.open(archive / f"{name}.tar.gz") as tf:
            choices = sorted((x for x in tf if x.isfile()
                              and x.name.endswith(ENDINGS)
                              and 5000 <= x.size <= 700_000),
                             key=lambda x: (-x.size, x.name))
            written = 0
            for x in choices:
                data = tf.extractfile(x).read()
                try:
                    data.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                if b"\x00" in data:
                    continue
                written += record(f"{cohort}__{name}__{written:02d}", data,
                                  f"https://github.com/{repo}/blob/{sha}/{x.name.split('/', 1)[1]}")
                if written == 6:
                    break
            assert written == 6, (name, written)
    for f in sorted(traces.glob("*.json.gz")):
        data = json.loads(gzip.decompress(f.read_bytes()))["endContent"].encode()
        record("context__edit_end__" + f.name.removesuffix(".json.gz"), data,
               "https://github.com/josephg/editing-traces/blob/762fa6c51605c88a05ebe5c4b9d4540caca30b97/sequential_traces/" + f.name)
    for path in sorted(flores.iterdir()):
        sample = path.read_bytes().splitlines(keepends=True)
        for i in (0, 9, 18, 27):
            data = b"".join(sample[32*i:32*(i+1)])
            record(f"context__{path.name}__{i:02d}", data,
                   f"https://huggingface.co/datasets/DGME/FLORES-200/blob/3cb4c84/devtest/{path.name}.devtest#L{32*i+1}")
    return result


def main():
    ap = argparse.ArgumentParser()
    for a in ("archives", "traces", "flores", "out", "manifest"):
        ap.add_argument(a, type=Path)
    a = ap.parse_args()
    rows = build(a.archives, a.traces, a.flores, a.out)
    a.manifest.write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
