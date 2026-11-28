#include "vector_ime/kernel_api.h"
#include "vector_ime/clock.h"

#include <chrono>

namespace vector_ime {

Status run_scalar(const Problem& problem, TimingBreakdown* timing) {
    const auto start = RawClock::now();
    for (std::size_t q = 0; q < problem.nq; ++q) {
        for (std::size_t n = 0; n < problem.nb; ++n) {
            std::int32_t accumulator = 0;
            for (std::size_t k = 0; k < problem.dim; ++k) {
                accumulator +=
                    static_cast<std::int32_t>(
                        problem.queries[q * problem.query_stride + k]) *
                    static_cast<std::int32_t>(
                        problem.database[n * problem.database_stride + k]);
            }
            problem.scores[q * problem.score_stride + n] = accumulator;
        }
    }
    timing->kernel_ns = static_cast<std::uint64_t>(
        std::chrono::duration_cast<std::chrono::nanoseconds>(
            RawClock::now() - start)
            .count());
    return Status::ok;
}

}  // namespace vector_ime
