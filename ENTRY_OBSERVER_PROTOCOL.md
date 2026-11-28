# Entry-cost and observation ablation (2026-09-05)

Implements the approved Pilot36 follow-up. Student-only K3 A100 INT8/IP;
no Faiss, cross-domain planner or packed-index lifecycle changes.

## Questions and interventions frozen before results

Does the per-call full-affinity bit scan explain the small-call residual?
Does per-call temperature observation change the result relative to coarser
shape-boundary observation? Use a2x2 comparison rather than changing both at
once and attributing the result to just one factor.

Guard: scan (original) versus word-mask subset check. BOTH retain a fresh
sched_getaffinity, the original nonempty check, rejection of every permitted
CPU outside8..15, sched_getcpu and vlenb==128. No cache, unchecked entry or
change to numeric kernels. New CMake option defaultsOFF so adoption is not
assumed before evidence. Non-capability kernel object hashes must match builds.
Exhaustively test all256 in-domain subsets, every outside single bit and mixed
masks, plus deterministic random masks, without changing actual CPU affinity.

Observer: `sample` uses full frequency/temperature before and after every call
as inPilot36. `shape` retains fresh per-call frequency but samples temperature
only at the shape boundaries; each raw row explicitly declares that its thermal
arrays are empty/uncollected, with the real boundary record retained separately.
No stale reading is labeled per-call. Poison/full-score observer remains per
call inBOTH modes, so shape mode is not a fully observer-free throughput test.
Record full-probe and frequency-only elapsed time in the boundary record.

Shapes fixed from previous questions: (d,M,N)=(32,1,32),(32,64,8192),
(768,16,8192). Seven existing methods,5warmups/30measured, unchanged inputs,
full independent int64 oracle and constant output poisoning. Each process runs
all methods together. Two independent rounds reverse condition execution order;
all conditions use same input and method-order seed20260904. Source frozen for
all runs. Expected timing raw:3*7*35*2guards*2observers*2rounds=5880,5040measured.

Separate PMU probe: full `validate()` with scalar versusRVV configuration,
4096calls/profile,5warmup+15measured profiles,2guards*2rounds.160raw/120measured.
No kernel output is claimed in this validation-only probe; verify every status.
Scope cycles/instructions/branches/branch-misses to the repeated validation loop
and clock overhead; user+kernel, not the full process. Retain running fractions;
unscaled count comparisons exclude profiles below99%. No cache counters invented.

Total expected6040raw/5160measured. Smoke and correctness are separate. Keep
CPU8 and observed1.8GHz; stop on observed>=85C or frequency mismatch and retain
full triggering environment.85C is a protocol guard, not hardware rating.
Shape-only observation cannot guarantee within-shape thermal peaks; disclose it.

## Interpretation and gates

Report complete call/lifecycle costs separately from compute/copy phase and
validation-only timings. Scalar is a negative control for the guard intervention
because its validation exits before the A100 domain check. Choose strongest
tested baseline honestly, retaining RVV-only and scalar results.

Guard/observer factors run in distinct processes: use independent bootstrap for
cross-condition ratios, not artificial pairing by repetition index. Within one
process paired method comparisons remain possible. Keep per-round results,
all losses, CV>10% and environmental/multiplexing flags. Interactions are
descriptive; no universal hardware speedup or cache causality claim.

If equivalence or correctness fails, no optimized result is accepted. If word
check helps, it remains a backend entry-cost optimization shared by RVV/IME,
not a new IME instruction algorithm. Output-stride/writeback ablations and the
budgeted420shape matrix remain subsequent tasks.

## Checklist

- [x] Mask equivalence and dual-build full regression.
- [x] Explicit observer scopes, real smoke and data contract tests.
- [x] Independent review and frozen runtime version.
- [x] Two rounds plus scoped validation PMU, complete raw coverage.
- [x] Analysis, figures, report and verified dual backup.
