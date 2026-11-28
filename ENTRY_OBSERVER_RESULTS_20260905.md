# 学生论文：等价入口优化与观察器消融

2026-09-05，K3 A100 CPU8，signed INT8/IP。两轮已完成：5880条算子计时raw＋160条验证专用PMU raw，共6040条raw、5160条测量。本文不报告Faiss、召回率或异构调度收益。

本轮支持一项明确的局部改进：保持安全条件不变，用完整位掩码的集合比较替代逐位扫描，显著降低小调用的公共入口开销。它同时作用于RVV和IME，不能包装成IME指令本身变快。另一个重要发现是：低组内CV并不能排除跨进程状态造成的错误归因。

## 方法与正确性边界

2×2条件：原扫描scan／等价word-mask检查，配合逐样本sample／形状边界shape测温。固定三个形状(d,M,N)：(32,1,32)、(32,64,8192)、(768,16,8192)。保留原七种方法，每组5次预热、30次测量；第二轮反转条件顺序。每次算子调用仍毒化输出并与独立int64完整分数矩阵比较，所有正式输出正确。

word检查保留每次重新获取affinity、拒绝空集合、拒绝全部CPU_SETSIZE范围内任何域外位、当前CPU8–15检查及vlenb=128检查，不缓存或绕过安全检查。12289个掩码案例通过，包括全部256个域内子集、每个域外位单独/混合出现和随机集合。它不新增并发affinity变更安全协议，也没有注入真实系统调用失败。

两种构建均通过CTest8/8与完整scalar/RVV/IME/prepared/workspace/schedule/capability回归。构建审计确认计算库中除capability.cpp外的9个目标文件字节完全相同。CMake选项`VECTOR_IME_WORD_MASK`默认OFF，word构建显式启用；旧扫描对照保留。

shape模式每次仍读取CPU频率，但逐调用温度数组明确为空，真实形状前后温度另存，不用旧温度冒充新读数。两种模式都保留逐调用poison、校验与输出，因此shape模式也不是无观察器的连续吞吐测试。

独立PMU探针每个profile执行4096次实际validate()，检查每次返回状态；每种配置5次预热、15次测量。计数范围含validate、循环和时钟开销，覆盖用户态＋内核态，不含矩阵计算。120个正式profile的running比例全部100%，无缩放或剔除；未来不足99%的计数会保留raw但不参与未缩放比值。

## 一、入口优化的收益得到独立计时和指令证据支持

RVV配置的完整validate()在重复probe中，归一化到每次调用后约从5.199/5.204µs降至0.717/0.717µs，scan/word时间比为7.249×/7.256×。周期比为7.222×/7.233×。

每次验证的指令计数约11254降至1148，scan/word为9.805×；分支约2178降至158，比值约13.771×。这支持“逐位检查实现带来可避免的执行工作”，不是仅凭总时间猜测。

标量配置在ISA域检查前返回，作为负对照：约28–29ns/次，指令计数两版均约55.815/次，没有同量级改善。这些是4096次循环总计数/时间归一化后，再跨profile取中位数，并非单个28ns区间的独立计时。

该probe包含参数检查、新鲜affinity系统调用和循环等完整验证路径，不是纯位掩码指令延迟。重复热循环也不能与逐次观察后的单调用时间直接相减。

## 二、小算子边界改变，但首次准备仍要收费

在shape测温协议下，d32/M1/N32的预打包IME完整调用从7.000/7.000µs降至2.667/2.708µs，scan/word为 **2.625×/2.585×**，相关组未触发CV门槛。其compute/copy阶段仍约0.54–0.58µs，主要减少发生在阶段之外的入口/调用部分。

RVV-ref也从7.709/7.750µs降至3.375/3.459µs。标量为5.417→5.416µs、5.375→5.480µs，没有相近幅度的改进。因此此前“小形状标量最快”的结论受原入口实现影响，不能解释成IME硬件不擅长这一计算。

修正后，预打包IME相对最快测试RVV只有约 **1.265×/1.277×**，不能把入口优化的约2.6倍当作IME相对RVV的优势。

同一word构建中，IME生命周期仍需4.021/4.083µs，高于RVV-ref的3.375/3.459µs。也就是说，稳态IME胜出与首次使用选择RVV可以同时成立。公共入口优化不替代DB准备成本核算。

## 三、测温移出逐调用路径减少等待，也改变小调用的测量状态

最小形状原扫描版本第一轮，sample循环约30.178s，其中温度/频率读取约30.153s；shape循环约0.0434s，读取约0.0200s。这个差异是测试器运行成本，不是几百倍的内核加速。

预打包IME的sample/shape单调用时间比，小形状scan为1.125×/1.194×，word为1.617×/1.500×。观察操作即使在计时外，仍可能通过调度、缓存、唤醒或其他状态影响之后的调用；目前不能在这些解释间作确定归因。

