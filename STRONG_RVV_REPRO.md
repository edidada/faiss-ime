# Strong RVV pilot: native verification and collection

This experimental branch is prepared locally but has NOT been compiled or
executed on K3. No new performance measurements are included. User-confirmed
WSL -> SSH root@100.96.117.31 connectivity is working; the Codex tool approval
service currently fails with HTTP 503 before WSL executes.

## Isolated source and prerequisites

Use a fresh K3 checkout of `student/strong-rvv-20260907` from the provided
Git bundle. Source root recommended:
`/mnt/data/lyd/vector-ime/experiments/strong-rvv-20260907`.
Keep the existing `experiments/ime-kernels` checkout, pending layout work,
entry/observer builds, and raw results in place. Reconcile `git status`, current
jobs and compiler first; do not run timing concurrently with other CPU-heavy
work. Required native tools: the established Bianbu GCC/G++ 15.2 (SpaceMiT
target and IME assembly support), CMake, Ninja, Python3, systemd-run, objdump.

Run these commands from the new checkout after transfer:

```bash
bash scripts/verify_strong_rvv.sh \
  /mnt/data/lyd/vector-ime/build/strong-rvv-20260907-v1 \
  /mnt/data/lyd/vector-ime/logs/student-strong-rvv-20260907-v1
```

Both directories must be new. On failure, preserve the logs, fix the source,
freeze a new commit and use new `v2` paths. The verification runs all existing
correctness paths, 215 new shape/pattern cases, wrong-domain rejection on
CPU0, three real benchmark smoke shapes (99 raw rows), and RVV disassembly.
It creates `verification.json` only after the gates pass. Missing compiler
intrinsics or target errors are unresolved until this gate executes.

## Registered pilot

Read STRONG_RVV_PROTOCOL.md first. This is a fixed six-shape experiment, not
the 420-shape paper matrix. Fresh verification must match source and binary.

```bash
systemd-run --wait --pipe --collect --property=AllowedCPUs=8 \
  --property=LimitCORE=0 \
  --working-directory=/mnt/data/lyd/vector-ime/experiments/strong-rvv-20260907 \
  python3 scripts/collect_strong_rvv.py \
  --build /mnt/data/lyd/vector-ime/build/strong-rvv-20260907-v1 \
  --verification /mnt/data/lyd/vector-ime/logs/student-strong-rvv-20260907-v1/verification.json \
  --output /mnt/data/lyd/vector-ime/results/raw/student/strong-rvv-20260907-v1
```

Thirty child processes, each capped at 600 seconds; actual runtime remains
unbudgeted until the native smoke is observed. No wall-time completion promise.
Expected complete cohort: 11,550 raw / 9,900 measured. Failed/partial cohorts
retain stdout, stderr and failure.json and cannot be analyzed as complete.
Do not edit/rebuild source while the collector is running.

```bash
python3 scripts/analyze_strong_rvv.py \
  /mnt/data/lyd/vector-ime/results/raw/student/strong-rvv-20260907-v1 \
  /mnt/data/lyd/vector-ime/results/processed/student/strong-rvv-20260907-v1
```

Archive the source bundle, complete verification log directory, full raw run,
and processed summary together. Verify SHA256 after transfer, then rerun the
analysis locally and compare summary.json hashes. The JSON includes each
process median, CV, process spread, native RVV comparison, scalar-inclusive
comparison and lifecycle-matched packed comparison. It does not estimate a
population confidence interval from repeated calls.

## Remaining research gates

Finish the prior layout/replication experiment as its own frozen population.
The new packed RVV is a strided-load control in the IME layout; its loss does
not by itself establish ISA superiority. Pilot results decide whether another
RVV-friendly layout is necessary. Then budget the full matrix, collect PMU on
wins/boundaries/losses, evaluate A100 resource scaling, and complete student
figures/manuscript/artifact before Paper1 implementation resumes.
