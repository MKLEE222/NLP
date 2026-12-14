# W1 → W2 · D0 开发测量与 Rust 接口

仅供开发。英文与 Python 的新前端及数学认证由 W2 负责。W1 没有更改算法或阈值。原始 D0 保存在独立 engine 目录。公开文件含聚合值、接口与校验，内部包另附原生源码、依赖与完整开发回执。未公开任何文档正文。

## 计数和时间

[attribution.csv](attribution.csv) 给三批中位值和前端最小、最大值。N1 至 N4 依次为英中日阿，C1 为 Python，C2 为真实 JSON。N1_books 和 N1_FLORES 等是子集，不重复计入 all。文档明细及 SHA 见 [dev_panel.csv](dev_panel.csv)。各词表每批 80 文档，各文档内 12 次轮转运行逐路径取中位时间，组内累加后取比。文档按字节量贡献不同，不能当作 A 排名或 G3 权重。

|词表与开发组|片段数|≤3 字节|≥3 字节整片命中|实际 BPE 调用率|进入核心的字节|前端独跑 / 整文|预存切口后端 / 整文|单独写出 / 整文|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|cl 英文|30624|36.95%|72.97%|4.47%|7.98%|50.59%|63.69%|4.94%|
|o 英文|30418|36.36%|73.44%|4.59%|8.17%|48.69%|62.28%|4.63%|
|cl Python|144190|41.58%|66.28%|1.96%|3.78%|55.94%|59.85%|2.53%|
|o Python|146798|41.05%|67.27%|1.80%|3.13%|58.82%|59.05%|2.65%|

≤3 与整片命中在三字节处重叠。互斥核算为 single + pair + direct3plus + miss3 + memo + core_calls = pieces。三字节查词失败用局部规则，只有四字节及以上的实际求解进入 core。短片段按字节数统计。中、日两组约 85%–86% 的字节进入核心，须保留跨负载复核。

split 对同一文档轮转四项。0 为完整 run_arm(37)，1 仅逐片调用现有前端并 black_box 每片，2 以预存的 stock 字节长度逐次 split_at 后走原后端，3 将参考 ID 逐个 push 进独立 Vec。0、2、3 逐次全 ID 校验。1 只计片数，另在 check 中逐片对比 stock。3 是输出基准，实际的森林回溯、逆序和缓存拷贝各有额外成本。拆分后出现读切口和循环等新工作，且原有前后端可重叠。英文和 Python 的前端加后端超过整文约 14%–16%。禁止把两项相加或把独跑比值解释为可消除比例。

lab 使用独立插桩副本，各文档七次，记录 setup、front、short、lookup、memo、core、backtrack、emit、other 的原始间隔、调用数和流量。每次另测 4096 个空 tick，stages.py 按组中位空 tick × 次数扣除，保留负数和残差。逐文档取中位再累加。short 含 1/2 字节直接输出和三字节未命中求解，lookup 含 3 字节以上查词命中及失败，memo 为缓存探测，core 到输出回溯之前，backtrack 含 reserve、取链、逆序，emit 为直接命中和缓存复用写出，other 含缓存维护与循环。clock_adj_* 为这些诊断值除以 split 整文耗时 ×100，插桩破坏流水，部分组显著高估。优先采用实际调用量及批量计时。首批与独立编译或 Unicode 检查有时间重叠，保留整批，后两批顺序执行。每批原数见 stages*.csv、ratios*.csv。

## 接口与验证

内部包 engine/work/source/rust-gems/crates/bpe-openai/src/lib.rs 第 839 行 AdaptiveMoore16，第 1251 行 scan_raw，第 1370 行 next_piece，第 1386 行 Frontends。调用 bpe_openai::cl100k_base() 或 o200k_base() 后再调用 Frontends::from_last_recorded()，每个进程只装一个词表。冻结入口如下。

```rust
pub fn next_piece<'a, const UTF8_ADAPT: bool>(&self, text: &'a str) -> (&'a str, &'a str)
```

非空 rest，返回原文连续前缀 piece 和尾部 tail。要求 piece 非空、二者拼回原串、切口为 UTF-8 边界、与 g.split 逐片相等。raw_usize 给接受位置和模式编号，带 lookahead 的位置须按现有逻辑回退一个完整码点。禁止直接把接受位置当切口。engine/work/probe/src/operators.inc.rs 第 790 行是 encode_adaptive_unified。D0 固定低密度 FRONT_MODE=1、UTF8_ADAPT=false、SEED=100，高密度 2、true、101。1/2 字节走 byte_id/pair_id，3–8 字节走 pack_short/get_short_meta，长片走 get_long。请求长度 ≥4096 时启用本请求内两个 512 槽缓存。前端模式文件与词表绑定见 binding.sha。

请 W2 提供独立模块、版本摘要、构表入口和仅替换前端的调用点，列出适用输入、回退及证明。W1 将逐片、完整 ID、边界样本及两词表交叉核对，分别比较前端单跑、完整整文、表尺寸和初始化。保留 D0 与每项改变的单独对照。任何错误保留原始回执。无正式数据访问。