d32/M64/N8192则约0.986–0.991×，没有同等幅度。因此不能给所有测量统一减去一个“观察器常数”。shape模式逐次温度不采集，边界温度也不能证明中途峰值安全；长负荷全矩阵仍需低干扰的周期性观测设计。

## 四、重要反例：低CV的“大形状收益”不能直接归因

d768/M16/N8192的预打包IME：

- 第一轮scan/sample约3.442ms，scan/shape约2.637ms；第二轮分别约2.600ms和3.378ms。
- word版本两轮sample约2.587ms，shape约2.637–2.643ms。
- 因而scan的sample/shape比从1.305×反转为0.770×；看似由检查优化带来的大效果，也从sample条件第一轮1.331×移到了shape条件第二轮1.278×。

这些组的CV都低于约2%，明显变化主要在compute/copy阶段，而不是几微秒的未归类入口部分。不能据此宣称word检查让大矩阵计算快了30%。

已知输入、源码和数值对象一致，仍不代表独立进程具有相同分配地址、代码/数据布局、缓存或平台资源状态。本轮没有测得这些变量的因果作用；测后`/sys/class/devfreq`只发现GPU条目，本轮没有DRAM/互连频率证据，也不能排除其他接口或状态变化。

下一步应先用相同二进制/观测模式做至少5次独立进程复测，记录可用平台状态与受控地址/stride信息，再做输出布局干预。不能只增加同一进程中的重复次数，或用窄bootstrap区间掩盖进程间差异。

## 统计口径、质量与决定

168个算子方法/条件组只有1组CV>10%：r2的小形状word/sample/ime-online。全部保留。前述大形状问题提醒我们，这个计数不意味着其余167组都能支持跨进程因果归因。

跨guard/observer条件在不同进程运行，使用独立bootstrap，各侧分别重采样2000次；不是按repetition编号强行配对。报告95%探索性区间，未做多重比较校正，区间也不覆盖未采样的进程状态总体。两轮单独报告，不合并制造更大的独立样本数。

全部边界传感器读数可用，观察到58–64°C；这些是所有已发现传感器的读数，不是单独CPU8结温。CPU8观测频率均1.8GHz。硬件PMU只用于验证专用probe；算子计时不能据此解释cache miss或DRAM带宽。

决定：后续可以显式使用已验证的word构建作为低入口成本的学生对照，同时长期保留scan消融。暂不改变旧实验配置或Faiss。大形状的额外变化保持“未解释”，优先做跨进程/输出布局控制，再扩420形状矩阵；学生论文尚未完成。

## 复现和归档

正式源码：`19ad0cbbc48fe671b69fdff5575e52731930a535`，分支`student/entry-observer-20260905`。
算子二进制SHA256：scan `390a85e5ef60aacbf541101aa7b68c991fb419433cd5c6d4996c4d2893049f40`；word `fd810a3f867d5071d831d063e7c8197aadf99f3ed00fc250915d379fd6acc813`。
验证probe：scan `ad43ce487a58fd5c1e35de3daa6d28b261cee22002d15c4f6a770441b7cb13eb`；word `7ad73540a1a5705446dc5a0d089a303f80fda949887a91fe8399d3dd136ebb22`。

完整证据`entry-observer-evidence-20260905.tgz` SHA256：
`d88c5e54f02bee90b09b28e99bf03e019667a2b398cd27c001ab7ddfe6208f1f`，本地传输后相同。内含两轮raw、两版完整验证日志及目标文件身份审计。原始stdout/进程失败信息均保留。

K3 raw位于`/mnt/data/lyd/vector-ime/results/raw/student/entry-observer-20260905-{r1,r2}`；本地根为`E:\学术论文\k3-results\phase29`，分析`entry-analysis-20260905-v1`，图`entry-figures-20260905-v1`。每个job的样本和边界哈希在run-manifest.json。

在源码目录，用新日志路径分别运行：

```bash
bash scripts/verify_entry.sh scan /mnt/data/lyd/vector-ime/logs/student-entry-NEW-scan
bash scripts/verify_entry.sh word /mnt/data/lyd/vector-ime/logs/student-entry-NEW-word
systemd-run --wait --pipe --collect --property=AllowedCPUs=8 --working-directory=/mnt/data/lyd/vector-ime/experiments/ime-kernels python3 scripts/collect_entry.py --scan /mnt/data/lyd/vector-ime/build/ime-kernels-entry-scan --word /mnt/data/lyd/vector-ime/build/ime-kernels-entry-word --round 1 --output /mnt/data/lyd/vector-ime/results/raw/student/entry-NEW-r1
```

第二轮改`--round 2`与新输出目录；每轮约5分15秒，串行执行、期间冻结源码。分析用`analyze_entry.py --runs 两个完整目录 --output 新目录`，图用`plot_entry.py 分析目录 新图目录`。分析强制两轮方向、实际条数、原始哈希和同一构建身份。

Paper1的异构域选择、planner、生产packed-view生命周期和Faiss端到端实验继续保留；本轮是学生kernel后端的验证与成本研究。
