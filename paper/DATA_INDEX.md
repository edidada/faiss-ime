# 数据与证据索引

以下路径均相对于 `E:\学术论文`。

## 正式强 RVV 矩阵

- Map raw：`k3-results/phase31/strong-rvv-formal-map-20260909-r1/`
- Map analysis：`k3-results/phase31/strong-rvv-formal-map-20260909-r1-analysis/`
- Confirm raw：`k3-results/phase31/strong-rvv-formal-confirm-20260909-r1/`
- Confirm analysis：`k3-results/phase31/strong-rvv-formal-confirm-20260909-r1-analysis/`
- Map analyzer：`k3-results/phase31/analyze_formal_map.py`
- Confirm analyzer：`k3-results/phase31/analyze_formal_confirm.py`
- Figure generator：`k3-results/phase31/plot_student_paper.py`

## M1/M4、tile 与 PMU

- Evidence：`k3-results/phase29/m1m4-evidence-20260905/`
- Frozen archive：`k3-results/phase29/m1m4-evidence-20260905.tgz`
- Analysis：`k3-results/phase29/m1m4-analysis-20260905-v1/`
- Existing figures：`k3-results/phase29/m1m4-figures-20260905-v2/`
- Narrative：`k3-student-rvv-baselines/M1M4_RESULTS_20260905.md`

## 输出布局归因

- Raw：`k3-results/phase31/layout-20260909-r1/`
- Analysis：`k3-results/phase31/layout-20260909-r1-analysis/`
- Independent local recomputation：`k3-results/phase31/layout-20260909-r1-analysis-local/`
- Frozen archive：`k3-results/phase31/layout-20260909-r1-evidence.tgz`
- Archive SHA-256：`64fa458c6e501df25dcfa2909e1f5dacbefe82251953e7b332b54b231487aad9`

## 早期机制实验

- Initial correctness/calibration：`k3-results/phase29/student-evidence-20260905.tgz`
- RQ1/reuse：`k3-results/phase29/rq1-evidence-20260905.tgz`
- Allocation/rearrangement/workset：`k3-results/phase29/ablation-evidence-20260905.tgz`
- Pilot36：`k3-results/phase29/pilot36-evidence-20260905.tgz`
- Entry/observer：`k3-results/phase29/entry-observer-evidence-20260905.tgz`

## 强 RVV 历史来源

- Complete bundle：`k3-results/phase30/strong-rvv-preparation-20260907/student-strong-rvv-20260907-v1.bundle`
- Bundle SHA-256：`60accb5036042d393f152b80155764a44332e0b08e02de85f812d7c1416a3ef1`
- Historical audit：`k3-results/phase30/STRONG_RVV_LYD_PILOT_AUDIT_20260907.md`
- Current-K3 reproduction raw：`k3-results/phase31/strong-rvv-k3-20260909-r1/`
- Current-K3 analysis：`k3-results/phase31/strong-rvv-k3-20260909-r1-analysis/`

## 交接包仅索引、不复制的大型目录

原始证据合计超过 200 MB。为避免重复文件和版本漂移，本交接目录不复制上述 raw 目录；以本索引和各 manifest/hash 为准。对外传输时，应从这里列出的权威路径一次性打包，而不是从临时目录挑选文件。
