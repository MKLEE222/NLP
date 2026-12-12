# Density-Root3: cross-panel replay, development only

[Run](https://github.com/MKLEE222/NLP/actions/runs/48963529505) · [source](https://github.com/MKLEE222/NLP/tree/f7c7aeba40816f58cc6becb6db7ee393ca8e5f0f) · [timer](https://github.com/MKLEE222/NLP/blob/f7c7aeba40816f58cc6becb6db7ee393ca8e5f0f/quotient_regime/operators.inc.rs)

84 document windows reused across 4 jobs and 2 vocabularies. No independent G3 panel. Jobs 401 and 811 share a CPU model. Median of 9 within-document paired round ratios, then geometric mean over documents. No per-document selection.

|Panel|Wins vs pristine_matched|Group speedup range|Groups ≥1.30|
|---|---:|---:|---:|
|transfer|256/256|1.2418–1.5927|5/8|
|confirmation (old)|192/192|1.2081–1.4387|2/8|
|gutenberg|128/128|1.1850–1.3254|2/8|
|wtq_tables|96/96|1.2643–1.3710|4/8|

The same Root3 beats density_a1 in 563/672, a1_dual in 546/672 and root_dual in 520/672. All 32 group means favor Root3 against each of these three controls, but pooled wins against root_dual are 77.38%. Compare directly, not by dividing two medians against a third arm. Keep Density-Root3 as the development reference. This does not grant the proposed challenger gates.

Worst external cell: Gutenberg, job 523, o200k. To reach 1.30 at fixed reference time needs 1−1.185/1.30 ≈ 8.85% further time reduction if ratios improve uniformly. For a path with 2× local acceleration and no overhead this needs about 17.7% eligible time under that uniform-cost model. Use measured whole-request substitution before new AC work; the instrumented clock deltas do not give this share.

P95 below is nearest rank over all document-round **batch means** in a job/panel/vocabulary, not individual calls. Each Q_TIME divides elapsed time by 4–48 repeats. The maximum Root3/pristine P95 ratio is 0.9269. Individual latency and deployment RSS remain unmeasured. Treat counters and timings separately. No claim about cache misses.

## Results

Each column is speedup(strict wins)/P95 ratio; speedup >1 and P95 ratio <1 favor Density-Root3. Order: pristine_matched, density_a1, a1_dual, root_dual, q123_sentinel, dense_a_eager, pristine_tokenize.

```text
panel job vocab docs ref/Root3: geomean(wins), Root3/ref p95
confirmation 401 cl100k_base 24 1.2568(24)/0.9269 1.0202(19)/0.9722 1.0159(16)/0.9734 1.0289(17)/0.9825 1.2599(24)/0.8592 1.6143(24)/0.6307 3.6779(24)/0.2078
confirmation 401 o200k_base 24 1.2081(24)/0.9249 1.0234(19)/0.9769 1.0215(15)/1.0039 1.0297(16)/0.9966 1.2478(24)/0.8557 1.6222(24)/0.6199 3.7026(24)/0.1999
401 model name	: Intel(R) Xeon(R) 6975P-C
gutenberg 401 cl100k_base 16 1.2359(16)/0.7483 1.0964(16)/0.9273 1.1184(16)/0.9224 1.1342(16)/0.9291 1.5531(16)/0.7428 2.5347(16)/0.4836 8.5917(16)/0.1568
gutenberg 401 o200k_base 16 1.2500(16)/0.7617 1.0996(16)/0.9079 1.1111(16)/0.9178 1.1192(16)/0.8929 1.5742(16)/0.7629 2.5398(16)/0.4705 8.4001(16)/0.1645
transfer 401 cl100k_base 32 1.3086(32)/0.7187 1.0250(24)/0.9840 1.0130(15)/0.9891 1.0308(16)/0.9334 1.2961(32)/0.8031 1.5729(32)/0.7644 3.0720(32)/0.3799
transfer 401 o200k_base 32 1.2448(32)/0.7783 1.0290(25)/1.0079 1.0224(17)/1.0148 1.0360(16)/0.9637 1.2680(32)/0.8359 1.5535(32)/0.7812 3.0585(32)/0.3663
wtq_tables 401 cl100k_base 12 1.2732(12)/0.8081 1.0505(10)/0.9867 1.0702(12)/0.9846 1.0685(11)/0.9670 1.3423(12)/0.8590 1.9536(12)/0.6696 5.6023(12)/0.2336
wtq_tables 401 o200k_base 12 1.2755(12)/0.8012 1.0570(11)/0.9925 1.0788(12)/0.9774 1.0734(11)/0.9584 1.3423(12)/0.8609 1.9779(12)/0.6566 5.6334(12)/0.2359
confirmation 523 cl100k_base 24 1.2906(24)/0.8161 1.0217(22)/0.9794 1.0428(22)/0.9813 1.0210(15)/0.9739 1.2136(24)/0.9131 1.7201(24)/0.5071 4.4856(24)/0.1505
confirmation 523 o200k_base 24 1.2494(24)/0.8512 1.0131(18)/0.9987 1.0349(22)/0.9809 1.0188(19)/0.9855 1.1964(24)/0.9105 1.7241(24)/0.4879 4.4620(24)/0.1490
523 model name	: AMD EPYC 9V74 80-Core Processor
gutenberg 523 cl100k_base 16 1.2200(16)/0.8131 1.0473(16)/0.9728 1.0689(16)/0.9259 1.0409(15)/0.9553 1.4100(16)/0.7815 2.4967(16)/0.4803 9.9322(16)/0.1317
gutenberg 523 o200k_base 16 1.1850(16)/0.8075 1.0348(16)/0.9615 1.0783(16)/0.8871 1.0641(16)/0.9281 1.4116(16)/0.7724 2.4659(16)/0.4686 9.6109(16)/0.1339
transfer 523 cl100k_base 32 1.3510(32)/0.6991 1.0218(28)/0.9721 1.0374(29)/0.9677 1.0368(20)/0.9611 1.2323(32)/0.8352 1.6290(32)/0.7102 3.5626(32)/0.2933
transfer 523 o200k_base 32 1.2418(32)/0.7740 1.0224(29)/0.9942 1.0410(32)/0.9935 1.0297(28)/0.9979 1.2291(32)/0.8490 1.5929(32)/0.7397 3.4361(32)/0.3297
wtq_tables 523 cl100k_base 12 1.2869(12)/0.7575 1.0345(9)/1.0335 1.0556(11)/1.0015 1.0477(11)/0.9959 1.2795(12)/0.9575 2.1174(12)/0.6471 7.2852(12)/0.1970
wtq_tables 523 o200k_base 12 1.2643(12)/0.7966 1.0362(10)/0.9875 1.0407(8)/1.0149 1.0492(11)/0.9742 1.2886(12)/0.9378 2.1464(12)/0.6179 7.2721(12)/0.1973
confirmation 811 cl100k_base 24 1.2938(24)/0.9087 1.0292(20)/1.0070 1.0131(14)/1.0135 1.0303(16)/1.0157 1.2675(24)/0.9025 1.6480(24)/0.6171 3.7568(24)/0.2004
confirmation 811 o200k_base 24 1.2648(24)/0.8998 1.0290(21)/1.0000 1.0225(16)/1.0190 1.0295(15)/1.0209 1.2566(24)/0.9067 1.6515(24)/0.5975 3.9018(24)/0.1961
811 model name	: Intel(R) Xeon(R) 6975P-C
gutenberg 811 cl100k_base 16 1.2594(16)/0.7607 1.0901(16)/0.9187 1.1386(16)/0.8990 1.1336(16)/0.9035 1.5546(16)/0.7540 2.5666(16)/0.4695 8.7743(16)/0.1511
gutenberg 811 o200k_base 16 1.2585(16)/0.7674 1.0927(16)/0.9295 1.1277(16)/0.8970 1.1330(16)/0.9201 1.5590(16)/0.7732 2.5735(16)/0.4745 8.6608(16)/0.1607
transfer 811 cl100k_base 32 1.3189(32)/0.6863 1.0245(24)/0.9916 1.0043(13)/1.0361 1.0265(16)/0.9570 1.2847(32)/0.8116 1.5705(32)/0.7695 3.1284(32)/0.3659
transfer 811 o200k_base 32 1.2928(32)/0.7339 1.0272(25)/1.0109 1.0215(16)/1.0184 1.0331(16)/0.9710 1.2652(32)/0.8403 1.5591(32)/0.7778 3.1497(32)/0.3523
wtq_tables 811 cl100k_base 12 1.3655(12)/0.6614 1.0389(9)/0.9889 1.0704(10)/0.9820 1.0722(12)/0.9802 1.3428(12)/0.8593 1.9553(12)/0.6580 5.7290(12)/0.2220
wtq_tables 811 o200k_base 12 1.3443(12)/0.7107 1.0388(11)/0.9990 1.0677(9)/0.9921 1.0727(11)/0.9890 1.3295(12)/0.8752 1.9856(12)/0.6590 5.7081(12)/0.2341
confirmation 973 cl100k_base 24 1.4387(24)/0.8915 1.0136(20)/1.0025 1.0415(24)/0.9919 1.0382(20)/0.9960 1.1741(24)/0.9097 1.7873(24)/0.5020 5.0940(24)/0.1456
confirmation 973 o200k_base 24 1.4110(24)/0.8853 1.0208(21)/0.9824 1.0419(24)/0.9904 1.0338(22)/1.0008 1.1621(24)/0.9148 1.7889(24)/0.4913 5.0771(24)/0.1400
973 model name	: AMD EPYC 7763 64-Core Processor
gutenberg 973 cl100k_base 16 1.3254(16)/0.6795 1.0324(15)/0.9508 1.0619(16)/0.9251 1.1136(16)/0.8998 1.3371(16)/0.7952 2.7286(16)/0.4165 11.1224(16)/0.1178
gutenberg 973 o200k_base 16 1.3078(16)/0.7057 1.0134(11)/0.9583 1.0320(13)/0.9206 1.0642(15)/0.9152 1.2763(16)/0.8442 2.7117(16)/0.4191 10.6780(16)/0.1241
transfer 973 cl100k_base 32 1.5691(32)/0.6162 1.0133(24)/1.0042 1.0487(31)/0.8982 1.0411(24)/0.9116 1.1775(31)/0.9023 1.6265(32)/0.7212 4.0701(32)/0.2768
transfer 973 o200k_base 32 1.5927(32)/0.6290 1.0090(22)/1.0177 1.0317(30)/0.9681 1.0375(30)/0.9437 1.1519(32)/0.9457 1.6402(32)/0.6937 4.1877(32)/0.2987
wtq_tables 973 cl100k_base 12 1.3112(12)/0.8226 1.0134(9)/1.0190 1.0532(11)/0.9900 1.0416(10)/1.0059 1.1673(12)/0.9609 2.0074(12)/0.6419 6.4984(12)/0.2005
wtq_tables 973 o200k_base 12 1.3710(12)/0.7867 1.0263(11)/0.9971 1.0623(12)/0.9681 1.0563(11)/0.9802 1.1878(12)/0.9406 2.1301(12)/0.6050 6.8516(12)/0.1945
```

## Reproduction

Save the Python block as replay.py and run python3 replay.py quotient-results-{401,523,811,973}.zip in Bash using the original four benchmark ZIPs from the run, not the report bundle. Hashes checked before aggregation.

```python
import sys,hashlib,zipfile,statistics as st,math
from collections import defaultdict
hashes={"401":"f24efe133b39d7e9063a7fcdf946cf31bf2bd4dfc02a973cdd109fca6e5753d9","523":"06b366495b3dd53cae2dc8d194495e4d2a73da0837176abd9f29581f1d252a1a","811":"8f0e6247c1646d7daaee07c44a5a326351e092df4b489740408c299af482faa5","973":"164c31c3638643dbb49d772fdac315c890fd39e0921098bd48cbace19d28da51"}
N=dict(transfer=32,confirmation=24,gutenberg=16,wtq_tables=12)
R='density_root3'
refs='pristine_matched density_a1 a1_dual root_dual q123_sentinel dense_a_eager pristine_tokenize'.split()
seen=set()
print('panel job vocab docs ref/Root3: geomean(wins), Root3/ref p95')
for file in sorted(sys.argv[1:]):
 z=zipfile.ZipFile(file)
 for p in sorted(z.namelist()):
  j,name=p.split('/')
  if name=='cpu.txt':
   print(j,z.read(p).decode().strip());continue
  assert hashlib.sha256(open(file,'rb').read()).hexdigest()==hashes[j]
  panel,v,_=name.split('.')
  assert (j,panel,v) not in seen
  seen.add((j,panel,v))
  T=defaultdict(dict)
  for line in z.read(p).decode().splitlines():
   if line.startswith('Q_TIME,'):
    _,s,w,d,i,a,t=line.split(',')
    assert (s,w)==(panel,v) and a not in T[d,int(i)]
    T[d,int(i)][a]=int(t)
  docs=sorted({d for d,i in T})
  assert len(docs)==N[panel] and len(T)==9*len(docs) and all(len(row)==15 for row in T.values())
  def tail(a):return sorted(row[a] for row in T.values())[math.ceil(.95*len(T))-1]
  def score(a):
   g=[st.median(T[d,i][a]/T[d,i][R] for i in range(9)) for d in docs]
   return f'{st.geometric_mean(g):.4f}({sum(x>1 for x in g)})/{tail(R)/tail(a):.4f}'
  print(panel,j,v,len(docs),*(score(a) for a in refs))
assert len(seen)==32
```
