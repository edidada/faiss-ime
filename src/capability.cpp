#include "vector_ime/kernel_api.h"
#include "a100_mask.h"

#include <sched.h>

#include <limits>

namespace vector_ime {

Status run_scalar(const Problem& problem, TimingBreakdown* timing);
Status run_rvv(const Problem& problem, TimingBreakdown* timing);
Status run_rvv_accum(const Problem&, TimingBreakdown*);
Status run_rvv_auto(const Problem&, TimingBreakdown*);
Status run_rvv_stock(const Problem&, TimingBreakdown*);
Status run_rvv_batch4(const Problem&, TimingBreakdown*);
Status run_ime(const Problem& problem, const RunConfig& config, TimingBreakdown* timing);

namespace {

bool multiply_overflows(std::size_t left, std::size_t right) {
    return right != 0 && left > std::numeric_limits<std::size_t>::max() / right;
}

std::size_t read_vlenb() {
    std::size_t value = 0;
    asm volatile(".option push\n.option arch,+v\ncsrr %0, vlenb\n.option pop"
                 : "=r"(value));
    return value;
}

bool current_thread_has_a100_ime_domain() {
    cpu_set_t allowed;
    CPU_ZERO(&allowed);
    if (sched_getaffinity(0, sizeof(allowed), &allowed) != 0 || CPU_COUNT(&allowed) == 0) {
        return false;
    }
#if VECTOR_IME_WORD_MASK
    if (!detail::mask_subset_a100_words(allowed)) return false;
#else
    for (int id = 0; id < CPU_SETSIZE; ++id) {
        if (CPU_ISSET(id, &allowed) && (id < 8 || id > 15)) {
            return false;
        }
    }
#endif
    const int cpu = sched_getcpu();
    return cpu >= 8 && cpu <= 15 && read_vlenb() == 128;
}

}  // namespace

Status validate(const Problem& problem, const RunConfig& config) {
    if (problem.queries == nullptr || problem.database == nullptr ||
        problem.scores == nullptr || problem.nq == 0 || problem.nb == 0 ||
        problem.dim == 0) {
        return Status::invalid_argument;
    }
    if (problem.query_stride < problem.dim || problem.database_stride < problem.dim ||
        problem.score_stride < problem.nb) {
        return Status::invalid_argument;
    }
    if (multiply_overflows(problem.nq, problem.query_stride) ||
        multiply_overflows(problem.nb, problem.database_stride) ||
        multiply_overflows(problem.nq, problem.score_stride)) {
        return Status::invalid_argument;
    }
    const auto max_offset = static_cast<std::size_t>(std::numeric_limits<std::ptrdiff_t>::max());
    if (problem.nq * problem.query_stride > max_offset ||
        problem.nb * problem.database_stride > max_offset ||
        problem.nq * problem.score_stride > max_offset / sizeof(std::int32_t)) {
        return Status::invalid_argument;
    }
    if (config.metric != Metric::inner_product) {
        return Status::unsupported;
    }
    constexpr std::size_t max_safe_dim =
        static_cast<std::size_t>(std::numeric_limits<std::int32_t>::max()) /
        (128U * 128U);
    if (problem.dim > max_safe_dim) {
        return Status::invalid_argument;
    }
    if (config.backend == Backend::scalar) {
        return config.pack_mode == PackMode::none ? Status::ok : Status::unsupported;
    }
    if (config.backend == Backend::rvv || config.backend == Backend::rvv_accum ||
        config.backend == Backend::rvv_auto || config.backend == Backend::rvv_stock ||
        config.backend == Backend::rvv_batch4) {
        if (config.pack_mode != PackMode::none) {
            return Status::unsupported;
        }
        return current_thread_has_a100_ime_domain() ? Status::ok : Status::unsupported;
    }
    if (config.backend == Backend::ime && problem.dim % 32 != 0) {
        return Status::invalid_argument;
    }
    if (config.backend == Backend::ime) {
        if (config.pack_mode != PackMode::online_pack) {
            return Status::unsupported;
        }
        return current_thread_has_a100_ime_domain() ? Status::ok : Status::unsupported;
    }
    return Status::unsupported;
}

Status run(const Problem& problem, const RunConfig& config, TimingBreakdown* timing) {
    if (timing == nullptr) {
        return Status::invalid_argument;
    }
    timing->pack_ns = 0;
    timing->kernel_ns = 0;
    timing->launch_sync_ns = 0;
    const Status validation = validate(problem, config);
    if (validation != Status::ok) {
        return validation;
    }
    if (config.backend == Backend::scalar) {
        return run_scalar(problem, timing);
    }
    if (config.backend == Backend::rvv) {
        return run_rvv(problem, timing);
    }
    if (config.backend == Backend::rvv_accum) return run_rvv_accum(problem,timing);
    if (config.backend == Backend::rvv_auto) return run_rvv_auto(problem,timing);
    if (config.backend == Backend::rvv_stock) return run_rvv_stock(problem,timing);
    if (config.backend == Backend::rvv_batch4) return run_rvv_batch4(problem,timing);
    return run_ime(problem, config, timing);
}

}  // namespace vector_ime
