#pragma once

#include <cstddef>
#include <cstdint>

namespace vector_ime {

enum class Backend { scalar, rvv, ime, rvv_accum, rvv_auto, rvv_stock, rvv_batch4 };
enum class Metric { inner_product, l2 };
enum class Status { ok, invalid_argument, unsupported, execution_failed };
enum class PackMode { none, online_pack, prepacked };

struct Problem {
    const std::int8_t* queries;
    const std::int8_t* database;
    std::int32_t* scores;
    std::size_t nq;
    std::size_t nb;
    std::size_t dim;
    std::size_t query_stride;
    std::size_t database_stride;
    std::size_t score_stride;
};

struct RunConfig {
    Backend backend;
    Metric metric;
    PackMode pack_mode;
};

struct TimingBreakdown {
    std::uint64_t pack_ns;
    std::uint64_t kernel_ns;
    std::uint64_t launch_sync_ns;
};

// Callers provide disjoint buffers covering the declared strides and keep the
// executing thread's affinity restricted to A100 for the complete RVV/IME call.
// validate() checks parameters/domain; it does not execute an instruction probe.
// SIGILL is handled at the test-process boundary, not recovered inside run().
Status validate(const Problem& problem, const RunConfig& config);
Status run(const Problem& problem, const RunConfig& config, TimingBreakdown* timing);

}  // namespace vector_ime
