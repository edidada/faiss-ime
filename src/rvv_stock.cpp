// Adapted from Knowhere src/simd/distances_rvv.cc, ivec_inner_product_rvv,
// commit dd3dce0f46304628e6541e4a072d977744395d3a.
// Copyright (C) 2019-2023 Zilliz. All rights reserved.
//
// Licensed under the Apache License, Version 2.0 (the "License"); you may not use
// this file except in compliance with the License. You may obtain a copy at
// http://www.apache.org/licenses/LICENSE-2.0
// Unless required by applicable law or agreed to in writing, software distributed
// under the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR
// CONDITIONS OF ANY KIND, either express or implied. See the License for the
// specific language governing permissions and limitations under the License.
// Modifications: private helper and standalone strided INT32 output/timing API;
// the upstream per-chunk widening, extension and reduction sequence is retained.
#include "vector_ime/kernel_api.h"
#include "vector_ime/clock.h"

#include <riscv_vector.h>

namespace vector_ime {
namespace {

std::int32_t ivec_inner_product_rvv(const std::int8_t* x, const std::int8_t* y,
                                    std::size_t dim) {
    std::int32_t result = 0;
    for (std::size_t k = 0; k < dim;) {
        const std::size_t vl = __riscv_vsetvl_e8m1(dim - k);
        const vint8m1_t vx = __riscv_vle8_v_i8m1(x + k, vl);
        const vint8m1_t vy = __riscv_vle8_v_i8m1(y + k, vl);
        const vint16m2_t product = __riscv_vwmul_vv_i16m2(vx, vy, vl);
        const vint32m4_t extended = __riscv_vsext_vf2_i32m4(product, vl);
        const vint32m1_t sum = __riscv_vredsum_vs_i32m4_i32m1(
            extended, __riscv_vmv_s_x_i32m1(0, 1), vl);
        result += __riscv_vmv_x_s_i32m1_i32(sum);
        k += vl;
    }
    return result;
}

}  // namespace

Status run_rvv_stock(const Problem& problem, TimingBreakdown* timing) {
    const auto start = RawClock::now();
    for (std::size_t q = 0; q < problem.nq; ++q) {
        const auto* query = problem.queries + q * problem.query_stride;
        for (std::size_t n = 0; n < problem.nb; ++n)
            problem.scores[q * problem.score_stride + n] = ivec_inner_product_rvv(
                query, problem.database + n * problem.database_stride, problem.dim);
    }
    timing->kernel_ns = static_cast<std::uint64_t>((RawClock::now() - start).count());
    return Status::ok;
}

}  // namespace vector_ime
