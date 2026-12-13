# Internal recovery on Density-Root3 · development audit

[Registered design and generator](https://github.com/MKLEE222/NLP/blob/f9301019764a037b28291a6d984d5a6128e9b27f/internal_dev/install.py) · [Workflow revision](https://github.com/MKLEE222/NLP/blob/99fac28900f65e2b064b5d39eb7dbbdd581c2bd2/.github/workflows/ir-1213.yml) · [Run 49072499821](https://github.com/MKLEE222/NLP/actions/runs/49072499821)

Primary transfer comparison passed. Retain Mask3 as the integrated development candidate and preserve the frozen Root3 control. No default change or G3 opening. Internal replication only.

## Warm full ordinary IDs

Same generated binary, preprocessing, cache, routing, ordered output. Nine round-wise reference/candidate time ratios per window, median within window, equal-cell geometric mean. Two jobs (401 and 973) both AMD EPYC 9V45, two vocabularies, 84 previously used windows. 336 paired cells are repeated observations. No confidence interval or new-domain claim. The named confirmation panel is old development material.

|Panel|Mask3 vs Root3|Wins|vs forced|vs pristine_matched|External wins|
|---|---:|---:|---:|---:|---:|
|transfer|1.42773|116/128|1.41705|1.75220|128/128|
|confirmation|1.26842|76/96|1.26601|1.51089|96/96|
|Gutenberg|1.02955|61/64|0.99660|1.16779|64/64|
|WTQ|1.04247|41/48|1.02434|1.23782|48/48|
|pooled|1.23995|294/336|1.22503|1.47935|336/336|

All 16 panel × job × vocab means favor Mask3 over Root3. On transfer cl100k 401/973 give 1.47187/1.47447 and o200k 1.37518/1.39224. Across the 16 groups the external ratio spans 1.15791–1.91411. Root3 itself gives 333/336 and 1.19403 vs pristine_matched in this build. Earlier runs use different configurations and must not be pooled.

|Transfer language|Mask3 vs Root3|vs forced|vs pristine_matched|
|---|---:|---:|---:|
|Chinese|1.97162|2.01344|2.46374|
|Japanese|2.03591|2.01943|2.48419|
|English|1.02963|0.99290|1.12367|
|Arabic|1.00534|0.99877|1.37061|

Each language has eight windows reused across two jobs and vocabularies. The forced arm evaluates the projected mask and passes it to black_box without jumping. It is an imperfect code-generation control. Chinese and Japanese each give 32/32 over both Root3 and forced. Do not assign the small English, Arabic or Gutenberg differences to recovery.

|Alternative vs Root3|GM|wins / 336|
|---|---:|---:|
|Context3|1.23626|258|
|Exact2|0.74185|1|
|Exact3|1.05180|219|
|Hybrid|0.91984|97|
|Forced|1.01172|223|

Context3 vs Mask3 gives 0.99642 (114/336). It can accept more blocks but adds a second guard. No basis to promote it. Exact2 interval lookup costs dominate in this implementation. No CPU counter attribution.

## What is restored

For a valid ordinary UTF-8 piece, at an internal 3-byte scalar t, copy the isolated seed3 AC exit and all three prefix forest IDs only if a previous-byte test passes. For each canonical root u+v where v is a nonempty prefix of t, forbid the last byte of u. Also forbid the last byte of any nonempty u where ut is a vocabulary trie prefix. Project each forbidden byte to its low six bits. False positives cause fallback only.

For the first crossing in any partial prefix, the right operand begins at the cut, is canonical and is a prefix of t. Its left operand ends at the previous byte. A passing mask excludes all such crossings. Thus all isolated prefix encodings concatenate to the left encoding and their last IDs match. Any longer AC exit spanning the boundary would be one of the forbidden trie prefixes. With the old history untouched and the new history and exit equal, induction gives identical future execution. This argument also works when t is not itself a token. A safe final boundary alone would not prove the history property.

Context3 refines blocked cases by separately projecting length-one left operands and hashing the final two bytes of longer left operands for both conditions. Exact arms use rank-ordered edge subtree intervals for forest checks and a failure-tree Euler predecessor map for AC exits. Mask3 fallback advances one ordinary byte. Hybrid tries Mask3 before Exact2.

## Verification and costs

All six arms and checked clones compared full ID vectors against ordinary gold before timing. Checked clones also compare each accepted AC exit against replay from the root and every prefix forest ID against Root3 for each residual kernel invocation. Additional local run of the same artifact on the 49 historical Rule B cases from fbe27fc055cfe688fd40404d526c9cf0e2d89ade passed for both vocabs (98 cells). This does not extend to arbitrary pretokenizer splits.

Warm timer excludes shared index build, disk reads and loader. Raw Mask3 table is 524288 bytes per vocabulary on top of existing seeds. Experimental combined index blobs are 11683344 / 19975212 bytes, not standalone RSS. No deployment latency or cold-start claim. Bundle SHA256 for bpe-router c6221db53516d8e5547582773a16f3613bf5ceb401b423026685157caddcca98. Generated .ir files matched local generation byte for byte.

## Replay

Place workflow result ZIPs 16658404341 and 16658279879 at ir/401.zip and ir/973.zip, and report ZIP 16659115381 at ir/report.zip. The audit verified all 224 report rows and four transfer logs against raw job archives. Run from the parent of ir/.

```python
from pathlib import Path
from collections import defaultdict
import statistics as st
from zipfile import ZipFile
import hashlib
arms=['mask3','context3','exact2','exact3','hybrid','forced','pristine_matched','density_root3']
counts=dict(transfer=32,confirmation=24,gutenberg=16,wtq_tables=12)
ratios=defaultdict(list)
for seed in [401,973]:
 f=Path(f'ir/{seed}.zip')
 print(seed,hashlib.sha256(f.read_bytes()).hexdigest())
 z=ZipFile(f)
 for file in sorted(z.namelist()):
  if file.endswith('cpu.txt'):print(z.read(file).decode().strip())
  if not file.endswith('.log'):continue
  _,p,v,_=file.replace('/','.').split('.')
  d=defaultdict(dict);docs={}
  for l in z.read(file).decode().splitlines():
   a=l.split(',')
   if a[0]=='Q_DOC':docs[a[3]]=a[4:]
   if a[0]=='Q_TIME':
    _,suite,vocab,name,i,arm,t=a
    assert suite==p and v==vocab and arm not in d[name,int(i)]
    d[name,int(i)][arm]=int(t)
  assert len(docs)==counts[p] and len(d)==len(docs)*9 and all(set(x)==set(arms) for x in d.values())
  for name in sorted(docs):
   for a in arms:
    for ref in ['density_root3','pristine_matched','forced','mask3']:
     r=st.median(d[name,i][ref]/d[name,i][a] for i in range(9))
     for g in [p,'total',p+'_'+v+'_'+str(seed)]+([name.split('__')[0]] if p=='transfer' else []):ratios[g,a,ref].append(r)
for g,a,b in sorted(ratios):
 x=ratios[g,a,b];print(g,a,b,len(x),sum(i>1 for i in x),round(st.geometric_mean(x),5))
report=ZipFile('ir/report.zip')
lines=report.read('report.md').decode().splitlines()
assert len(lines)==224
for l in lines:
 seed,panel,v,a,b,r,w,n=l.split()
 g=panel+'_'+v+'_'+seed
 x=ratios[g,a,b]
 assert abs(st.geometric_mean(x)-float(r))<0.00000051 and sum(y>1 for y in x)==int(w) and len(x)==int(n)
for s in ['401','973']:
 z=ZipFile('ir/'+s+'.zip')
 for n in z.namelist():
  if 'transfer.' in n:assert z.read(n)==report.read('logs/'+n)
print('all 224 summary entries and 4 transfer files checked')
```
