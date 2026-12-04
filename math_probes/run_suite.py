import argparse,base64,hashlib,json,shutil,subprocess,sys,urllib.request
from pathlib import Path

VOCABS={
"r50k_base":"306cd27f03c1a714eca7108e03d66b7dc042abe8c258b44c199a7ed9838dd930",
"cl100k_base":"223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7",
"o200k_base":"446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"}
ROOT=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("suite",choices=["event_diff","geometry","trained2048","trained8192"])
    suite=parser.parse_args().suite
    out=(ROOT.parent/"math-output"/suite).resolve()
    out.mkdir(parents=True,exist_ok=True)
    for p in (ROOT/"src").glob("*.py"):
        shutil.copy2(p,out/p.name)
    def run(name,*args):
        subprocess.run([sys.executable,"-u",str(out/name),*map(str,args)],cwd=out,check=True)
    if suite.startswith("trained"):
        n=int(suite.removeprefix("trained"))
        run("structure_lab.py","--merges",n,"--out",out/"structure_results.json")
        run("fringe_lab.py","--merges",n,"--out",out/"fringe_results.json")
        run("interval_lab.py","--merges",n,"--out",out/"interval_results.json")
        if n==8192:
            run("cut_projection.py","--merges",n,"--out",out/"cut_projection_results.json")
        return
    cache=out.parent/"vocab-cache"
    cache.mkdir(exist_ok=True)
    paths=[]
    for name,sha in VOCABS.items():
        if suite=="event_diff" and name=="r50k_base":continue
        p=cache/(name+".tiktoken")
        if not p.exists():
            with urllib.request.urlopen("https://openaipublic.blob.core.windows.net/encodings/"+p.name,timeout=60) as r:
                data=r.read()
            assert hashlib.sha256(data).hexdigest()==sha,name
            p.write_bytes(data)
        assert hashlib.sha256(p.read_bytes()).hexdigest()==sha,name
        paths.append(p)
    if suite=="geometry":
        run("production_geometry.py",*paths)
        return
    sys.path.insert(0,str(out))
    from priority_repair_probe import make_cases,probe
    cases=make_cases()
    tiny={bytes([i]):i for i in range(256)}
    tiny.update({b"bc":256,b"ab":257})
    print("toy",probe(tiny,[("toy",b"ac",1,1,b"b")]),flush=True)
    results={}
    for p in paths:
        ranks={base64.b64decode(b):int(i) for b,i in map(bytes.split,p.read_bytes().splitlines())}
        results[p.stem]=probe(ranks,cases)
        print(p.stem,json.dumps(results[p.stem]),flush=True)
    (out/"priority_repair_probe.json").write_text(json.dumps(results,indent=2))
    run("subtree_reuse_probe.py",*paths)
    run("sparse_frontier_probe.py",*paths)

if __name__=="__main__":
    main()
