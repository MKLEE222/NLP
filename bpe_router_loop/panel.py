"""Build disjoint, byte-pinned calibration and confirmation panels."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tarfile

LANGUAGES = ("eng_Latn", "zho_Hans", "jpn_Jpan", "arb_Arab")
PROJECTS = {
    "calibration": (
        ("nbformat", "jupyter/nbformat", "cfb73afdd2a7f358953f2a34f747fd0d0e9d6288"),
        ("prism", "PrismJS/prism", "321071a1ab3dd383ff89ca98fb3f1054c19bac57"),
    ),
    "confirmation": (
        ("click", "pallets/click", "08b803cf32ceb2ae6a772c62d5da42757a897d44"),
        ("sphinx", "sphinx-doc/sphinx", "456bf308c6fdf530a7f3e03098462470381bca93"),
    ),
}


def cached(cache, basename, url, offline):
    p = cache / basename
    if not p.is_file():
        if offline:
            raise FileNotFoundError(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        temp = p.with_suffix(p.suffix + ".part")
        subprocess.run(
            ["curl", "--fail", "--silent", "--show-error", "--location",
             "--retry", "2", "--max-time", "40", "--max-filesize", "67108864",
             "--output", str(temp), url],
            check=True,
        )
        temp.replace(p)
    return p


def make(phase, cache, output, offline=False):
    output.mkdir(parents=True, exist_ok=True)
    split = "devtest" if phase == "calibration" else "dev"
    sub = "old" if phase == "calibration" else "fresh"
    rows = []
    seen = set()

    def keep(group, name, data, source):
        sig = sha256(data).hexdigest()
        if sig in seen:
            return False
        seen.add(sig)
        rows.append(dict(group=group, name=name, bytes=len(data), sha256=sig, source=source))
        (output / name).write_bytes(data)
        return True

    for lang in LANGUAGES:
        source = f"https://huggingface.co/datasets/DGME/FLORES-200/resolve/3cb4c84/{split}/{lang}.{split}"
        p = cached(cache, f"{sub}/{lang}", source, offline)
        data = p.read_bytes().splitlines(keepends=True)
        for start in (0, 224, 448, 672):
            b = b"".join(data[start:start+32])
            assert len(data[start:start+32]) == 32
            keep(lang, f"{lang}__{start:03d}", b, source + f"#L{start+1}-L{start+32}")

    for name, repo, sha in PROJECTS[phase]:
        source = f"https://codeload.github.com/{repo}/tar.gz/{sha}"
        archive = cached(cache, f"archives/{name}.tar.gz", source, offline)
        with tarfile.open(archive) as tf:
            choices = sorted(
                (x for x in tf if x.isfile()
                 and x.name.endswith((".py", ".js", ".rst", ".md", ".ipynb", ".json"))
                 and 5_000 <= x.size <= 360_000),
                key=lambda x: (-x.size, x.name),
            )
            i = 0
            for m in choices:
                b = tf.extractfile(m).read()
                try:
                    b.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                if b"\x00" in b:
                    continue
                p = m.name.split("/", 1)[1]
                i += keep("project", f"project__{name}__{i:02d}", b,
                          f"https://github.com/{repo}/blob/{sha}/{p}")
                if i == 4:
                    break
            assert i == 4, name
    assert len(rows) == 24 and sorted(p.name for p in output.iterdir()) == sorted(x["name"] for x in rows)
    return rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("phase", choices=PROJECTS)
    p.add_argument("cache", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--emit", action="store_true", help="local fixture creation only")
    p.add_argument("--offline", action="store_true")
    a = p.parse_args()
    observed = make(a.phase, a.cache, a.output, a.offline)
    if a.emit:
        a.manifest.write_text(json.dumps(observed, indent=2)+"\n")
    else:
        expected = json.loads(a.manifest.read_text())
        if observed != expected:
            raise ValueError(f"frozen input manifest mismatch for {a.phase}")


if __name__ == "__main__":
    main()
