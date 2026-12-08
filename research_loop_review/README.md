# GitHub 研究循环复核与冷编码探索（2026-12-08）

**结论。** 旧 o200k Rule B 放行后重启正则的路径确实不精确。V7
留出运行值得保留的是本轮同代两个索引版本相对历史实现的结果；它不证明
Scan1 相对同代强对照有大幅新收益。新的冷编码诊断中，固定参考预分词后，
继续切开单个预分词片段在这批自然文本上没有改善理想字节负载下界。

## 已核对的 Actions

| 运行 | 实际证据 | 可采用的结论 |
| --- | --- | --- |
| [最早失败](https://github.com/MKLEE222/NLP/actions/runs/46571051698) | 三个 job 均在实验阶段遇到 RecursionError | 工程失败，没有性能结论 |
| [早期分块](https://github.com/MKLEE222/NLP/actions/runs/46578970119) | 三机的普通 code/mixed_edits/documentation 加速比范围 0.482–0.747×，合成 stress 15.65–54.69×（统一口径是旧实现耗时除以候选耗时） | 压力收益与普通负载方向相反 |
| [后续索引 V4](https://github.com/MKLEE222/NLP/actions/runs/46585692138)、[V5](https://github.com/MKLEE222/NLP/actions/runs/46593596479)、[V5 variants](https://github.com/MKLEE222/NLP/actions/runs/46600946516)、[V6](https://github.com/MKLEE222/NLP/actions/runs/46627284071) | 工作流正常结束，日志性能门槛为 False | 绿灯表示程序完成，不等于性能过线 |
| [V6 归因](https://github.com/MKLEE222/NLP/actions/runs/46639706438) | 原生 matched 方案在 code/prose/reflow 大多占优；stress 表现与其他负载不同。这是归因实验，不是门槛放行 | 边界方案的收益取决于前端、执行和输出成本 |
| [V7 开发](https://github.com/MKLEE222/NLP/actions/runs/47038322447)；[V7 Click/Jinja 留出](https://github.com/MKLEE222/NLP/actions/runs/47038988122) | 每轮 3 机×2 词表×4 组；两种 V7 候选相对旧实现均通过原 gate。留出上 Scan1 相对每格最快旧实现 1.330–1.781×，split64 也达 1.320–1.756× | 与同代 split64 比，Scan1 留出 0.973–1.052×、中位 1.015×，19/24 >1；三机小效应、非普遍胜出。原 gate 没要求 Scan1 必须战胜 split64 |
| [多区间 Join](https://github.com/MKLEE222/NLP/actions/runs/47275444398) | 三机在提取阶段失败；已读 job 的 HTTPX Git blob 校验不匹配 | 没有多区间性能结果；不能写作算法失败 |
| [旧并行/CDC](https://github.com/MKLEE222/NLP/actions/runs/47989686049)；[勘误提交](https://github.com/MKLEE222/NLP/commit/87db69d21a71daf5c11b5bf8a767085ccea50919)；[勘误提交触发的运行](https://github.com/MKLEE222/NLP/actions/runs/47996023857) | 后者仍跑原实现；其提交只改 README，o200k 的已知反例没有被修复 | 隔离这些计时；不能用样本零差异覆盖构造反例。原始 raw 层结论与 full ordinary 正确性分开 |

V7 比例已从六份 runner 日志的配对行复核，中位数跨 24 个描述性格子，
不是独立样本的置信区间。split64/Scan1 等短名按当时脚本。
[已提取的日志行](actions.json) 不含流水线环境或附件，仅存实验相关字段。

## 新探索：固定参考预分词后，片段内切分有没有余地？

1. **最强的基线先免费利用已有边界。** 两套词表各对 136 份自然文本做
   完整普通预分词：四种 FLORES 语言各 32 个 32 行块，另加八条
   公开编辑轨迹的终态。另列三个构造类型的四个压力文档和旧 o200k 反例。
2. **保守的准则。** 在每个已知预分词片段中，标记所有可能的词表 token
   字面出现所跨过的切点。若某切点没有任何跨越的字面出现，任何实际
   BPE 合并都不能跨它。只用这个准则切原始 BPE 输入；切开后**从不**
   重启普通正则。这个充分条件沿用原始 BPE 的隔离结构。
3. **更宽松的离线对照。** 给出这次输入的全部真实规范 token 边界，
   在相同目标块长下切分。它不是在线算法，只用于判断即使知道全部
   内部切点，排程还能缩短多少。
4. **核验与归因。** 两臂都对每个文档实际重新编码切开的 raw 片段，
   校验完整 IDs 与 tiktoken encode_ordinary 一致。排程以任务字节数
   为代理，报 4/8 worker 的 LPT 和 max(ceil(总字节/workers), 最大任务)。
   前者是无开销的调度模型，后者是这个模型里的下界；都不是 wall time，
   不代表字节成本均匀也不包括正则、排程或完整输出。

每个词表各 136 份自然输入，约 1.00 MB，共核对 556,763 个自然 ID
（两个词表合计；两个阈值使用同一批文档，不算新样本）。最长参考预分词
片段是 219 字节，提高到 256 字节才启用的内部核在自然组一次也不触发。
降到 64 字节门槛、32 字节目标块时，两套各有 1,062 个候选片段，出现在
各 65/136 份文档中。两套各 **0/136** 得到更低的 4/8 worker 理想下界；
8 worker 的启发式 LPT 各只改善 3/136，最大约 0.26%，4 worker 为零。
给离线规范边界也没有改变这个判断。

压力组不同。在过滤拼接得到的 5,400 字节中日文长片段中，保守版将最大
任务降到 126–128 字节；0 成本 8-worker LPT 相对未切这一个片段约
7.14–7.23×（字节负载比，不是计时）。4,096 个连续空格则没有一个
保守内部切点，已知规范分词仍有切口。这两个对照分离了“任务本来不够大”
和“有一个大任务但证书太保守”。压力结果不外推自然文本。

**研究取舍。** 不在当前 FLORES/编辑终态上继续开发普适的片段内并行。
如果后续找到自然部署负载，经原生 profiler 确认单个 raw 预分词片段
确实占据关键路径，才有理由对它重开；门槛应同时看真实工作量和可认证
边界密度。在现有会话结果上，优先把 V7 中能独立成立的单遍前端分解与
强已有复用器统一对照；不能再用慢旧实现的倍率给新边界算子记功。

## 复跑

Python 3.12、tiktoken 0.12.0、regex 2026.12.6。
FLORES-200 英/中/日/阿 devtest 来自 DGME/FLORES-200 @ 3cb4c84；
编辑轨迹来自 josephg/editing-traces @ 762fa6c51605c88a05ebe5c4b9d4540caca30b97。
逐文件 SHA-256 已写入 [逐文档回执](cold_receipts.json.gz)。

    python3 research_loop_review/cold.py "$FLORES_DIR" "$TRACE_DIR" /tmp/cold256.json
    python3 research_loop_review/cold.py "$FLORES_DIR" "$TRACE_DIR" /tmp/cold64.json --threshold 64 --target 32
