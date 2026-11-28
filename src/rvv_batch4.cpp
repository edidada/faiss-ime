#include "vector_ime/kernel_api.h"
#include "vector_ime/clock.h"

#include <riscv_vector.h>

namespace vector_ime {
namespace {

template <std::size_t Candidates>
void dot_products(const std::int8_t* query, const std::int8_t* database,
                  std::size_t dim, std::size_t database_stride, std::int32_t* scores,
                  std::size_t vlmax) {
    vint32m4_t accum0 = __riscv_vmv_v_x_i32m4(0, vlmax);
    vint32m4_t accum1 = __riscv_vmv_v_x_i32m4(0, vlmax);
    vint32m4_t accum2 = __riscv_vmv_v_x_i32m4(0, vlmax);
    vint32m4_t accum3 = __riscv_vmv_v_x_i32m4(0, vlmax);
    for (std::size_t k = 0; k < dim;) {
        const auto vl = __riscv_vsetvl_e8m1(dim - k);
        const auto query_values = __riscv_vle8_v_i8m1(query + k, vl);
        const auto values0 = __riscv_vle8_v_i8m1(database + k, vl);
        const auto product0 = __riscv_vwmul_vv_i16m2(query_values, values0, vl);
        // Products fit INT16; every partial sum is INT32. Preserve inactive lanes
        // when VL shrinks so one final full-width reduction includes every chunk.
        accum0 = __riscv_vwadd_wv_i32m4_tu(accum0, accum0, product0, vl);
        if constexpr (Candidates > 1) {
            const auto values1 = __riscv_vle8_v_i8m1(database + database_stride + k, vl);
            const auto product1 = __riscv_vwmul_vv_i16m2(query_values, values1, vl);
            accum1 = __riscv_vwadd_wv_i32m4_tu(accum1, accum1, product1, vl);
        }
        if constexpr (Candidates > 2) {
            const auto values2 = __riscv_vle8_v_i8m1(database + 2 * database_stride + k, vl);
            const auto product2 = __riscv_vwmul_vv_i16m2(query_values, values2, vl);
            accum2 = __riscv_vwadd_wv_i32m4_tu(accum2, accum2, product2, vl);
        }
        if constexpr (Candidates > 3) {
            const auto values3 = __riscv_vle8_v_i8m1(database + 3 * database_stride + k, vl);
            const auto product3 = __riscv_vwmul_vv_i16m2(query_values, values3, vl);
            accum3 = __riscv_vwadd_wv_i32m4_tu(accum3, accum3, product3, vl);
        }
        k += vl;
    }
    const auto zero = __riscv_vmv_s_x_i32m1(0, 1);
    scores[0] = __riscv_vmv_x_s_i32m1_i32(__riscv_vredsum_vs_i32m4_i32m1(accum0, zero, vlmax));
    if constexpr (Candidates > 1)
        scores[1] = __riscv_vmv_x_s_i32m1_i32(__riscv_vredsum_vs_i32m4_i32m1(accum1, zero, vlmax));
    if constexpr (Candidates > 2)
        scores[2] = __riscv_vmv_x_s_i32m1_i32(__riscv_vredsum_vs_i32m4_i32m1(accum2, zero, vlmax));
    if constexpr (Candidates > 3)
        scores[3] = __riscv_vmv_x_s_i32m1_i32(__riscv_vredsum_vs_i32m4_i32m1(accum3, zero, vlmax));
}

}  // namespace

Status run_rvv_batch4(const Problem& problem, TimingBreakdown* timing) {
    const auto start = RawClock::now();
    const auto vlmax = __riscv_vsetvlmax_e8m1();
    for (std::size_t q = 0; q < problem.nq; ++q) {
        const auto* query = problem.queries + q * problem.query_stride;
        std::size_t n = 0;
        for (; problem.nb - n >= 4; n += 4)
            dot_products<4>(query, problem.database + n * problem.database_stride, problem.dim,
                            problem.database_stride, problem.scores + q * problem.score_stride + n, vlmax);
        const auto* tail = problem.database + n * problem.database_stride;
        auto* scores = problem.scores + q * problem.score_stride + n;
        switch (problem.nb - n) {
            case 3: dot_products<3>(query, tail, problem.dim, problem.database_stride, scores, vlmax); break;
            case 2: dot_products<2>(query, tail, problem.dim, problem.database_stride, scores, vlmax); break;
            case 1: dot_products<1>(query, tail, problem.dim, problem.database_stride, scores, vlmax); break;
            default: break;
        }
    }
    timing->kernel_ns = static_cast<std::uint64_t>((RawClock::now() - start).count());
    return Status::ok;
}

}  // namespace vector_ime
