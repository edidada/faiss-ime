# Pilot36 reproduction and student execution notes

Scope: SpaceMiT K3 A100 CPU cores, signedINT8/IP, standalone kernel package.
This is not NVIDIA A100, an ANN index, Faiss end-to-end search, or recall data.
The student and Paper1 boundaries in README.md remain unchanged.

## Preconditions

- Use `/mnt/data/lyd/vector-ime/experiments/ime-kernels` and a clean recorded
  source commit. Do not update source during a run. Preserve prior raw paths.
- Bianbu4.0rc2 / Linux6.18.3 / GCC15.2.0-16ubuntu1bb5; exact per-file flags in
  compile_commands.json. Do not let scalar or dispatch silently auto-vectorize.
- Current shell cgroup allows CPUs0–7. A100 CPU8 must be entered through the
  explicit systemd unit below, not by assuming `taskset` alone is sufficient.
- No governor, system affinity, or temperature control changes are required.
  Current policy expects observed1.8GHz and stops at85C (experiment policy,
  not a hardware rating). Sensor unavailability is null and remains visible.
- Do not run other benchmarks, builds, or expensive analysis concurrently onK3.
  Local Windows analysis may run independently.

## Build and verify

```bash
cd /mnt/data/lyd/vector-ime/experiments/ime-kernels
bash scripts/verify_pilot36.sh /mnt/data/lyd/vector-ime/logs/student-pilot36-NEW
```

The log directory must be new. The script builds Release in
`/mnt/data/lyd/vector-ime/build/ime-kernels-pilot36`, checks scalar/dispatch
disassembly, runs ordinary CTest in the default shell context, then runs
explicit A100 kernel/capability and benchmark tests onCPU8. Do not blindly run
the whole default CTest insideCPU8: the default capability test verifies
rejection of the non-A100 context; its positive CPU8 form is invoked separately.

## Run one round

```bash
systemd-run --wait --pipe --collect --property=AllowedCPUs=8 --working-directory=/mnt/data/lyd/vector-ime/experiments/ime-kernels python3 scripts/run_matrix.py --grid pilot --binary /mnt/data/lyd/vector-ime/build/ime-kernels-pilot36/bench_int8_ip --output /mnt/data/lyd/vector-ime/results/raw/student/pilot36-NEW-r1
```

One pilot round:36shapes ×7methods ×(5warmups+30measurements)=8,820raw,
including7,560formal measurements. Repeat with a new output directory and the
same source/binary. `--grid smoke` produces112raw/84measured over4shapes;
`--grid budget` produces28raw/21measured atd768/M64/N8192. Keep both outside
formal inference. `--grid full` exists but remains gated by pilot review; its
420shapes and7methods imply102,900raw/88,200measured per round, not the older
four-method plan's50,400measured count.

The2026-09-05 preflight found roughly3.5s wall per small28record shape and
14.9s for the largest budget shape. Thermal observation is slow. Do not mistake
collector wall time for summed query latency or claim continuous saturation.
Observe progress printed after each completed shape; each shape has900s timeout.

Do not blindly start `--grid full` with the pilot timeout. The largest pilot
budget's scalar mean was about1.814s/call. Merely scaling arithmetic count to
d1536/M1024/N8192 (32times more) suggests~2,032s for35scalar calls alone.
This is only a runtime-planning extrapolation, not a measured full-shape result;
it already exceeds900s. A separate full-grid budget/protocol review must decide
chunking/timeouts and an observer-light recording scheme before full execution.
Do not silently reduce repeats, omit scalar, or relabel a timeout as a speedup.

## Reading the files

- `start-manifest.json`: immutable source, compiler, binary, seeds, grid and
  measurement contract captured before sampling.
- `d*-m*-n*-stdout.jsonl`: exact original binary stdout, before enrichment.
- `d*-m*-n*-process.json`: command outcome, fullstdout/stderr, including failures.
- `samples.jsonl`: canonical per-record measurements plus provenance/environment.
  It is flushed after each shape; do not treat a partial file as a completed run.
- `commands.jsonl`: exact per-shape arguments, in execution order.
- `quality.json`: frequency and thermal availability/span gates per shape.
- `run-manifest.json`: written only after coverage/semantic/gate checks pass;
  contains raw hashes/counts and observed runtime. A failure leaves `failure.json`
  and original output, not a fabricated successful manifest.

## Which numbers can be compared?

`ime-online.total_ns` includes its internal database allocation/packing and
release. `ime-lifecycle.total_ns` is the contiguous interval around explicit
prepare, prepared call and reset. `ime-prepacked.total_ns` times a prepared
steady call and query preparation/free, excluding one-time database preparation.
Use the complete `total_ns` values for full-cost ratios, not `calls_ns`.

`pack_ns` and `kernel_ns` are internal phases of the call. Lifecycle's separate
DB preparation is in `prepare_ns`, so `pack_ns` alone does not represent all
preparation in that method. `db_prepare_reference_ns` is one shared preparation
observation repeated as metadata, not a per-row cost to sum. Stage medians need
not sum to the median total.

HardwarePMU fields are null in this pilot. Minor faults and context switches
come from getrusage around the timed region. Zero counts do not prove absence
of cache misses, shared-unit interference, or all environmental disturbance.
No-OS-event subsets condition on observations; they are not causal experiments.

Temperature/frequency reads, poison and exact checks are outside call timing
but still change execution state. Existing M1/M4 PMU loop profiles and this
per-sample thermal protocol are separate populations. Compare their trends
with explicit caveats; do not pool individual records.

## Analyze and draw

```bash
python3 scripts/summarize_matrix.py --runs /path/to/pilot-r1 /path/to/pilot-r2 --output /path/to/NEW-analysis
python3 scripts/plot_pilot36.py /path/to/NEW-analysis /path/to/NEW-figures
```

Summary uses Python standard library and the existing paired-bootstrap helper.
The primary plot compares against the fastest of scalar and three RVV methods
per shape/run; RVV-only contrasts remain separately available in the CSV.
`call_unattributed_median_ns` takes the median of each sample's call time minus
its internal phases. It is not a measurement of pure validation overhead.
Plotting dependencies are pinned in requirements-plot.txt. Local analysis can
use the project-isolated plotting runtime; no new K3 plotting packages needed.
Keep all CV>10% and losing points. Scale extrapolationN32/512→8192 is exploratory
within this measured set, not an independently validated cache/bandwidth model.

The student handoff requires final reviewed code/data/figures/manuscript and a
full-history bundle. A pilot checkpoint is not a completed paper or permission
to publish upstream-derived code with unresolved provenance/licensing details.
