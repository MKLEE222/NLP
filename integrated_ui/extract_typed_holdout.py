"""Fetch the frozen public revision snapshots, with no filtering or synthetic edits.

Keep input text transient; write only digests and numerical metadata to the
audit artifact. Commit IDs pin each source revision. Endpoint blob IDs were
independently fetched when the manifest was selected; all other blob hashes
are recorded for cross-run verification.
"""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import re
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent
MANIFEST = json.loads((ROOT / "typed_holdout_manifest.json").read_text(encoding="utf-8"))

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()

def fetch(project, version):
    commit = version["commit"]
    assert re.fullmatch(r"[0-9a-f]{40}", commit)
    path = urllib.parse.quote(project["path"], safe="/")
    url = f'https://raw.githubusercontent.com/{project["repo"]}/{commit}/{path}'
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "BPE-revision-repro/1.0"})
            with urllib.request.urlopen(req, timeout=60) as response:
                data = response.read()
            break
        except (OSError, urllib.error.URLError):
            if attempt == 2:
                raise
            time.sleep(1 + attempt)
    # Exact bytes, no CRLF normalization, special-token stripping, or sampling.
    text = data.decode("utf-8", errors="strict")
    blob = git_blob(data)
    if "expected_blob" in version:
        assert blob == version["expected_blob"], (project["key"], commit, blob)
    return text, {
        "commit": commit, "date": version["date"], "git_blob_sha1": blob,
        "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
        "codepoints": len(text), "utf16_units": len(text.encode("utf-16-le")) // 2,
        "non_ascii_codepoints": sum(ord(c) > 127 for c in text),
        "native_special_guard": "<|" in text,
        "alignment_unsafe": "\ufeff" in text or "\ufffd" in text
    }

def change_envelope(old, new):
    a, b = old.encode("utf-8"), new.encode("utf-8")
    p = 0
    limit = min(len(a), len(b))
    while p < limit and a[p] == b[p]:
        p += 1
    s = 0
    while s < limit - p and a[len(a)-1-s] == b[len(b)-1-s]:
        s += 1
    return {"common_prefix_bytes": p, "common_suffix_bytes": s,
            "old_envelope_bytes": len(a)-p-s, "new_envelope_bytes": len(b)-p-s,
            "identical": a == b}

def main():
    root = ROOT.parent
    for path, blob in MANIFEST["frozen_blobs"].items():
        assert git_blob((root / path).read_bytes()) == blob, ("frozen algorithm drift", path)
    jobs = [(project, version) for project in MANIFEST["projects"]
            for session in project["sessions"] for version in session]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(fetch, project, version) for project, version in jobs]
        got = [f.result() for f in futures]
    texts = {}
    audit = {"protocol": MANIFEST["protocol"], "frozen_parent": MANIFEST["frozen_parent"],
             "projects": [], "snapshots": len(got)}
    pos = 0
    for project in MANIFEST["projects"]:
        sessions, meta = [], []
        for spec in project["sessions"]:
            batch = got[pos:pos+len(spec)]
            pos += len(spec)
            strings = [x[0] for x in batch]
            records = [x[1] for x in batch]
            for i in range(1,len(strings)):
                records[i]["snapshot_change"] = change_envelope(strings[i-1],strings[i])
            sessions.append(strings)
            meta.append(records)
        texts[project["key"]] = sessions
        audit["projects"].append({k:project[k] for k in ("key","repo","path","kind")} | {"sessions":meta})
    assert pos == len(got)
    (ROOT / "inputs.json").write_text(json.dumps(texts, ensure_ascii=True),encoding="utf-8")
    (root / "typed_holdout_input_audit.json").write_text(json.dumps(audit,indent=2)+"\n",encoding="utf-8")
    for p in audit["projects"]:
        ss=[v for s in p["sessions"] for v in s]
        print("HOLDOUT_INPUT",json.dumps({"project":p["key"],"sessions":[len(s) for s in p["sessions"]],
            "byte_range":[min(x["bytes"] for x in ss),max(x["bytes"] for x in ss)],
            "non_ascii_snapshots":sum(x["non_ascii_codepoints"]>0 for x in ss),
            "native_special_guard":sum(x["native_special_guard"] for x in ss),
            "noops":sum(x.get("snapshot_change",{}).get("identical",False) for x in ss)}),flush=True)

if __name__ == "__main__":
    main()
