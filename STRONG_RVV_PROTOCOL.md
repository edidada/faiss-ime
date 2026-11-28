# Student strong-RVV experiment protocol (2026-09-07)

Status: implementation and local validation; no K3 results collected.
Parent source: f55fdda041ee87ab60dd51e9ac78a7bb82681343.

## Research contract

Question: do the signed INT8/IP full-cost IME advantages survive stronger
row-major RVV and a control consuming the same N32xK32 packed database?
Scope: K3 A100, CPU8, one thread, exact INT32 scores, dimensions divisible
by 32 and <=131071. No Faiss request or floating-point quality claim.

Keep scalar, rvv-ref, rvv-accum and rvv-auto. Add rvv-stock (Knowhere's
int32-returning ivec algorithm), rvv-batch4 (row-major four-candidate query
reuse with delayed INT32 reduction), and rvv-packed (N32xK32, vectorize
across candidates, up to four query accumulators, no horizontal reduction).
Stock provenance: Knowhere dd3dce0f46304628e6541e4a072d977744395d3a,
src/simd/distances_rvv.cc, ivec_inner_product_rvv. This is an adapted kernel
comparison; it is not a benchmark of the complete Knowhere/Faiss dispatch.
Keep attribution in the adapted file and THIRD_PARTY_NOTICES.md.

The shared-layout control is IME-layout constrained. It is not necessarily
RVV's preferred layout, nor a best-possible RVV claim. Compare with the best
tested native-layout baseline as well. Do not claim matrix instructions alone
explain residual timing differences without an additional causal ablation.

## Measurement

Independent executable, separate from all frozen legacy benchmarks. Eleven
methods: scalar, rvv-ref, rvv-accum, rvv-auto, rvv-stock, rvv-batch4,
rvv-packed-steady, rvv-packed-lifecycle, ime-online, ime-prepacked,
ime-lifecycle. No allocator/preparation costs silently excluded from lifecycle.
Same queries, raw database, expected matrix, output buffers and persistent
packed database available for all methods; count setup memory explicitly.
RVV packed uses the same PackedDatabase API and the same entry validation.
Recorded buffer bytes cover queries, raw DB, persistent/transient packed DB,
oracle and guarded output; they are not allocator overhead, total RSS or stack
usage. Low16 virtual addresses are audit metadata, not physical cache colors.
Hashing every input/packed buffer after each call is outside timing and affects
cache state for the next call. This is a matched instrumented protocol.

Registered pilot: (d,m,n) = (32,1,32), (128,4,33), (768,1,512),
(128,64,512), (32,64,8192), (768,16,8192). Five independent processes per
shape, 5 warmup blocks + 30 measured blocks, seeded randomized method order.
Expected 11550 raw / 9900 measured. Pilot output stride = n; output-stride
causal work remains in the pre-existing LAYOUT_PROTOCOL population.

Every call uses CLOCK_MONOTONIC_RAW with separate total, preparation, query
packing, compute/copy, and release times. Poison outputs and check every score
with an INT64 oracle; guard padding is checked. Hash logical inputs and output.
Thermals before/after a block, fresh frequency and CPU around each call;
CPU8, 1.8GHz and all seven readable sensors required. >=85C aborts as an
experiment policy. No continuous-saturation interpretation. Preserve failed
process stdout/stderr and partial results; never label an incomplete run valid.
Phase exception: the unchanged ime-online API reports DB allocation/packing
and query packing together in pack_ns; DB release is included in calls_ns.
Its outer prepare_ns/release_ns are zero because there is no separate outer
prepared object. Those zeros do not mean preparation/release are free.
The lifecycle methods expose separate outer preparation and release, with
query packing in pack_ns. query packing/free details inside compute helpers
are not measured as independent allocation counters.

No tuning on the formal matrix. Changes following pilot results need a new
source/binary identity and new run; retain earlier records. Statistics report
all five process medians and spreads, plus median per-process speedup versus
the fastest tested native RVV and lifecycle-matched packed RVV. Oracle minima
are offline comparison bounds, not a runtime selector. Do not pool different
guards, binaries, or legacy cohorts. Formal matrix is gated on stable pilot
and on completion of the independent-process layout investigation.
Require distinct recorded PIDs for the five replicates of a shape. A repeated
PID is an audit failure requiring a new cohort even if the OS legitimately
recycled the PID. Do not silently replace one replicate.

## Gates and implementation tasks

- [x] Recover immutable parent into an isolated local experimental branch.
- [x] Add kernel test source for exact output, extremes, strides, tails, buffer
  immutability, packed reuse, unsupported modes and all safety checks.
- [x] Add stock/batch4/packed kernel source and API integration; retain defaults.
- [x] Add separate benchmark, strict raw validator, collector and analysis.
- [x] Local Python contract tests (16 passed); Python bytecode compilation.
- [ ] RISC-V compilation: no compiler available in the current Windows process.
- [ ] Independent specification and code-quality review.
- [ ] Reconcile K3 identities and outstanding layout work before upload.
- [ ] Native K3 compile, all old/new correctness tests, disassembly and smoke.
- [ ] Freeze source/build manifests; run pilot and layout as separate cohorts.
- [ ] Audit raw coverage, independent-process variability, PMU follow-up;
  archive source/raw/analysis and regenerate summaries from the archive.
- [ ] Only then full 420-shape matrix, A100 resource tests, final student
  figures and internal manuscript. Paper1 resumes after student handoff.

## Current execution blocker

WSL enumeration in the sandbox returned Wsl/EnumerateDistros/Service/
E_ACCESSDENIED. The escalation request was rejected because automatic
approval review returned HTTP 503 (review model unavailable). This prevents
the previously configured WSL/Tailscale SSH route to K3. Local tests are not
substitutes for RISC-V execution or new hardware measurements.
