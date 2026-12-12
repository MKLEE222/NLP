import sys,zipfile,io,csv,statistics as st,collections
print('ratios: dual/A1, matched/dual, matched/A1, dual/Root3; counts: terminal,8,4,2,all')
counts={}
for path in sorted(sys.argv[1:]):
 z=zipfile.ZipFile(path)
 for name in z.namelist():
  if name.endswith('cpu.txt'):print(z.read(name))
  if '/transfer.' not in name: continue
  times=collections.defaultdict(dict)
  pieces=collections.defaultdict(list)
  for row in csv.reader(io.TextIOWrapper(z.open(name))):
   if not row: continue
   if row[0]=='Q_TIME':
    _,s,v,d,r,a,ns=row
    times[d,int(r)][a]=int(ns)
   if row[0]=='CLOSURE_DOC': doc=row[3]
   if row[0]=='CLOSURE':pieces[doc].append(tuple(map(int,row[1:])))
  print(name)
  for lang in ['arb','eng','jpn','zho','']:
   docs=sorted(d for d in pieces if d.startswith(lang))
   assert len(docs)==(8 if lang else 32)
   vals=[]
   for a,b in [('a1_dual','density_a1'),('official_matched','a1_dual'),('official_matched','density_a1'),('a1_dual','density_root3')]:
    ratios=[st.median(times[d,i][a]/times[d,i][b] for i in range(9)) for d in docs]
    vals.append((round(st.geometric_mean(ratios),4),sum(x>1 for x in ratios)))
   totals=list(map(sum,zip(*(x for d in docs for x in pieces[d]))))
   assert counts.setdefault((v,lang),totals)==totals
   print(lang or 'all',*vals,totals,[round(x*100/totals[-1],1) for x in totals[:-1]])