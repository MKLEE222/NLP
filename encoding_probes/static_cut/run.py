import argparse,hashlib,json,pathlib,subprocess,sys,tarfile,urllib.request
HERE=pathlib.Path(__file__).resolve().parent
VOCABS={"cl100k_base":"223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7",
"o200k_base":"446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"}
def main():
    p=argparse.ArgumentParser();p.add_argument("vocab",choices=VOCABS);a=p.parse_args()
    out=HERE.parents[1]/"cut-program-output"/a.vocab;out.mkdir(parents=True,exist_ok=True)
    arc=HERE/"local_probes.tar.xz"
    assert hashlib.sha256(arc.read_bytes()).hexdigest()=="b51de74cc8a9e1f02522f2c87f041b5cbf92df8f909f0a4482f24d6e2854a7fe"
    with tarfile.open(arc,"r:xz") as f:f.extractall(out,filter="data")
    assert hashlib.sha256((out/"cut_program.py").read_bytes()).hexdigest()=="e85897ef2e8cff39b57efa2073f931c880677f31003423211f95f7e8c5e69d19"
    path=out/(a.vocab+".tiktoken")
    with urllib.request.urlopen("https://openaipublic.blob.core.windows.net/encodings/"+path.name,timeout=60) as r:data=r.read()
    assert hashlib.sha256(data).hexdigest()==VOCABS[a.vocab]
    path.write_bytes(data)
    fresh=out/"fresh_results.json"
    subprocess.run([sys.executable,"-u",str(out/"cut_program.py"),str(path),"--out",str(fresh)],cwd=out,check=True)
    old=json.loads((out/"results.json").read_text());new=json.loads(fresh.read_text())
    x=old["vocabs"][a.vocab];y=new["vocabs"][a.vocab]
    assert old["toy"]==new["toy"]
    assert x["canonical_roots"]==y["canonical_roots"] and x["sha256"]==y["sha256"]
    same=old["python"]==new["python"] and old["regex"]==new["regex"] and x["stdlib_sha256"]==y["stdlib_sha256"]
    if same:assert x==y
    print("CUT_PROGRAM_REPRO",json.dumps({"vocab":a.vocab,"same_inputs_and_environment":same,"comparable_results_equal":True}),flush=True)
if __name__=="__main__":main()
