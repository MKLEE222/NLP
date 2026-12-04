import argparse,hashlib,json,pathlib,shutil,subprocess,sys,tarfile,urllib.request
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parent
VOCABS={"cl100k_base":"223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7",
"o200k_base":"446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"}
HELPERS={"semantic_order_probe.py":"d670721b10ae133220be99652894bc9a285c6da9","interval_lab.py":"4dad64b8e1477f0620a21d48ebbce4d3133bbbd7","fringe_lab.py":"076085760d94235a73f3a3c97d9fdbd42586b697","structure_lab.py":"b3bf612c6f4a3dd0eb22be08e5b5fe9f1cbccccc"}
def blob(path):
    b=path.read_bytes()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("suite",choices=["lifted","residual"]);p.add_argument("vocab",choices=VOCABS);a=p.parse_args()
    out=ROOT/"structural-lifted-output"/(a.suite+"-"+a.vocab);out.mkdir(parents=True,exist_ok=True)
    archive=HERE/"local_probes.tar.xz"
    assert hashlib.sha256(archive.read_bytes()).hexdigest()=="da1542e1f853911cb583c65a4585769b701ffe433879a8a0e6bf842a82be7724"
    with tarfile.open(archive,"r:xz") as t:t.extractall(out,filter="data")
    previous=ROOT/"structural_followup"
    assert blob(previous/"local_probes.tar.xz")=="7002b059e69a6b374e3fb9b6d5c8682d43793e02"
    with tarfile.open(previous/"local_probes.tar.xz","r:xz") as t:t.extract("semantic_order_probe.py",out,filter="data")
    for name in ("fringe_lab.py","structure_lab.py"):shutil.copy2(previous/name,out/name)
    shutil.copy2(ROOT/"math_probes"/"src"/"interval_lab.py",out/"interval_lab.py")
    for name,sha in HELPERS.items():assert blob(out/name)==sha,name
    path=out/(a.vocab+".tiktoken")
    with urllib.request.urlopen("https://openaipublic.blob.core.windows.net/encodings/"+path.name,timeout=60) as r:data=r.read()
    assert hashlib.sha256(data).hexdigest()==VOCABS[a.vocab]
    path.write_bytes(data)
    name={"lifted":"lifted_compose","residual":"residual_quotient"}[a.suite]
    subprocess.run([sys.executable,"-u",str(out/(name+"_probe.py")),"--out",str(out/"fresh_results.json"),str(path)],cwd=out,check=True)
    old=json.loads((out/(name+"_results.json")).read_text())
    new=json.loads((out/"fresh_results.json").read_text())
    same=old["stdlib_sha256"]==new["stdlib_sha256"]
    if a.suite=="lifted":assert old["toy"]==new["toy"]
    if same:assert old["vocabs"][a.vocab]==new["vocabs"][a.vocab]
    elif a.suite=="residual":
        for k in ("right_classes","left_classes","right","left"):assert old["vocabs"][a.vocab][k]==new["vocabs"][a.vocab][k]
    print("STRUCTURAL_LIFTED_REPRO",json.dumps({"suite":a.suite,"vocab":a.vocab,"same_stdlib":same,"all_comparable_counts_equal":True}),flush=True)
if __name__=="__main__":main()
