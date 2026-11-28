#!/usr/bin/env bash
set -euo pipefail
task_src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
task_build=${1:?NEW_ABSOLUTE_BUILD_DIRECTORY}
task_log=${2:?NEW_ABSOLUTE_LOG_DIRECTORY}
case "$task_build" in /mnt/data/lyd/vector-ime/build/strong-rvv-*) ;; *) exit 2 ;; esac
case "$task_log" in /mnt/data/lyd/vector-ime/logs/student-strong-rvv-*) ;; *) exit 2 ;; esac
test ! -e "$task_build"
test ! -e "$task_log"
test -z "$(git -C "$task_src" status --porcelain)"
test "$(uname -m)" = riscv64
mkdir -p "$task_log"
exec > >(tee "$task_log/session.log") 2>&1
trap 'rc=$?; printf "exit_code=%s\n" "$rc" > "$task_log/exit-status.txt"' EXIT
cd "$task_src"
date -Is
git rev-parse HEAD
gcc --version
cmake -S "$task_src" -B "$task_build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_EXPORT_COMPILE_COMMANDS=ON -DVECTOR_IME_WORD_MASK=ON
cmake --build "$task_build" -j2
python3 scripts/verify_strong_manifest.py --capture "$task_build" "$task_log"
systemd-run --wait --pipe --collect --property=AllowedCPUs=0 --property=LimitCORE=0 \
  ctest --test-dir "$task_build" --output-on-failure > "$task_log/ctest.log" 2>&1
cat "$task_log/ctest.log"
python3 -m unittest discover -s tests -p test_strong_rvv_data.py -v
python3 -m unittest discover -s tests -p test_collect_strong_rvv.py -v
python3 -m unittest discover -s tests -p test_analyze_strong_rvv.py -v
python3 -m unittest discover -s tests -p test_verify_strong_rvv.py -v
for task_case in scalar rvv rvv-accum rvv-auto ime prepared workspace schedules capability strong; do
  case "$task_case" in
    scalar) task_command=("$task_build/test_kernel_correctness") ;;
    prepared) task_command=("$task_build/test_prepared") ;;
    workspace) task_command=("$task_build/test_workspace") ;;
    schedules) task_command=("$task_build/test_schedules") ;;
    capability) task_command=("$task_build/test_capability" --expect-ime-supported) ;;
    strong) task_command=("$task_build/test_strong_rvv") ;;
    *) task_command=("$task_build/test_kernel_correctness" --backend "$task_case") ;;
  esac
  systemd-run --wait --pipe --collect --property=AllowedCPUs=8 --property=LimitCORE=0 \
    --working-directory="$task_src" python3 scripts/process_guard.py --timeout 300 \
    "${task_command[@]}" > "$task_log/$task_case.json" 2> "$task_log/$task_case.service.log"
done
systemd-run --wait --pipe --collect --property=AllowedCPUs=0 --property=LimitCORE=0 \
  --working-directory="$task_src" python3 scripts/process_guard.py --timeout 60 \
  "$task_build/test_strong_rvv" --expect-unsupported \
  > "$task_log/unsupported.json" 2> "$task_log/unsupported.service.log"
systemd-run --wait --pipe --collect --property=AllowedCPUs=8 --property=LimitCORE=0 \
  --working-directory="$task_src" python3 tests/test_strong_rvv_smoke.py "$task_build/bench_strong_rvv" \
  > "$task_log/smoke.jsonl" 2> "$task_log/smoke.service.log"
for task_object in rvv_stock rvv_batch4 rvv_packed; do
  objdump -d "$task_build/CMakeFiles/vector_ime_kernels.dir/src/$task_object.cpp.o" > "$task_log/$task_object.asm"
  if grep -Eq 'vmadot|vupack|vpack\.vv' "$task_log/$task_object.asm"; then
    echo "IME instructions unexpectedly present in RVV object"; exit 1
  fi
  grep -Eq 'vle8|vlse8|vwmul|vwmacc' "$task_log/$task_object.asm"
done
python3 scripts/verify_strong_manifest.py "$task_build" "$task_log"
echo verification=pass
