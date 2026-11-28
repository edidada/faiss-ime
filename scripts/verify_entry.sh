#!/usr/bin/env bash
set -euo pipefail
task_root=/mnt/data/lyd/vector-ime
task_src=$task_root/experiments/ime-kernels
task_variant=${1:?scan_or_word}
case "$task_variant" in scan) task_word=OFF ;; word) task_word=ON ;; *) exit 2 ;; esac
task_build=$task_root/build/ime-kernels-entry-$task_variant
task_run=${2:?NEW_LOG_DIRECTORY}
case "$task_run" in "$task_root"/logs/student-entry-*) ;; *) exit 2 ;; esac
test ! -e "$task_run"
mkdir -p "$task_run"
exec > >(tee "$task_run/session.log") 2>&1
trap 'rc=$?; printf "exit_code=%s\n" "$rc" > "$task_run/exit-status.txt"' EXIT
cd "$task_src"
{
 date -Is
 uname -a
 gcc --version
 git rev-parse HEAD
 git status --porcelain
 grep Cpus_allowed_list /proc/self/status
} > "$task_run/environment.txt"
git diff --binary > "$task_run/tracked.diff"
find include src bench tests scripts -type f ! -path '*/__pycache__/*' -exec sha256sum {} + > "$task_run/source-hashes.txt"
cmake -S "$task_src" -B "$task_build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=ON -DVECTOR_IME_WORD_MASK="$task_word"
cmake --build "$task_build" -j2
cp "$task_build/compile_commands.json" "$task_run/compile_commands.json"
for task_object in scalar_reference capability rvv_int8_ip rvv_accum rvv_auto; do
 objdump -d -C "$task_build/CMakeFiles/vector_ime_kernels.dir/src/$task_object.cpp.o" > "$task_run/$task_object.disassembly.txt"
 case "$task_object" in
  scalar_reference|capability)
   if grep -Eq '\s(vset[a-z0-9]*|vle[0-9]+|vse[0-9]+|vmv|vwmul|vredsum)[.[:space:]]' "$task_run/$task_object.disassembly.txt"; then exit 3; fi ;;
  *) grep -q 'vwmul' "$task_run/$task_object.disassembly.txt" ;;
 esac
done
ctest --test-dir "$task_build" --output-on-failure
for task_case in scalar rvv rvv-accum rvv-auto ime prepared workspace schedules capability; do
 case "$task_case" in
  scalar) task_command=("$task_build/test_kernel_correctness") ;;
  workspace) task_command=("$task_build/test_workspace") ;;
  schedules) task_command=("$task_build/test_schedules") ;;
  prepared) task_command=("$task_build/test_prepared") ;;
  capability) task_command=("$task_build/test_capability" --expect-ime-supported) ;;
  *) task_command=("$task_build/test_kernel_correctness" --backend "$task_case") ;;
 esac
 systemd-run --wait --pipe --collect --property=AllowedCPUs=8 --property=LimitCORE=0 \
  --working-directory="$task_src" python3 scripts/process_guard.py --timeout 180 \
  "${task_command[@]}" > "$task_run/$task_case.json" 2> "$task_run/$task_case.service.log"
 cat "$task_run/$task_case.json"
done
systemd-run --wait --pipe --collect --property=AllowedCPUs=8 --working-directory="$task_src" \
 python3 tests/test_entry_smoke.py "$task_build/bench_entry_observer" "$task_variant" > "$task_run/benchmark-smoke.json" 2> "$task_run/benchmark-smoke.service.log"
cat "$task_run/benchmark-smoke.json"
sha256sum "$task_build/bench_entry_observer" "$task_build/test_prepared" "$task_build/test_kernel_correctness" > "$task_run/binary-hashes.txt"
python3 tests/test_result_schema.py
python3 tests/test_entry_contract.py
systemd-run --wait --pipe --collect --property=AllowedCPUs=8 "$task_build/test_pmu_group" > "$task_run/pmu-interval-test.jsonl" 2> "$task_run/pmu-interval-test.service.log"
cat "$task_run/pmu-interval-test.jsonl"
objdump -d -C "$task_build/CMakeFiles/vector_ime_kernels.dir/src/ime_int8_ip.cpp.o" > "$task_run/schedule-control-disassembly.txt"
echo verification=pass
