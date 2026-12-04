import argparse,hashlib,json,pathlib,subprocess,sys,tarfile,urllib.request
HERE=pathlib.Path(__file__).resolve().parent
VOCABS={"cl100k_base":("cl","223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7"),
        "o200k_base":("o","446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d")}
def blob(path):
    data=path.read_bytes()
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["dense","sparse","sparse_period"])
    p.add_argument("vocab",choices=VOCABS)
    a=p.parse_args()
    out=HERE.parent/"structural-block-output"/(a.mode+"-"+a.vocab)
    out.mkdir(parents=True,exist_ok=True)
    archive=HERE/"local_probes.tar.xz"
    assert hashlib.sha256(archive.read_bytes()).hexdigest()=="772e56e6d5ae55b6b36b4bb115f324fd1d16b3dcb8249d3620efaadc11960819"
    with tarfile.open(archive,"r:xz") as f:f.extractall(out,filter="data")
    assert blob(out/"block_factor.py")=="f938556160c0294a71a3a2e2c96192d56f0f317f"
    short,sha=VOCABS[a.vocab]
    path=out/(a.vocab+".tiktoken")
    with urllib.request.urlopen("https://openaipublic.blob.core.windows.net/encodings/"+path.name,timeout=60) as r:data=r.read()
    assert hashlib.sha256(data).hexdigest()==sha
    path.write_bytes(data)
    fresh=out/"fresh_results.json"
    subprocess.run([sys.executable,"-u",str(out/"block_factor.py"),str(path),"--mode",a.mode,"--out",str(fresh)],cwd=out,check=True)
    archive_json=out/(short+"_"+a.mode+".json")
    old=json.loads(archive_json.read_bytes());new=json.loads(fresh.read_bytes())
    same=old["stdlib_sha256"]==new["stdlib_sha256"]
    assert old["vocab_sha256"]==new["vocab_sha256"]==sha
    if same:
        assert old==new
    else:
        by={r["sample"]:r for r in old["rows"]}
        for row in new["rows"]:
            if row["sample"] in ("mixed","spaces","periodic_ab"):
                assert row==by[row["sample"]],row["sample"]
    print("BLOCK_REPRO",json.dumps({"mode":a.mode,"vocab":a.vocab,"same_stdlib":same,"byte_equal":fresh.read_bytes()==archive_json.read_bytes(),"comparable_results_equal":True}),flush=True)
if __name__=="__main__":main()
