#include "vector_ime/kernel_api.h"
#include "vector_ime/clock.h"

#include <riscv_vector.h>

#include <algorithm>

namespace vector_ime {
namespace {

constexpr std::size_t kNTile = 32;
constexpr std::size_t kKTile = 32;

template <std::size_t Queries>
void packed_query_group(const Problem& problem, const std::int8_t* packed_tile,
                        std::size_t query0, std::size_t candidate0, std::size_t rows) {
    const auto* query = problem.queries + query0 * problem.query_stride;
    for (std::size_t row = 0; row < rows;) {
        const auto vl = __riscv_vsetvl_e8mf4(rows - row);
        vint32m1_t accum0 = __riscv_vmv_v_x_i32m1(0, vl);
        vint32m1_t accum1 = __riscv_vmv_v_x_i32m1(0, vl);
        vint32m1_t accum2 = __riscv_vmv_v_x_i32m1(0, vl);
        vint32m1_t accum3 = __riscv_vmv_v_x_i32m1(0, vl);
        for (std::size_t k0 = 0; k0 < problem.dim; k0 += kKTile) {
            const auto* fragment = packed_tile + k0 * kNTile + row * kKTile;
            for (std::size_t k = 0; k < kKTile; ++k) {
                // The IME N32xK32 format places the same k of adjacent candidates
                // 32 bytes apart. Each INT32 lane is one score; no reduction is needed.
                const auto bytes = __riscv_vlse8_v_i8mf4(fragment + k, kKTile, vl);
                const auto values = __riscv_vsext_vf2_i16mf2(bytes, vl);
                accum0 = __riscv_vwmacc_vx_i32m1(accum0,
                    static_cast<std::int16_t>(query[k0 + k]), values, vl);
                if constexpr (Queries > 1)
                    accum1 = __riscv_vwmacc_vx_i32m1(accum1,
                        static_cast<std::int16_t>(query[problem.query_stride + k0 + k]), values, vl);
                if constexpr (Queries > 2)
                    accum2 = __riscv_vwmacc_vx_i32m1(accum2,
                        static_cast<std::int16_t>(query[2 * problem.query_stride + k0 + k]), values, vl);
                if constexpr (Queries > 3)
                    accum3 = __riscv_vwmacc_vx_i32m1(accum3,
                        static_cast<std::int16_t>(query[3 * problem.query_stride + k0 + k]), values, vl);
            }
        }
        auto* scores = problem.scores + query0 * problem.score_stride + candidate0 + row;
        __riscv_vse32_v_i32m1(scores, accum0, vl);
        if constexpr (Queries > 1)
            __riscv_vse32_v_i32m1(scores + problem.score_stride, accum1, vl);
        if constexpr (Queries > 2)
            __riscv_vse32_v_i32m1(scores + 2 * problem.score_stride, accum2, vl);
        if constexpr (Queries > 3)
            __riscv_vse32_v_i32m1(scores + 3 * problem.score_stride, accum3, vl);
        row += vl;
    }
}

}  // namespace

Status run_rvv_from_packed(const Problem& problem, const std::int8_t* packed,
                           TimingBreakdown* timing) {
    const auto start = RawClock::now();
    for (std::size_t n = 0; n < problem.nb; n += kNTile) {
        const auto rows = std::min(kNTile, problem.nb - n);
        const auto* tile = packed + n * problem.dim;
        std::size_t q = 0;
        for (; problem.nq - q >= 4; q += 4)
            packed_query_group<4>(problem, tile, q, n, rows);
        switch (problem.nq - q) {
            case 3: packed_query_group<3>(problem, tile, q, n, rows); break;
            case 2: packed_query_group<2>(problem, tile, q, n, rows); break;
            case 1: packed_query_group<1>(problem, tile, q, n, rows); break;
            default: break;
        }
    }
    timing->kernel_ns = static_cast<std::uint64_t>((RawClock::now() - start).count());
    return Status::ok;
}

}  // namespace vector_ime
