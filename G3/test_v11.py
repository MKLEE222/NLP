import csv,json,hashlib,subprocess,sys,tempfile,itertools
from pathlib import Path
def test():
 with tempfile.TemporaryDirectory() as tmp:
    lock=Path(tmp)/"lock.json"
    lock.write_bytes(json.dumps(dict(platform="test",A="A",B="pristine_matched",arms=["D","A","pristine_matched","X"])).encode())
    digest=hashlib.sha256(lock.read_bytes()).hexdigest()
    for case in ["tie","win","missing","timeout","identity","boundary"]:
        path=Path(tmp)/"r.csv"
        with path.open("w",newline="") as h:
            w=csv.writer(h)
            w.writerow("platform source group cluster vocab process round arm ns".split())
            with Path(__file__).with_name("groups.csv").open(encoding="utf-8-sig") as g:
                for r,j,v,p,i,a in itertools.product(csv.DictReader(g),range(64),["cl100k_base","o200k_base"],[1,2],range(1,10),["D","A","pristine_matched","X"]):
                    if case=="missing" and a=="X" and j==0: continue
                    t=100 if a=="D" else (105 if case=="boundary" else 200)
                    if case=="tie": t=52 if (r["source"]=="S1")!=(a=="D") else 1
                    if case=="timeout" and a=="X": t=60000000001
                    w.writerow(["test",r["source"],r["group"],r["group"]+str(j),v,p,i,a,t])
        if case=="identity": lock.write_bytes(lock.read_bytes().replace(b'"A": "A"',b'"A": "X"'))
        run=subprocess.run([sys.executable,Path(__file__).with_name("score_v11.py"),path,lock,digest],capture_output=True,text=True)
        if case=="identity": lock.write_bytes(lock.read_bytes().replace(b'"A": "X"',b'"A": "A"'))
        if case in ["win","tie","boundary"]:
            assert run.returncode==0 and ("statistical criteria "+str(case!="tie")) in run.stdout and ("separately "+str(case!="tie")) in run.stdout,(run.stdout,run.stderr)
        else:
            assert run.returncode and {"missing":"incomplete panel","timeout":"invalid row","identity":"wrong preregistered lock"}[case] in run.stderr,run.stderr
        print(case,"OK")
if __name__=="__main__": test()
