# W1 → W3 和 W2 · 开发排除交接 · HOLD

依据 [G3 v1](https://github.com/MKLEE222/NLP/tree/e49540e3b11bd98b66d207dd444f0287787c092e/G3)。本目录只有开发元数据，未申请正式正文。请 W3 并入全台排除集，W2 复核。以 (panel,id) 为行键，不能按 id 去重。development.csv 共 213 行，165 个不同已知内容 SHA-256，另 48 行仅有历史标识和字节数。dev-inputs.sha256 另列可核对的源档。此表不证明跨台全覆盖，W3 仍需汇合其他工作台、早期工程面板和 toks 档案。已有 SHA 无法代替字节 5-gram 比较。

- DGME/FLORES-200 3cb4c84，英、中、日、阿。校准 devtest 和确认 dev 各 16 窗，另有 transfer dev 32 窗。每窗 32 行。四语同段并簇，整个数据集及翻译排除。旧 [100 文档面板](https://github.com/MKLEE222/NLP/blob/af14e19c4b1502cdade87426b0c6c2e5c9e39e4f/ROOT_DENSITY_RESULTS.md) 还含 fresh 16、disjoint 32，从 [401 原始回执](https://github.com/MKLEE222/NLP/actions/runs/48944573581/artifacts/16604565818) 的 Q_DOC 取 ID 和字节数，ZIP SHA-256 927be5f840413ced3526f84c83142a43aaca4cc4ff3456f76f1669a51e2158e3。fresh 用 devtest 生成器，disjoint 具体拆分待核，两者均与缓存 dev 对应窗口长度不同。空哈希不可当作已排重。
- 校准 jupyter/nbformat、PrismJS/prism，确认 pallets/click、sphinx-doc/sphinx 各项目四文件。逐行附固定 SHA 和路径。整项目排除，含派生拷贝。
- [nltk_data](https://github.com/nltk/nltk_data/tree/5f09e470fe339e1a119dd174ca284129a3c7a5bb/packages/corpora) 的 Gutenberg 八作品各两窗，origin 为作品成员哈希，位置见 gutenberg.json。排除其他版本与译本。[WikiTableQuestions](https://github.com/ppasupat/WikiTableQuestions/tree/7d455a5a707b96341ef72aff9428749d443d8aa9) 12 个 CSV，排除同源表。
- prior 包括 MKLEE222/NLP 八份代码、Rust Book 所有权章节中英及日文 Pro Git，见逐行版本。stress、boundary、trace 为本地压力、边界、追踪材料。WB2_cert 六源码四合成，同 Root3_Mask3_CW 两个目录内容均在哈希并集中，具体上游须 W2 确认。算法生成随机串、重复串与合成测试均非独立来源。旧版本无记录处不补造。

## W3 私下交给执行端的兼容格式

每簇一个普通文件，无符号链接，平铺，文件名等于全局唯一不透明 cluster，建议 ASCII 字母数字及 ._-，不得为 . 或 ..。UTF-8 严格解码，非空，原字节长度不超过 4294967295，不换行转换、不重排 JSON、不做归一化、不删 BOM。特殊串按普通文本。大于上限或不兼容须开封前报告，禁止截断。仅交 384 正选，备用及反查表另存。目录外私有 CSV 可导出 source,group,cluster,sha256 四列，每行哈希针对原字节，另传签封清单摘要。此接口不改变 W3 数据登记格式。六组各 64+16，W3 处理资格、作品与项目并簇、同源译文、开发排除、正文去重、字节 5-gram Jaccard ≥0.85 和确定性选择，W2 审计。任何缺口保持 HOLD。
