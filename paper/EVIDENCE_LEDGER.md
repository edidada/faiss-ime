# 学生论文证据账本与写作边界

冻结日期：2026-09-09

## 1. 论文问题与范围

**研究问题**：在 K3 A100 单核域中，signed INT8 inner-product 距离计算在什么 M/N/K、tile 利用率、tail、packing 和复用条件下，应选择 IME 而不是 RVV？

**允许声称**：

- 比较 A100 上 scalar、多个原生布局 RVV、packed-layout RVV 控制和 IME。
- 描述并确认完整生命周期性能 crossover。
- 解释查询批量复用、N32 tile 利用率、tail、数据库准备和输出布局对性能的影响。
- 使用 cycles/instructions 支持“执行工作减少”或“固定开销抵消收益”的机制解释。

**禁止越界**：

- 不声称 Faiss FP32 距离算子被 INT8 IME 语义等价替换。
- 不讨论 Recall、candidate factor、FP32 reranking、X100/A100 调度、Faiss/Knowhere/Milvus 集成。
- 不把 packed-layout RVV 作为普遍公平的 headline baseline。
- 不声称 cache miss、DRAM 流量或共享 IME 资源机制已被证明。
- 不声称测试过的五个 RVV 实现是全球最优 RVV。

## 2. 证据链

### E1：正式 crossover map

- 原始数据：`k3-results/phase31/strong-rvv-formal-map-20260909-r1/`
- 分析：`k3-results/phase31/strong-rvv-formal-map-20260909-r1-analysis/`
- 源码提交：`7a08593bf3c4924b62ea3a7c2aeab31c97397332`
- 二进制：`0d9152e1c38e5e61150aebc6ebe7c30e283d524ed5432cff9ff1c1e51a6896d5`
- 验证：`ffe50d20950d3722f5d94573dbca96cb9a5205dea4aa4cd96e029aa097be80b3`
- run manifest：`f500d753cf121a556fc45c058cef0c6ed2df8e265eab62d20deb69d5df5dca63`
- 覆盖：318 形状，20,988 raw，17,490 measured。
- 结论：232/318 胜出；中位 2.383×；M=1 中位 0.543×，M=4 中位 1.319×，M=64 中位 6.072×。
- 限制：每形状仅一个进程，只用于广域描述。
- 图：Figure 1、Figure 2。

### E2：五进程确认队列

- 原始数据：`k3-results/phase31/strong-rvv-formal-confirm-20260909-r1/`
- 分析：`k3-results/phase31/strong-rvv-formal-confirm-20260909-r1-analysis/`
- run manifest：`6f5bec058e0a0f1456367d3da13738ef5c8875d0441c458b2666d2b3ab76e6fb`
- 选择文件：`203ef271a81f9e46f99b0def0fc37d905274f2f964900031ac0460344d6bdd9f`
- 覆盖：18 形状、90 独立进程、34,650 raw、29,700 measured。
- 结论：10/18 胜出；中位 1.042×；范围 0.421–8.398×。
- 与 map 的 17 个重叠点中 15 个方向一致；两处翻转均在约 1× 边界。
- 图：Figure 4；Figure 1/2 的边界解释由该队列支持。

### E3：M1/M4、tile 和 PMU

- 原始证据：`k3-results/phase29/m1m4-evidence-20260905/`
- 分析：`k3-results/phase29/m1m4-analysis-20260905-v1/`
- 源码提交：`7725ecf131b6e973528854314d988484d7f9c3b4`
- 二进制：`1b8a767070ad0fdc5a0e0eb67cd06a6b225d4932cecabba1e5cb9c4fa6837767`
- 覆盖：33,960 raw；28,980 measured；180 条 PMU measured。
- 结论：
  - `d128/M4/N32`：compute/copy 约 1.792×，完整调用约 1×；M4 指令不降。
  - `d768/M16/N512`：完整调用约 2.88×，约 2.97× 更少周期、2.21× 更少指令。
  - `N=32→33`：`d768/M64` 的 IME compute/copy 约 1.92×，RVV 约 1.03×。
- 限制：cache 事件不可用；请求字节不是 DRAM 流量；PMU 是重复循环协议。
- 图：Figure 3、Figure 5。

### E4：输出布局归因

- 原始数据：`k3-results/phase31/layout-20260909-r1/`
- 分析：`k3-results/phase31/layout-20260909-r1-analysis/`
- 源码提交：`edb8dbbcadde1414ba4626d1dffcdc92f789bc6a`
- scan 二进制：`7e59aa63caedf0012515b85f28dc51cdd3f3ed85d885a13483ae9b80c9fea86d`
- word 二进制：`a48ab94cc5fcc9dfe5dbfeac9ebc112f69299096fce51003ca0cccfbda5aab57`
- run manifest：`d2963b4359f9da83befb0581786c63ff2b00314e0d353a955f4986b76ac96aab`
- 覆盖：30 进程、14,700 raw、12,600 measured。
- 结论：scalar 和原生 RVV 约 1×；IME 在 `d32/M64/N8192` 改善约 7%，在 `d768/M16/N8192` 改善约 1–4%。
- 限制：仅 stride 归因，未计 compacting copy-back；不支持具体 cache/DRAM 因果声称。
- 图：Figure 6。

## 3. 六张图的论文角色

1. **Figure 1 — Crossover heatmap**：回答“IME 在哪里赢/输”。
2. **Figure 2 — M-axis crossover**：说明查询复用是最清楚的一阶趋势。
3. **Figure 3 — Tile boundary**：说明总算术量不足以解释时间，N32 tile 尾部会引入离散代价。
4. **Figure 4 — Cost scopes**：区分 online、prepacked 和 lifecycle，防止把准备成本藏起来。
5. **Figure 5 — PMU mechanism**：解释小形状为何不获益、适当批量为何获益。
6. **Figure 6 — Output layout**：证明观察到的部分收益是 IME 特异的布局/回写敏感性，而不是所有实现共同受益。

## 4. 推荐论文结构

1. Introduction：异构 ISA 内部也存在数据路径选择问题；IME 并非始终优于 RVV。
2. Background：K3 A100、RVV、IME、signed INT8/IP、M/N/K 和 N32 tile。
3. Methodology：11 方法、完整生命周期、强 RVV envelope、进程为独立单位、正确性与环境门槛。
4. Crossover landscape：Figure 1、Figure 2，加五进程边界确认。
5. Mechanism：Figure 3、Figure 5，解释复用、准备、tile 和执行工作。
6. Lifecycle and layout：Figure 4、Figure 6。
7. Decision model：将明显负区、边界带、明显正区组织成选择规则；不要拟合成过度精确的硬阈值。
8. Limitations：单机、单核、合成 INT8、IP、无 cache PMU、非向量数据库端到端。
9. Related Work / Conclusion。

## 5. 补实验门槛

默认不再增加实验。只有满足以下任一条件才补：

- 审稿目标要求另一种真实数据分布，且不引入 Faiss/Paper 1 语义。
- 主文某个关键机制没有已有直接证据。
- 图表审查发现统计或环境契约缺口。
- 需要验证一个预先明确、不会扩大论文边界的选择规则。

禁止仅为了扩大样本量、提高最大加速比或追逐单个异常点而补实验。
