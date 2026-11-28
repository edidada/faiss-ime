# Student Task7/8 pilot: larger candidate sets (2026-09-05)

This implements the already-approved student-first plan, not a new Paper1
direction. Question: do the measured full-cost IME/RVV boundaries survive when
N grows to8,192, and are changes accompanied by temperature or OS interference?

## Frozen scope before data

- Shapes: d={32,128,768}, M={1,4,16,64}, N={32,512,8192}:36shapes.
- Seven methods: scalar, rvv-ref, rvv-accum, rvv-auto, ime-online,
  ime-prepacked, ime-lifecycle. Three RVV references are retained. The additional
  lifecycle method avoids inferring first-use cost by adding independent medians.
- ime-prepacked times one call against a persistent local prepared database;
  preparation is recorded once as a reference, not charged on every sample.
- ime-lifecycle times prepare + one prepared call + release within one interval.
  ime-online remains the existing online-packing API. Both charge DB preparation.
  Logical first-use is not a cold-cache experiment. All methods see the same
  allocated raw query/DB/output and persistent prepared-reference buffer.
- Input seed20260904; splitmix64 high byte minus128; DB seed xor0xd1b54a32d192ed03.
  Full independent int64 oracle once per shape; poison output INT32_MIN before
  every timed call, compare every output and checksum outside timing.
- One process per shape, all methods together; shape and paired-method order
  deterministically shuffled with seed20260904. Five warmups +30measurements.
  Each formal round retains8,820raw, of which7,560measured. Two separate rounds
  use one source/binary. Four-shape smoke uses1warmup+3measured:112raw/84measured.
- CPU8 only via explicit systemd AllowedCPUs=8, one thread, baseline rv64gc
  harness and scalar, source-specific RVV/IME settings unchanged. No governor,
  affinity policy, or Faiss changes. A dedicated research branch preserves main.

## Timing, metadata and control gates

CLOCK_MONOTONIC_RAW around total, prepare, calls and release; internal query/DB
packing and compute/copy intervals remain separately named. Complete lifecycle
uses contiguous wall interval rather than a sum of independent medians. Keep
wall timestamp, hostname, commit, compiler and flags/hash references, dtype,
metric, threads, CPU list, pack mode, checksum, exact-match status per sample.

Read all discovered thermal zones and CPU8 frequency before/after each sample,
outside timing. Keep zone names/types and null for unavailable/invalid readings.
getrusage(RUSAGE_THREAD) deltas bracket the timed region, excluding poison,
oracle, sysfs reads and output validation (clock/usage boundary costs remain).
Keep minor/major faults and voluntary/involuntary context switches. Hardware
PMU is not collected in this pilot; null must not be interpreted as zero. Cache
counter unavailability is established by the separate documented CPU8 probe.

Collector validates each shape immediately. Preserve failed process output and
partial raw evidence, then stop on correctness/domain/frequency mismatch or
observed temperature>=85C.85C is an experiment stop policy, not a hardware
specification. Expected observed frequency1.8GHz. Flag missing sensors and
shape-wide sensor spans>10C; do not silently discard drifting/failed runs.
Do not run CPU-intensive analysis or another benchmark concurrently onK3.

First run a four-shape smoke; then a single largest shape to estimate runtime
and confirm complete oracle feasibility, retaining it as a budget probe rather
than pooling it with formal results. Each shape timeout900s, preserve output.
Run two independent pilot rounds only after review and all validation gates.

## Analysis and remaining boundary

Per-shape medians,p05,p95,CV; markCV>10%. Ratios use fastest of three testedRVV
references per shape/run, not an optimal-RVV claim. Compare online/lifecycle
full cost separately from prepared steady cost. Stratify fault/switch records,
preserve all losses, and show changesN512→8192 without claiming cache causality.
Within-shape bootstrap pairs repetition blocks; descriptive95% intervals are
not multiple-comparison-adjusted or a cross-run guarantee.

Budget-probe observation before formal data: smoke112raw took14.17s but used
only0.712s CPU for the service, while the largest28raw budget run took14.94s
and12.045s CPU. Per-sample thermal sysfs observation introduces long gaps,
so this is an instrumented/reused-input protocol, not continuously saturated
steady throughput. No kernel time is corrected by subtracting those gaps.
An observer-light/continuous follow-up must be kept separate. This observation
does not by itself attribute all non-CPU time to an individual sensor driver.

This is36-shape pilot, not the registered420-shape full matrix. The observer and
fixed API/clock overhead are deliberately retained, not subtracted. Continuous
sequence/observer sensitivity, larger full matrix, A100-only competition, full
student manuscript and final artifact freeze remain subsequent work. No change
to INT8 semantics, arbitrary-dimension support, recall or system-level claims.

## Execution checklist

- [x] Strict schema/unit tests and configurable single-shape benchmark.
- [x] Telemetry fixtures, four-shape CPU8 smoke and full regression.
- [x] Independent review, clean-source freeze and largest-shape budget probe.
- [x] Two pilot rounds, coverage/hash/statistics verification.
- [x] Scientific summary, reproducible figures, source/data dual backup.
