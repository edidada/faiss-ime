#!/usr/bin/env bash
set -euo pipefail
task_root=/mnt/data/lyd/vector-ime
task_src=$task_root/experiments/ime-kernels
task_build=$task_root/build/ime-kernels-a100-task6
task_run=${1:?usage: run_calibration.sh NEW_ABSOLUTE_RUN_DIRECTORY}
case "$task_run" in "$task_root"/results/raw/student/calibration-*) ;; *) exit 2 ;; esac
test ! -e "$task_run"
cd "$task_src"
test -z "$(git status --porcelain)"
mkdir -p "$task_run"
exec > >(tee "$task_run/session.log") 2>&1
trap 'rc=$?; printf "exit_code=%s\n" "$rc" > "$task_run/exit-status.txt"' EXIT
git rev-parse HEAD > "$task_run/source-commit.txt"
date -Is > "$task_run/start-time.txt"
gcc --version > "$task_run/compiler.txt"
uname -a > "$task_run/kernel.txt"
cmake -S "$task_src" -B "$task_build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
cmake --build "$task_build" --target bench_calibration -j2
cp "$task_build/compile_commands.json" "$task_run/compile_commands.json"
sha256sum "$task_build/bench_calibration" > "$task_run/binary-sha256.txt"
systemd-run --wait --pipe --collect --property=AllowedCPUs=8 --property=LimitCORE=0 \
  --working-directory="$task_src" python3 scripts/process_guard.py --timeout 300 \
  "$task_build/bench_calibration" > "$task_run/process-result.json" 2> "$task_run/service.log"
# Extract stdout exactly as captured; preserve the full process result as well.
python3 - "$task_run" <<'PY'
import hashlib,json,pathlib,sys
root=pathlib.Path(sys.argv[1])
result=json.loads((root/'process-result.json').read_text())
assert result['status']=='ok', result
payload=result['stdout'].encode()
(root/'samples.jsonl').write_bytes(payload)
records=[json.loads(line) for line in result['stdout'].splitlines()]
assert len(records)==3780
assert all(r['correct'] and r['cpu_start']==r['cpu_end']==8 for r in records)
manifest={'schema':'student-calibration-v1','raw_samples':len(records),'measured_samples':sum(not r['warmup'] for r in records),
          'source_commit':(root/'source-commit.txt').read_text().strip(),
          'sha256_samples':hashlib.sha256(payload).hexdigest(),
          'shape_count':36,'backend_count':3,'warmups':5,'repetitions':30,
          'generator':'splitmix64 high-byte minus 128; query seed 20260904; DB seed xor 0xd1b54a32d192ed03',
          'order':'per-repetition std::shuffle(mt19937(20260905)); serial CPU8',
          'timing':'total includes validation, allocation, packing, compute, copy-back and deallocation; inner phases exclude deallocation',
          'scope':'INT8/IP kernel calibration only; prepacked, PMU, production Faiss semantics and full matrix not included'}
(root/'run-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps(manifest))
PY
