import hashlib,json,pathlib,subprocess,sys,tarfile,urllib.request
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[1]
VOCABS={"cl100k_base":"223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7",
"o200k_base":"446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"}
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    out=ROOT/"lazy-cut-output";out.mkdir(exist_ok=True)
    arc=HERE/"probe.tar.xz"
    assert sha(arc)=="2acaf8a510082bbbd4f457d69c3dd97823593f9b0fa5a69be767840ec676b4aa"
    with tarfile.open(arc,"r:xz") as f:f.extractall(out,filter="data")
    assert sha(out/"lazy_cut.py")=="ed33362c25d438d69a6169a3c33daec10c90940ad725ba53d8840f9c3c2355b1"
    assert sha(out/"aggregate.json")=="7a335f9e158d47607167f2ed99566659149c3cc71dbf0752435f3957d4c05e0d"
    previous=HERE.parent/"static_cut"/"local_probes.tar.xz"
    assert sha(previous)=="b51de74cc8a9e1f02522f2c87f041b5cbf92df8f909f0a4482f24d6e2854a7fe"
    with tarfile.open(previous,"r:xz") as f:f.extract("cut_program.py",out,filter="data")
    assert sha(out/"cut_program.py")=="e85897ef2e8cff39b57efa2073f931c880677f31003423211f95f7e8c5e69d19"
    paths=[]
    for name,digest in VOCABS.items():
        p=out/(name+".tiktoken")
        with urllib.request.urlopen("https://openaipublic.blob.core.windows.net/encodings/"+p.name,timeout=60) as r:p.write_bytes(r.read())
        assert sha(p)==digest
        paths.append(str(p))
    fresh=out/"fresh_results.json"
    subprocess.run([sys.executable,"-u",str(out/"lazy_cut.py"),*paths,"--out",str(fresh)],cwd=out,check=True)
    old=json.loads((out/"aggregate.json").read_text())
    now=json.loads(fresh.read_text())
    assert old["toy"]==now["toy"]
    same_env=old["python"]==now["python"] and old["regex"]==now["regex"]
    same=same_env
    for v in VOCABS:
        x=old["vocabs"][v];y=dict(now["vocabs"][v]);y.pop("samples")
        for k in ("sha256","vocab","canonical_roots","left_prefixes","left_root_types","right_trie_prefix_entries","base_posting_blocks"):assert x[k]==y[k],(v,k)
        match=same_env and x["stdlib_sha256"]==y["stdlib_sha256"]
        if match:assert x==y,v
        same=same and match
    digest=sha(fresh)
    if same:assert digest==old["full_results_sha256"]
    print("LAZY_CUT_REPRO",json.dumps({"same_environment_and_inputs":same,"full_results_sha256":digest,"byte_equal":digest==old["full_results_sha256"],"comparable_counts_equal":True}),flush=True)
if __name__=="__main__":main()
