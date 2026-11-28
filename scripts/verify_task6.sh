#!/usr/bin/env bash
set -euo pipefail
task_root=/mnt/data/lyd/vector-ime
task_src=$task_root/experiments/ime-kernels
task_build=$task_root/build/ime-kernels-a100-task6
task_run=${1:?usage: verify_task6.sh NEW_ABSOLUTE_LOG_DIRECTORY}
case "$task_run" in "$task_root"/logs/student-task6-*) ;; *) exit 2 ;; esac
test ! -e "$task_run"
mkdir -p "$task_run"
exec > >(tee "$task_run/session.log") 2>&1
trap 'rc=$?; printf "exit_code=%s\n" "$rc" > "$task_run/exit-status.txt"' EXIT
cd "$task_src"
{
  date -Is
  uname -a
  gcc --version
  as --version
  cmake --version
  git rev-parse HEAD
  git status --porcelain
  grep Cpus_allowed_list /proc/self/status
  cat /sys/devices/system/cpu/cpu8/cpufreq/scaling_cur_freq
} > "$task_run/environment.txt"
git diff --binary > "$task_run/tracked-working.diff"
find include src probes tests scripts -type f ! -path '*/__pycache__/*' -exec sha256sum {} + > "$task_run/source-sha256.txt"
sha256sum CMakeLists.txt >> "$task_run/source-sha256.txt"
cmake -S "$task_src" -B "$task_build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=ON 2>&1 | tee "$task_run/configure.log"
cmake --build "$task_build" -j2 2>&1 | tee "$task_run/build.log"
cp "$task_build/compile_commands.json" "$task_run/compile_commands.json"
objdump -d -C "$task_build/CMakeFiles/vector_ime_kernels.dir/src/capability.cpp.o" > "$task_run/capability-objdump.txt"
if grep -Eq '\s(vset[a-z0-9]*|vle[0-9]+|vse[0-9]+|vmv|vwmul|vredsum)[.[:space:]]' "$task_run/capability-objdump.txt"; then
  echo 'ERROR: capability entry contains vector data instructions'
  exit 3
fi
objdump -d -C "$task_build/CMakeFiles/vector_ime_kernels.dir/src/scalar_reference.cpp.o" > "$task_run/scalar-objdump.txt"
if grep -Eq '\s(vset[a-z0-9]*|vle[0-9]+|vwmul|vredsum)[.[:space:]]' "$task_run/scalar-objdump.txt"; then
  echo 'ERROR: scalar object contains vector instructions'
  exit 3
fi
objdump -d -C "$task_build/CMakeFiles/vector_ime_kernels.dir/src/rvv_int8_ip.cpp.o" > "$task_run/rvv-objdump.txt"
grep -q 'vwmul' "$task_run/rvv-objdump.txt"
grep -q 'vwredsum' "$task_run/rvv-objdump.txt"
objdump -d "$task_build/CMakeFiles/vector_ime_kernels.dir/src/ime_int8_ip.S.o" > "$task_run/ime-objdump.txt"
grep -q 'smt.vmadot' "$task_run/ime-objdump.txt"
ctest --test-dir "$task_build" --output-on-failure 2>&1 | tee "$task_run/ctest-default.log"
python3 tests/test_process_guard.py 2>&1 | tee "$task_run/process-guard-tests.log"
for task_case in scalar rvv ime capability probe; do
  case "$task_case" in
    scalar) task_command=("$task_build/test_kernel_correctness") ;;
    rvv|ime) task_command=("$task_build/test_kernel_correctness" --backend "$task_case") ;;
    capability) task_command=("$task_build/test_capability" --expect-ime-supported) ;;
    probe) task_command=("$task_build/ime_vmadot_probe") ;;
  esac
  systemd-run --wait --pipe --collect --property=AllowedCPUs=8 --property=LimitCORE=0 \
    --working-directory="$task_src" python3 scripts/process_guard.py --timeout 120 \
    "${task_command[@]}" > "$task_run/a100-$task_case.json" 2> "$task_run/a100-$task_case.service.log"
  cat "$task_run/a100-$task_case.json"
done
sha256sum "$task_build/test_kernel_correctness" "$task_build/test_capability" "$task_build/ime_vmadot_probe" > "$task_run/binary-sha256.txt"
printf 'verification=pass\n'
