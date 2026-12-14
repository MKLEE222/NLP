"""Generate one platform of synthetic positive receipts plus the exact W2 tie. No input texts."""
import csv,sys,random,gzip,hashlib,subprocess
from pathlib import Path
arms=dict(zip('tiktoken rust_gems dense_a_eager q123_sentinel density_a1 density_root3 official_matched official_flat pristine_matched pristine_tokenize mask D toks'.split(),[0,1,5,6,13,23,28,29,34,35,36,37,62]))
vs=['cl100k_base','o200k_base']
def order(keys,arms=arms):
 rng=random.Random(20261214)
 for p in [1,2]:
  for v in vs:
   for k in sorted(keys):
    for r in range(1,10):
     a=sorted(arms);rng.shuffle(a)
     yield p,v,k,r,a
if __name__=='__main__':
 out=Path(sys.argv[1]);out.mkdir()
 root=Path(__file__).resolve().parent.parent
 if (root/'G3').is_dir():root/='G3'
 keys={g['group']+f'_{i:03d}':(g['source'],g['group']) for g in csv.DictReader(open(root/'groups.csv')) for i in range(64)}
 for case in ['positive','tie']:
  f=out/(case+'.csv')
  with open(f,'x') as h:
   w=csv.writer(h,lineterminator='\n')
   w.writerow('platform source group cluster vocab process round arm ns'.split())
   for p,v,k,r,a in order(keys):
    s,g=keys[k]
    for j,arm in enumerate(a):
     x=10000+p+r+j+int(k[-2:]) if case=='positive' else 10000
     t=(x if arm=='D' else x*11//10) if case=='positive' else x*(52 if (arm=='D')==(s=='S2') else 1)
     w.writerow(['SYN',s,g,k,v,p,r,arm,t])
  print(case,hashlib.sha256(f.read_bytes()).hexdigest(),sum(1 for _ in open(f))-1,flush=True)
  subprocess.run([sys.executable,str(root/'score.py'),str(f),'density_root3','pristine_matched'],check=True)
  f.with_suffix('.csv.gz').write_bytes(gzip.compress(f.read_bytes(),mtime=0))
