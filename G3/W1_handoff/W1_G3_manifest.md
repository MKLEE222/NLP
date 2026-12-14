# W1 工程交接 R1 · 2026-12-14 · HOLD

[方法签定版](https://github.com/MKLEE222/NLP/tree/e49540e3b11bd98b66d207dd444f0287787c092e/G3) · [W3 缺组裁决](https://github.com/MKLEE222/NLP/blob/ce7f6d191b84fbce81d03b5716f5bc28de9caa65/G3/W3_A_RULING.md) · [原交接](https://github.com/MKLEE222/NLP/tree/005aa5c14d907dfd44c953b6cfd1267d035e31d0/G3/W1_handoff) · [W2 阶段交接](front.md)

**D0 保留，A=PENDING，B=pristine_matched。一次性 DEV 排名尚未执行。正式 G3 未开封。** 最新分工为准备排名及 W2 集成，未根据计时结果改变候选、资格、参数或主统计量。公开目录含脱敏结果和校验脚本。内部源码包单独交接。请 W2 核验候选与簇范围，W3 记录缺口。

## 候选与绑定

D0 为 Density-Root3 + Mask3 + Direct4-Expanded，run_arm(37)。旧底座 07c917bb60e82a6303fec5be05ae1191fd5dd250，后续本地快照逐文件绑定。D0 运行器 ELF SHA-256 为 2ecd533a82b3eb3ff94adf9234c46297e1e8ae882caed06ecc8b2f43f082801e，原 R0 包仍独立保存。完整源码、词表、索引与各副本见 [receipt.sha256](receipt.sha256)、[binding.sha](binding.sha)。D0、lab 插桩、split 分离计时及同场候选载体分目录。split ELF 为 37d10474f985a516bb2bae5e26edf939bf8a4032496d2c38159d550afc2dacfb，两个路由及两个核心的归一化指令指纹与 D0 全同，lab 仅两核心指纹相同。正式 ELF 尚未签收。

固定四个 32 字节窗，长度小于 128 走低密度，阈值 13。两表逐根绑定 m、长度、H。M1 普通搜索每节点保守计费 d=0 为 2，否则为 5+ceil(log2 d)，覆盖校验、历史读取、Rust binary_search_by_key 的至多 ceil(log2 d)+1 次键探测及右界检查。沿合法孩子及失败上行路径取最大累加，最长候选入口另计。100256/199998 根最大 H=45/44，均过 6 bit_length(m)+3，裸 B6 会有 47/45 根未过。两词表实际走 W=0，M2 既有 W=1 分量加权为词表级后备，按剩余分量质量构树，下降以 log(父质量/子质量)+常数计费，路径求和望远镜消去，质心深度对数。此包只接受两份绑定词表，摘要异常中止。未测 M2 运行性能。认证计入构造，D0 自检 LAYOUT 77.94/123.73 ms 包含布局工作，不能当纯认证时间。首次开发自检因空串边界被非空校验挡住，保存 first，随后只允许 check 接收空串。复测 131×2×20 全 ID 通过，正式仍要求非空。

## 对手资格与输入

[13 臂表](eligibility.csv) 使用实际名称。tiktoken 79dc2c0533685b893616c78160b5d9e40876e724 为普通整文裁判，rust-gems f8f43ad7e7684dc70575b105e03fb01e3832d28c 用公开 encode，均以绑定树为准。ICML 直接实现 ModelTC mtc-inc-bpe 0.9.2 [6fcbe980](https://github.com/ModelTC/mtc-inc-bpe/tree/6fcbe980ebb77c0e840169eefe9a368fae547bab)，35 逐片公开 tokenize，反向链恢复有序 ID，34 纯净依赖配共同前端及缓存，28/29 为扩展副本。5/6/13/23 保留稠密、Q123 和历史密度控制，36 仅内部增量。G0 历史倍率和 Python 烟测不参与排名。

**toks 建议入围，待 W2 复核。** [libtoks 0.3.4](https://github.com/actual-computer/toks/tree/9bdb818c347e66854645cc233f165c3e53d028f2) 原生 C ABI，静态链接，GCC -O3，实测自动 tier=3 AVX2。两表原始 rank 转 ByteLevel，列出左右子词均更早的拆分，按父 rank 排列，189704/374819 对。cl 使用库支持的标准 cl100k 表达式拼法，o 沿用冻结模式。无 added token，encode flags 54，关闭后处理、填充、截断、跨段 memo。每请求在计时内 scratch_init 重置片缓存，预分配可复用工作区，每次独立申请 Vec。接口上限 2^29 字节，小于 D0 的 u32 位移上限。请 W3 在开封前核对兼容性，不能擅改条件、切分或删样。开发 80×2 与额外压力 20×2 完整 ID 一致，含每个 Unicode 标量置于固定 a…b 空格上下文。有限验证不能推出所有字符串等价。未复跑 W3 的 Python 烟测。

[开发面板](dev_panel.csv) 含 29/13/13/12/11/2 份，所有臂共享。C1 按 Python 源文件，C2 为 Prism package-lock.json 与 nbformat 的有效 Notebook JSON，固定版本、哈希见 development.csv。两项目原已整体排除。未新增项目。FLORES 现有 48 个 dev 窗按语种内一簇，平行译文、Rust Book 双语及 nbformat 跨组相关只用于开发。另有 devtest 校准窗口及 fresh/disjoint 旧窗未完整复原，Gutenberg 1342 仅有 W3 哈希，均保留排除。见 [追加排除](exclusion_addendum.csv)。不声称 80 份已涵盖全部历史共同合格簇。W2/W3 需复核可用范围、Notebook 的 C2 身份及跨组项目归属。未擅取子集排名。

## 执行与证据

准备机 AMD EPYC 9V74、Linux 6.18.64 x86-64、CPU 2，独立 Unicode 检查 CPU 3。rustc 1.100.1、LLVM 23.1.5、cargo release --locked --offline、thin LTO、codegen-units=1。D0 构建 40.666 秒，最大子进程 RSS 1161420 KiB，运行峰值须单独采。Python 3.12.16、NumPy 2.3.5。线程为单线程，文件读入与建表外置，计时从 Instant 到返回完整独立 Vec，经 black_box，析构和核验外置。普通 UTF-8 特殊串作普通文本，不跨请求复用文本结果。非主测缓存关闭路径仅 105/106/113/123/128/134/136/137，其他库原生能力须单列。

prepare_dev.py 检查输入 SHA 后生成四份顺序表。两个独立进程批次，每批 cl 后 o，按文档键排序，2 次预热，9 轮单次，Python Random(20261214) 单流逐轮洗排序臂名。DEV 预计 37440 行，不接受 G3 格式。rank_dev.py 校验每行完整性和超时，以同轮 ref/D 中位数、进程、簇内文档、组内簇、四 N 各 1/8、两 C 各 1/4、词表各半计算。正数下与对数口径等价，以有理积判严格同值再按臂名排序。仅做合成测试，未锁 A。主测独立逐平台 CSV 表头为 platform,source,group,cluster,vocab,process,round,arm,ns。保留原始 READY、BEGIN、WARM、RAW、PASS、错误、进程退出码、时间戳、计划和环境。任何故障停并保全，禁止覆盖、补测或换臂。

synthetic.py 在交接目录的上级或同级 G3 下读取冻结 score.py，两个合成平台夹具各 179712 行，示例 A=density_root3 仅测格式。原版对 52 和倒数误判为 True，见 synthetic.txt。待 W3 修正版正式 SHA，禁止以旧版签通过。noise.py 仅对已有历史 d4、B 与 Mask3 的 3 进程 × 9 轮估计重复噪声，未用 CSV 替 JSON。旧 C2 缺失，未作全组排名或补权。若六组独立且等方差，词表平均后簇对数效应标准差为 σ 时，64 簇/组的近似 95% 半宽因子 exp(1.96 σ sqrt(3/1024))。σ≈0.46 时约 1.05。此为敏感性分析，真实精度待同场回执，不能据此认定样本量足够。

仍缺 W3 数据冻结回执、正式两类硬件锁定、修订评分绑定、A 最终资格、统一执行超时与不可覆盖归档验收、各臂隔离成本与缓存及极端样本规程、W2/W3 审阅和负责人开闸。维持初始化 600 秒、请求 60 秒。每平台分别要求 A/B 的分层 10000 次 95% 下端均大于 1 且每词表点估计大于 1，应用预算另验 GM≥1.05、各词表 P95≤1.10、D 单词表进程峰值 RSS≤512 MiB。不得使用本轮数据宣布正式竞争力。
