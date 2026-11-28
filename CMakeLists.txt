cmake_minimum_required(VERSION 3.18)
project(vector_ime_kernels LANGUAGES C CXX ASM)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
option(VECTOR_IME_WORD_MASK "Use equivalent word-level A100 affinity subset check" OFF)
set_property(SOURCE src/capability.cpp APPEND PROPERTY COMPILE_DEFINITIONS
  "VECTOR_IME_WORD_MASK=$<BOOL:${VECTOR_IME_WORD_MASK}>")

# Baseline C/C++ objects must be safe outside the A100 ISA domain. ISA-specific
# options are applied only to the implementation translation units below.
add_compile_options($<$<COMPILE_LANGUAGE:CXX>:-march=rv64gc>
                    $<$<COMPILE_LANGUAGE:CXX>:-mabi=lp64d>)

enable_testing()

add_executable(scaffold_smoke tests/test_scaffold.cpp)
add_test(NAME scaffold_smoke COMMAND scaffold_smoke)

add_library(vector_ime_kernels STATIC
  src/capability.cpp
  src/ime_int8_ip.cpp
  src/ime_int8_ip.S
  src/scalar_reference.cpp
  src/packing.cpp
  src/prepared.cpp
  src/workspace.cpp
  src/rvv_int8_ip.cpp
  src/rvv_accum.cpp
  src/rvv_auto.cpp
  src/rvv_stock.cpp
  src/rvv_batch4.cpp
  src/rvv_packed.cpp)
target_include_directories(vector_ime_kernels PUBLIC include)
set_source_files_properties(src/scalar_reference.cpp PROPERTIES
  COMPILE_OPTIONS "-fno-tree-vectorize;-fno-tree-slp-vectorize")
set_source_files_properties(src/rvv_int8_ip.cpp PROPERTIES
  COMPILE_OPTIONS "-O3;-march=rv64gcv_zvfhmin;-mabi=lp64d;-mtune=spacemit-a100")
set_source_files_properties(src/rvv_accum.cpp src/rvv_auto.cpp PROPERTIES
  COMPILE_OPTIONS "-O3;-march=rv64gcv_zvfhmin;-mabi=lp64d;-mtune=spacemit-a100")
set_source_files_properties(src/rvv_stock.cpp src/rvv_batch4.cpp src/rvv_packed.cpp PROPERTIES
  COMPILE_OPTIONS "-O3;-march=rv64gcv_zvfhmin;-mabi=lp64d;-mtune=spacemit-a100")
set_source_files_properties(src/ime_int8_ip.S PROPERTIES
  COMPILE_OPTIONS "-march=rv64gcv_zvfhmin_xsmtvdotii;-mabi=lp64d;-mtune=spacemit-a100")

add_executable(test_capability tests/test_capability.cpp)
target_link_libraries(test_capability PRIVATE vector_ime_kernels)
add_test(NAME capability COMMAND test_capability)

add_executable(test_kernel_correctness tests/test_kernel_correctness.cpp)
target_link_libraries(test_kernel_correctness PRIVATE vector_ime_kernels)
add_test(NAME kernel_correctness COMMAND test_kernel_correctness)

add_executable(test_packing tests/test_packing.cpp)
target_link_libraries(test_packing PRIVATE vector_ime_kernels)
add_test(NAME packing COMMAND test_packing)

add_executable(test_prepared tests/test_prepared.cpp)
target_link_libraries(test_prepared PRIVATE vector_ime_kernels)
add_executable(test_strong_rvv tests/test_strong_rvv.cpp)
target_link_libraries(test_strong_rvv PRIVATE vector_ime_kernels)
add_executable(test_workspace tests/test_workspace.cpp)
target_link_libraries(test_workspace PRIVATE vector_ime_kernels)
add_executable(test_schedules tests/test_schedules.cpp)
target_link_libraries(test_schedules PRIVATE vector_ime_kernels)
add_executable(test_pmu_group tests/test_pmu_group.cpp)
target_include_directories(test_pmu_group PRIVATE include bench)

find_package(Python3 REQUIRED COMPONENTS Interpreter)
add_test(NAME process_guard COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_process_guard.py)

add_executable(bench_calibration bench/bench_calibration.cpp)
target_link_libraries(bench_calibration PRIVATE vector_ime_kernels)
add_executable(bench_rq1 bench/bench_rq1.cpp)
target_link_libraries(bench_rq1 PRIVATE vector_ime_kernels)
add_executable(bench_ablation bench/bench_ablation.cpp)
target_link_libraries(bench_ablation PRIVATE vector_ime_kernels)
add_executable(bench_m1m4 bench/bench_m1m4.cpp)
target_link_libraries(bench_m1m4 PRIVATE vector_ime_kernels)
add_executable(bench_int8_ip bench/bench_int8_ip.cpp)
target_link_libraries(bench_int8_ip PRIVATE vector_ime_kernels)
add_executable(test_telemetry tests/test_telemetry.cpp)
target_include_directories(test_telemetry PRIVATE bench)
add_test(NAME telemetry COMMAND test_telemetry)
add_executable(test_environment_gate tests/test_environment_gate.cpp)
target_include_directories(test_environment_gate PRIVATE bench)
add_test(NAME environment_gate COMMAND test_environment_gate)
add_executable(test_a100_mask tests/test_a100_mask.cpp)
target_include_directories(test_a100_mask PRIVATE src)
add_test(NAME a100_mask COMMAND test_a100_mask)
add_executable(bench_entry_observer bench/bench_entry_observer.cpp)
target_link_libraries(bench_entry_observer PRIVATE vector_ime_kernels)
target_compile_definitions(bench_entry_observer PRIVATE "ENTRY_WORD_GUARD=$<BOOL:${VECTOR_IME_WORD_MASK}>")
add_executable(bench_guard bench/bench_guard.cpp)
target_link_libraries(bench_guard PRIVATE vector_ime_kernels)
target_compile_definitions(bench_guard PRIVATE "ENTRY_WORD_GUARD=$<BOOL:${VECTOR_IME_WORD_MASK}>")

add_executable(ime_vmadot_probe
  probes/test_ime_vmadot_probe.cpp
  probes/ime_vmadot_probe.S)
set_source_files_properties(probes/ime_vmadot_probe.S PROPERTIES
  COMPILE_OPTIONS "-march=rv64gcv_zvfhmin_xsmtvdotii;-mabi=lp64d;-mtune=spacemit-a100")

add_executable(bench_strong_rvv bench/bench_strong_rvv.cpp)
target_link_libraries(bench_strong_rvv PRIVATE vector_ime_kernels)
target_compile_definitions(bench_strong_rvv PRIVATE "ENTRY_WORD_GUARD=$<BOOL:${VECTOR_IME_WORD_MASK}>")
