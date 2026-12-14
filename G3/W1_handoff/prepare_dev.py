"""Validate only predeclared development input hashes. Write order files, no benchmarking."""
import sys,csv,hashlib
from pathlib import Path
from synthetic import order,arms
root=Path(__file__).resolve().parent
def check(b,m):
 if not b:raise ValueError(m)
def verify(folder):
 keys={r['doc']:r for r in csv.DictReader(open(root/'dev_panel.csv'))}
 check(len(keys)==80 and set(keys)=={f.name for f in folder.iterdir()},'DEV only')
 for d,r in keys.items():
  f=folder/d
  check(f.is_file() and not f.is_symlink(),'regular')
  b=f.read_bytes();check(0<len(b)==int(r['bytes'])<=2**29 and hashlib.sha256(b).hexdigest()==r['sha256'],d)
  b.decode('utf8')
 return keys
if __name__=='__main__':
 keys=verify(Path(sys.argv[1]))
 out=Path(sys.argv[2]);out.mkdir()
 streams={}
 try:
  for p,v,d,i,aa in order(keys):
   if (p,v) not in streams:streams[p,v]=open(out/f'p{p}.{v}.csv','x')
   print(d,i,*[arms[a] for a in aa],sep=',',file=streams[p,v])
 finally:
  for f in streams.values():f.close()
