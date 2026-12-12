# G0 · ModelTC 直接近邻与整文合同

[开发回放](https://github.com/MKLEE222/NLP/actions/runs/48945744081) · [固定实现与协议](https://github.com/MKLEE222/NLP/tree/02c07b09332dcb2e1157104d419cf48645c4cda5/g0) · [论文](https://arxiv.org/abs/2605.30813) · [官方源码](https://github.com/ModelTC/mtc-inc-bpe/blob/6fcbe980ebb77c0e840169eefe9a368fae547bab/src/inc_bpe.rs)

2026-12-12 核验时上游 main = 6fcbe980ebb77c0e840169eefe9a368fae547bab，Cargo manifest 0.9.2。以提交为准。上游提供分词核，普通文本的前端、词表转换、缓存与独立 Vec<u32> 输出由本仓库适配。不是上游独立整文产品。研究二进制附加其他方法，未改普通 feed 与 current_token_chain 的算法体。未测提前输出、每前缀查询或最坏时间；不以整文结果否定论文保证。

- official_tokenize：rust-gems 分片，每片调用官方 tokenize，返回状态，逆向回溯并按片翻转。不是单纯返回末状态。
- official_reuse：相同分片，整片直查，未命中时 reset/reserve/feed，复用状态。official_flat 再引入 >=4096 字节时 1024 槽、片长 <=32 的请求内缓存。
- official_matched：更强的混合对照，使用我方密度决策、分层词表、短片解与缓存，仅残余片段调用官方核。与 Density-Root3 的差异包含内核、状态存储和输出链；不能全部归给根恢复。根恢复看 density_a1。byte_eager 是本仓库实现，非论文 eager。
- 每词表在 24 份 calibration 内，取每文档每 runner 七轮时间中位数，跨文档和 runner 取几何均值最小者。列出前三种适配中最佳和第四种混合对照。不同 runner 不是独立文本。transfer 是 32 份已使用文档，每语种八份，九轮配对；不是 G3。时间含完整输出，构建、进程冷启动与独立 RSS 未测。

## 裁决
两词表在四臂中都选出 official_matched；前三臂中均为 official_flat。冻结 matched 为 G3 必测对照，另留 flat 和内部 density_a1。G3 前核验纯净依赖构建、固定全套可部署对手及未见数据。两台机器分别为 401 AMD EPYC 7763、973 Intel Xeon 6975P-C。

对 matched，128/128 文档×词表×机器单元的九轮中位比大于 1，分组中位 1.089–1.822。对 density_a1 仅 118/128，分组 1.007–1.062。英文 Intel 两词表各 5/8；此前英文方向随运行变化，不主张稳定提升。不得用前一个数字宣称根恢复单项效果。

## 数据
校准为 ns；transfer 各列为同轮对照时间 / density_root3 时间，先轮后文档取中位，括号是八篇中严格胜出数。列顺序：flat、matched、byte_eager、density_a1、q123_sentinel、dense_a_eager、rust_gems、tiktoken。
```text
cl100k_base [('official_tokenize', 326875), ('official_reuse', 215104), ('official_flat', 209699), ('official_matched', 115896)]
eng /tmp/g0401.zip 4.749(8) 1.207(8) 4.464(8) 1.057(8) 1.292(8) 2.681(8) 6.950(8) 13.291(8)
eng /tmp/g0973.zip 3.882(8) 1.091(8) 3.744(8) 1.011(5) 1.479(8) 2.320(8) 5.640(8) 11.183(8)
zho /tmp/g0401.zip 2.336(8) 1.822(8) 1.589(8) 1.031(8) 1.159(8) 1.364(8) 2.715(8) 7.021(8)
zho /tmp/g0973.zip 1.743(8) 1.303(8) 1.460(8) 1.033(8) 1.222(8) 1.338(8) 2.867(8) 6.981(8)
jpn /tmp/g0401.zip 2.212(8) 1.748(8) 1.520(8) 1.021(7) 1.207(8) 1.356(8) 2.742(8) 7.652(8)
jpn /tmp/g0973.zip 1.644(8) 1.255(8) 1.419(8) 1.021(8) 1.279(8) 1.339(8) 2.953(8) 7.424(8)
arb /tmp/g0401.zip 2.362(8) 1.492(8) 1.915(8) 1.026(7) 1.084(8) 1.393(8) 3.468(8) 7.705(8)
arb /tmp/g0973.zip 2.285(8) 1.557(8) 1.915(8) 1.062(8) 1.104(8) 1.413(8) 3.799(8) 8.388(8)
o200k_base [('official_tokenize', 367808), ('official_reuse', 230030), ('official_flat', 224893), ('official_matched', 116557)]
eng /tmp/g0401.zip 4.886(8) 1.244(8) 4.472(8) 1.052(8) 1.272(8) 2.726(8) 6.891(8) 7.825(8)
eng /tmp/g0973.zip 3.900(8) 1.089(8) 3.787(8) 1.007(5) 1.492(8) 2.417(8) 5.746(8) 6.748(8)
zho /tmp/g0401.zip 2.189(8) 1.779(8) 1.479(8) 1.032(8) 1.137(8) 1.327(8) 2.153(8) 5.802(8)
zho /tmp/g0973.zip 1.554(8) 1.183(8) 1.382(8) 1.024(8) 1.194(8) 1.272(8) 2.293(8) 6.240(8)
jpn /tmp/g0401.zip 2.126(8) 1.722(8) 1.444(8) 1.015(8) 1.192(8) 1.332(8) 2.207(8) 6.450(8)
jpn /tmp/g0973.zip 1.508(8) 1.160(8) 1.342(8) 1.020(8) 1.244(8) 1.279(8) 2.529(8) 6.790(8)
arb /tmp/g0401.zip 2.382(8) 1.506(8) 1.913(8) 1.038(8) 1.079(8) 1.525(8) 2.819(8) 4.254(8)
arb /tmp/g0973.zip 1.992(8) 1.257(8) 1.728(8) 1.015(6) 1.056(7) 1.363(8) 3.160(8) 4.968(8)
```
## 复算
下载 quotient-results-401 和 973，依次作为脚本参数，预期 ZIP SHA256：
- df2a67878f40a4e0fe8286028161a3b1186394d6fc7271fddf42155f038e0975
- bde12e5cea378f4cce7d8c26b91ef534bb671ea2ab16977ae0025882f25050ac

```python
import sys,zipfile,statistics as st,csv,math
from collections import defaultdict
t=defaultdict(dict)
for f in sys.argv[1:]:
 z=zipfile.ZipFile(f)
 for p in z.namelist():
  if p.endswith('.log'):
   for r in csv.reader(z.read(p).decode().splitlines()):
    if r and r[0]=='Q_TIME':
     _,s,v,d,i,a,n=r
     assert a not in t[f,s,v,d,int(i)]
     t[f,s,v,d,int(i)][a]=int(n)
assert len(t)==2*2*(24*7+32*9) and all(len(x)==11 for x in t.values())
refs=['official_tokenize','official_reuse','official_flat','official_matched']
for v in ['cl100k_base','o200k_base']:
 def docs(s):return sorted({d for f,ss,vv,d,i in t if ss==s and v==vv})
 def score(a):return st.geometric_mean(st.median(t[f,'calibration',v,d,i][a] for i in range(7)) for d in docs('calibration') for f in sys.argv[1:])
 print(v,[(a,round(score(a))) for a in refs])
 native=min(refs[:3],key=score)
 for lang in ['eng','zho','jpn','arb']:
  for f in sys.argv[1:]:
   out=[]
   for a in [native,'official_matched','byte_eager','density_a1','q123_sentinel','dense_a_eager','rust_gems','tiktoken']:
    ds=[st.median(t[f,'transfer',v,d,i][a]/t[f,'transfer',v,d,i]['density_root3'] for i in range(9)) for d in docs('transfer') if d.startswith(lang)]
    assert len(ds)==8
    out.append(f'{st.median(ds):.3f}({sum(x>1 for x in ds)})')
   print(lang,f,*out)
```
