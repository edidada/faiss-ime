# RQ1: packing amortization under a strengthened RVV baseline

This is student-only A100 signed INT8/IP research. Freeze the following
protocol before inspecting new performance results.

Question: when does local database prepacking change an IME full-cost loss
into a win, and is that result preserved against stronger RVV implementations?

Controls: one CPU8 worker; identical INT8 queries/database/output; scalar,
original RVV, accumulated-reduction RVV, compiler-vectorized RVV, IME online,
IME prepacked; keep the original references. Only the local prepared buffer
is reused. No Faiss index lifecycle, cross-domain planner or system claim.

Correctness gate: full matrix, int64 oracle, padded strides, candidate/query
tails, all-min/all-max K=131040, immutable prepared buffer and repeated-query
use, shape/size rejection. Force baseline ISA on the entry and true scalar;
inspect both stronger RVV objects for vector instructions.

Measure database preparation once, every query pack/compute/copy call, buffer
release and end-to-end API time separately. Use CLOCK_MONOTONIC_RAW throughout
new timings. Report extra prepared bytes. Account for the prepare/release
cost even when the steady-state path wins.

Per-shape reference: preserve all RVV results. The lowest median among tested
RVV implementations is an offline comparison bound, not a runtime selector
or a best-possible-RVV claim. Flag instability if either compared group has
CV > 10%; preserve all records. No cherry-picking stable-looking repeats.

First collect a modest matched shape slice (5 warmups / 30 measured repeats)
with alternating backend order; fit C_pre(R) = F/R + T_steady from
measured costs, where F is the one-time database preparation plus final
release and measured fixed episode-wrapper overhead. Preparation is never
assumed free. If T_RVV <= T_steady, amortization has no finite break-even
under that model. Otherwise report the predicted integer reuse threshold.
This is a prediction until independent repeated-use episodes validate it.

The R=1 `calls_ns` includes one loop/clock boundary, while an R-call episode
uses a single boundary for its loop. Thus linear extrapolation is only an
approximation; validate and report its prediction error explicitly.

Validate selected small-query/high-packing, large-query and tail cases using
actual sequences of R calls (R=1,2,4,8,16,32), including preparation and final
release. Record prediction error and shape-specific losses. Keep results as
separate immutable runs, tied to the exact source/binary/compiler hashes.

Write an evidence ledger with: observation, competing explanations, control
experiment, outcome, scope limitation and the next discriminating test.
PMU/root-cause and full-matrix work remain separate later gates.

Adaptive follow-up after first runs (2026-09-05): the d768/M1/N512 model
predicted R=2, but observed R=2 speedup was 0.992 and R=4 was 1.512 against
the fitted compiler-RVV reference. Add a distinct `--reuse-zoom` run for this
shape with R={1,2,3,4,8,16,32}; retain the original runs. Recollect the slice
using the same new binary as zoom, so binary identity is matched. This is
an explicitly selected boundary follow-up, not an unbiased new workload set.
