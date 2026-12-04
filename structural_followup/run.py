import argparse,hashlib,pathlib,shutil,subprocess,sys,tarfile,urllib.request
ROOT=pathlib.Path(__file__).resolve().parent
VOCABS={"cl100k_base":"223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7",
        "o200k_base":"446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"}
def main():
    p=argparse.ArgumentParser();p.add_argument("suite",choices=["semantic","endpoints"]);p.add_argument("vocab",choices=VOCABS);a=p.parse_args()
    out=ROOT.parent/"structural-followup-output"/(a.suite+"-"+a.vocab)
    out.mkdir(parents=True,exist_ok=True)
    archive=ROOT/"local_probes.tar.xz"
    assert hashlib.sha256(archive.read_bytes()).hexdigest()=="b070467c8c2e629c9fd260b6852f5db708dade904018d916d0b7af06a62ce90f"
    with tarfile.open(archive,"r:xz") as t:t.extractall(out,filter="data")
    for name in ("fringe_lab.py","structure_lab.py"):shutil.copy2(ROOT/name,out/name)
    path=out/(a.vocab+".tiktoken")
    with urllib.request.urlopen("https://openaipublic.blob.core.windows.net/encodings/"+path.name,timeout=60) as r:data=r.read()
    assert hashlib.sha256(data).hexdigest()==VOCABS[a.vocab]
    path.write_bytes(data)
    script={"semantic":"semantic_order_probe.py","endpoints":"endpoint_paths_probe.py"}[a.suite]
    subprocess.run([sys.executable,"-u",str(out/script),"--out",str(out/"fresh_results.json"),str(path)],cwd=out,check=True)
if __name__=="__main__":main()
