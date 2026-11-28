# 定向补实验清单

默认状态：**不执行**。先完成论文初稿，再由导师根据明确缺口批准。

## P0：写作与复现检查，不需要新硬件实验

- [ ] 从 `figure-manifest.json` 和冻结 CSV 再生六张图。
- [ ] 核对正文中的每个数字与 `EVIDENCE_LEDGER.md`。
- [ ] 确认图注写明 map 与 confirm 的统计单位。
- [ ] 确认所有负结果、边界点和限制均保留。

## P1：仅在论点缺口明确时执行

### 方案 A：小型 PMU 三点复核

适用条件：审阅认为现有 M1/M4 PMU 与 formal confirm 的代表点衔接不足。

建议类别：

- 明确负区：小 M 或小 N。
- 边界区：五进程比值跨越或接近 1×。
- 明确正区：五进程均胜且约 2× 以上。

约束：预先固定 3 点、2 个独立进程、事件和循环次数；仍只测 cycles/instructions/branches/branch-misses；不宣称 cache/DRAM 机制。

### 方案 B：真实 INT8 分布敏感性

适用条件：投稿方向明确要求合成输入之外的分布证据。

约束：只改变输入分布，不引入 FP32 检索质量、Faiss 或候选召回；使用相同形状、相同方法和完整生命周期口径。

### 方案 C：选择规则留出验证

适用条件：论文决定给出简单 selector，而不仅是经验图谱。

约束：训练/拟合只用 map 的预定子集；留出形状用于验证；报告误选代价和边界带，不追求过度精确的阈值。

## 明确不做

- Faiss Flat/IVFFlat。
- INT8 candidate generation + FP32 reranking。
- Recall、TopK ID equality、candidate factor。
- X100/A100 planner 或异构调度。
- Knowhere/Milvus 后端。
- 服务并发、p95/p99、索引更新/删除。
- 大规模 cache/DRAM 归因；当前硬件事件不可用。
