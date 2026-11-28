# A100 IME 正确性与首批内核计时记录（2026-09-05）

本阶段完成 signed INT8/IP 的在线 packing、M4 四查询主路径、M1 尾部路径，并取得两轮可重放的小规模计时数据。所有原始日志均保留在 K3；本地另存同哈希副本。

## 已核实的正确性

- Task6 实现提交：`9f97a645e29c8500736e1150ae839ec5c1bcc34c`。
- 最终复核源码：`5c77ceadf23f70d37c017c7dd78cbfed393a19c6`，复核时仓库干净。
- CPU8、VLENB=128 bytes；GNU `vmadot ..., i8` 汇编通过，反汇编为 `smt.vmadot`。
- IME：原定 1,344 个组合，加 1 个预检、4 个极值补充，共 **1,349 个案例、437,629 个分数**，与 int64 oracle 全部相等。
- Scalar：100 案例、6,480 个分数；RVV：365 案例、27,877 个分数；全部相等。
- 测试包含输入非紧凑 stride、输出 padding、前后 guard、输入不被修改，另有 `dim=131040` 的全 -128/全127累加边界。
- 默认 CTest 5/5；在 CPU8 另行验证 scalar、RVV、IME、capability、原始 ISA probe。信号检测用真实子进程验证 SIGILL、非零退出与超时。

`scripts/process_guard.py` 是测试进程边界。生产 API 不宣称捕获 SIGILL，也不承诺硬件故障后的输出原子恢复；调用者必须在整个调用期间维持 A100 affinity。

## 构建与基线修正

本轮发现旧 scalar 对象包含自动生成的 RVV 指令，已通过独立构建目录和显式禁用自动向量化修正。入口 capability 代码也使用 baseline ISA；仅 VLEN CSR 读取在局部汇编作用域开放 V 扩展。日志保存了 scalar、capability、RVV、IME 四种对象的反汇编证据。

当前编译器为 **Bianbu GCC 15.2.0-16ubuntu1bb5**，区别于早期环境记录中的 bb1，已按新环境重新记录。历史结果保留其原始版本信息；不能静默合并不同工具链数据。

## 两轮计时与统计口径

矩阵：`dim={32,128,768}`、`nq={1,4,16,64}`、`nb={32,128,512}`；scalar、RVV、IME-online 三后端共108组。每组5次预热、30次测量，CPU8串行运行，后端顺序逐重复交错打乱。

- r1 开始：2026-09-05 09:40:44 +08:00，源码 `7ff076a7203d0ad99fb3c6cc15dc43545f74aded`。
- r2 开始：2026-09-05 09:43:10 +08:00，源码 `5c77ceadf23f70d37c017c7dd78cbfed393a19c6`；增加的是分析工具，计时二进制与 r1 哈希完全相同。
- 两轮共7,560条 raw，其中6,480条为测量、1,080条为预热；每条均校验完整输出，未发现分数错误或跨域执行。
- 两轮观测频率均为1.8 GHz。未收集PMU/温度，不能推断缓存命中率或无热影响。
- 总时间包围整个 `run()`，包含参数验证、分配、packing、计算、有效分数回写和释放；内部 kernel phase 包含循环和回写，不等于裸汇编时间。
- 数据在重复中复用；这是 warm-data 校准。使用 `steady_clock`，尚未实现完整计划要求的 `CLOCK_MONOTONIC_RAW` 计时器。

加速定义为 `median(RVV total) / median(IME total)`。r1在36个形状中有4个比较CV>10%，r2有3个；超标点均保留并标记。r1/r2按严格大于1计算分别有32/33个中位数胜点，但接近1的点应视为近似持平，不能只报胜点数量。

| 形状 (dim,nq,nb) | r1 总加速 | r2 总加速 | 解释 |
|---|---:|---:|---|
| 128,64,512 | 8.267× | 8.249× | 两轮均通过CV门槛；packing约占12% |
| 768,1,512 | 0.788× | 0.740× | 两轮均更慢；packing占约79%/80%，r2波动超标 |

r1最大14.535×的点有波动，不能作为稳定最大加速宣传。r2的33个稳定比较中，按说明性的±5%区间分类，有30个>1.05×、1个<0.95×、2个近似持平；该区间不是统计显著性检验。

## 对论文路线的意义与下一步

当前证据支持“批量和复用能摊薄packing成本，单查询在线packing可能抵消计算收益”这一实验假设；仍需 prepacked 对照和PMU验证原因。现有M1/M4来自候选代码，不能把移植本身作为新的算法贡献。

学生下一步：补齐prepacked与输入/结果schema；优化RVV参考；复测不稳定和边界点；再运行更大候选集、完整矩阵及PMU子集。

Paper1下一步：优先验证INT8辅助检索＋FP32精排或可执行浮点IME路线，明确结果语义；随后测真实Faiss请求的总成本。当前INT8内核加速不能与此前FP32 Faiss跨域基线直接相乘，不能宣称数据库端到端加速。

## 证据定位

K3根目录：`/mnt/data/lyd/vector-ime`。

- 正确性日志：`logs/student-task6-20260905-r1`、`-r2`、`-r3`；r3为已提交源码最终复核。
- 两轮raw：`results/raw/student/calibration-20260905-r1`、`-r2`。
- 处理结果：`results/processed/student/calibration-20260905-r1`、`-r2`，含groups.csv、comparisons.csv、summary.json。
- 源码：`experiments/ime-kernels`；构建：`build/ime-kernels-a100-task6`。
- 本地证据根：`E:\学术论文\k3-results\phase29\student-evidence-20260905`。

证据压缩包SHA-256：`94b1bc2c680163ddc99bc1ffe7fa6283f35d701803ebaaf2868a39fd2895b8d3`。
r1 JSONL SHA-256：`cd47b3d6559fc82a77da3275db2c2e2f2b34a1c5289d0da0c5eb737ccf193684`。
r2 JSONL SHA-256：`f7f8f9a4806b279ed19b1668d9c96599ddd146336c9e3463b7879548c5ac9e1f`。
两轮计时二进制SHA-256：`4b79f6c4acaa715bdcca39a52baf4a5128f2f3abab402cd081f1b4ac5b9650d5`。

上游许可原文已随源码保存，来源为 [llama.cpp LICENSE](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/LICENSE) 和 [Knowhere LICENSE](https://raw.githubusercontent.com/zilliztech/knowhere/main/LICENSE)；完整候选版本来源见 `CANDIDATE_PROVENANCE.md` 和 `THIRD_PARTY_NOTICES.md`。
