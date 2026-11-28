#include "vector_ime/kernel_api.h"
#include "vector_ime/clock.h"

#include <riscv_vector.h>

#include <chrono>
#include <cstddef>
#include <cstdint>

namespace vector_ime {
namespace {

std::int32_t dot_product_rvv(
    const std::int8_t* query,
    const std::int8_t* database,
    std::size_t dim) {
    std::int32_t accumulator = 0;
    std::size_t offset = 0;
    while (offset < dim) {
        const std::size_t vl = __riscv_vsetvl_e8m1(dim - offset);
        const vint8m1_t query_values = __riscv_vle8_v_i8m1(query + offset, vl);
        const vint8m1_t database_values =
            __riscv_vle8_v_i8m1(database + offset, vl);
        const vint16m2_t products =
            __riscv_vwmul_vv_i16m2(query_values, database_values, vl);
        const vint32m1_t zero = __riscv_vmv_v_x_i32m1(0, 1);
        const vint32m1_t reduced =
            __riscv_vwredsum_vs_i16m2_i32m1(products, zero, vl);
        accumulator += __riscv_vmv_x_s_i32m1_i32(reduced);
        offset += vl;
    }
    return accumulator;
}

}  // namespace

Status run_rvv(const Problem& problem, TimingBreakdown* timing) {
    const auto start = RawClock::now();
    for (std::size_t q = 0; q < problem.nq; ++q) {
        const std::int8_t* query = problem.queries + q * problem.query_stride;
        for (std::size_t n = 0; n < problem.nb; ++n) {
            const std::int8_t* database =
                problem.database + n * problem.database_stride;
            problem.scores[q * problem.score_stride + n] =
                dot_product_rvv(query, database, problem.dim);
        }
    }
    timing->kernel_ns = static_cast<std::uint64_t>(
        std::chrono::duration_cast<std::chrono::nanoseconds>(
            RawClock::now() - start)
            .count());
    return Status::ok;
}

}  // namespace vector_ime
