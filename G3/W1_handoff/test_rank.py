from synthetic import order,arms
from rank_dev import rank
import tempfile,contextlib,csv,io
from pathlib import Path
keys={r['doc']:r for r in csv.DictReader(open(Path(__file__).with_name('dev_panel.csv')))}
with tempfile.TemporaryDirectory() as x:
 path=Path(x)/'demo.csv'
 with open(path,'w') as h:
  w=csv.writer(h);w.writerow('platform source group cluster doc vocab process round arm ns'.split())
  for p,v,d,i,aa in order(keys):
   g=keys[d]['group']
   for a in aa:
    w.writerow(['DEV','S1' if g.startswith('N') else 'S2',g,keys[d]['cluster'],d,v,p,i,a,100 if a=='D' else (52 if g.startswith('N') else 1) if a in ['density_a1','toks'] else 110])
 h=io.StringIO()
 with contextlib.redirect_stdout(h):rank(path)
 assert h.getvalue().strip().endswith('density_a1')
 print('synthetic tie and order PASS')
 rows=path.read_text().splitlines()
 for case,b in [('missing',rows[:-1]),('duplicated',rows+[rows[-1]]),('timeout',[rows[0],rows[1].rsplit(',',1)[0]+',60000000001']+rows[2:]),('wrong order',rows[:1]+rows[2:3]+rows[1:2]+rows[3:])]:
  path.write_text('\n'.join(b))
  try:rank(path)
  except ValueError:print(case,'rejected')
  except StopIteration:print(case,'rejected')
  else:raise AssertionError(case)
