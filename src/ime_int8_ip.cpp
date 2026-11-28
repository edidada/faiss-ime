// Query-packing layout adapted from the candidate Knowhere provider:
// Copyright (C) 2019-2026 Zilliz. All rights reserved.
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
// http://www.apache.org/licenses/LICENSE-2.0
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.
// Modifications: standalone API, explicit strides, online allocation, scratch
// score buffers and M1 tails; no Knowhere runtime or index policy is included.
#include "vector_ime/kernel_api.h"
#include "vector_ime/packing.h"
#include "vector_ime/clock.h"
#include "vector_ime/prepared.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <memory>

extern "C" void vector_ime_int8_ip_1x32_k(
    const std::int8_t* query,
    const std::int8_t* packed_base,
    std::size_t k32_blocks,
    std::int32_t* scores_32);
extern "C" void vector_ime_int8_ip_4x32_k(
    const std::int8_t* packed_queries,
    const std::int8_t* packed_base,
    std::size_t k32_blocks,
    std::int32_t* scores_4x32);

namespace vector_ime {
Status run_ime_from_packed(const Problem&, const std::int8_t*, TimingBreakdown*);
Status run_ime_from_packed_scheduled(const Problem&, const std::int8_t*, TimingBreakdown*, ImeSchedule);
namespace {

constexpr std::size_t kAlignment = 128;
constexpr std::size_t kNTile = 32;
constexpr std::size_t kKTile = 32;

struct FreeAligned {
    void operator()(std::int8_t* pointer) const {
        std::free(pointer);
    }
};

using AlignedBytes = std::unique_ptr<std::int8_t, FreeAligned>;

AlignedBytes allocate_aligned(std::size_t bytes) {
    return AlignedBytes(static_cast<std::int8_t*>(std::aligned_alloc(kAlignment, bytes)));
}

void pack_query_groups4(const Problem& problem, std::size_t m4_queries, std::int8_t* packed) {
    for (std::size_t query0 = 0; query0 < m4_queries; query0 += 4) {
        std::int8_t* packed_group = packed + query0 * problem.dim;
        for (std::size_t k0 = 0; k0 < problem.dim; k0 += kKTile) {
            for (std::size_t query = 0; query < 4; ++query) {
                std::memcpy(
                    packed_group + k0 * 4 + query * kKTile,
                    problem.queries + (query0 + query) * problem.query_stride + k0,
                    kKTile);
            }
        }
    }
}

std::uint64_t nanoseconds_since(RawClock::time_point start) {
    return static_cast<std::uint64_t>(
        std::chrono::duration_cast<std::chrono::nanoseconds>(
            RawClock::now() - start)
            .count());
}

}  // namespace

Status run_ime(const Problem& problem, const RunConfig& config, TimingBreakdown* timing) {
    if (config.pack_mode != PackMode::online_pack) {
        return Status::unsupported;
    }

    const auto pack_start = RawClock::now();
    std::size_t packed_base_bytes = 0;
    if (packed_n32_k32_size(problem.nb, problem.dim, &packed_base_bytes) != Status::ok) {
        return Status::invalid_argument;
    }
    AlignedBytes packed_base = allocate_aligned(packed_base_bytes);
    if (!packed_base) {
        return Status::execution_failed;
    }
    if (pack_database_n32_k32(
            problem.database,
            problem.nb,
            problem.dim,
            problem.database_stride,
            packed_base.get(),
            packed_base_bytes) != Status::ok) {
        return Status::invalid_argument;
    }

    const auto database_pack_ns = nanoseconds_since(pack_start);
    const auto status = run_ime_from_packed(problem, packed_base.get(), timing);
    timing->pack_ns += database_pack_ns;
    return status;
}

Status run_ime_from_packed(const Problem& problem, const std::int8_t* packed_base,
                          TimingBreakdown* timing) {
    return run_ime_from_packed_scheduled(problem,packed_base,timing,ImeSchedule::m4_tail);
}
Status run_ime_from_packed_scheduled(const Problem& problem,const std::int8_t* packed_base,
                                    TimingBreakdown* timing,ImeSchedule schedule) {
    const auto pack_start = RawClock::now();
    const std::size_t packed_query_count = schedule==ImeSchedule::m1_only ? 0 : (problem.nq/4)*4;
    const std::size_t m4_queries = schedule==ImeSchedule::m4_tail ? packed_query_count : 0;
    AlignedBytes packed_queries;
    if (packed_query_count != 0) {
        const std::size_t query_bytes = packed_query_count * problem.dim;
        packed_queries = allocate_aligned(query_bytes);
        if (!packed_queries) {
            return Status::execution_failed;
        }
        pack_query_groups4(problem, packed_query_count, packed_queries.get());
        // Keep the otherwise-unused preparation observable to the compiler.
        // This control deliberately retains allocation/packing/cache effects.
        if(schedule==ImeSchedule::m1_pack_control)
            asm volatile("" : : "r"(packed_queries.get()) : "memory");
    }
    timing->pack_ns = nanoseconds_since(pack_start);

    const auto kernel_start = RawClock::now();
    alignas(128) std::array<std::int32_t, kNTile> scores1{};
    alignas(128) std::array<std::int32_t, 4 * kNTile> scores4{};
    const std::size_t tile_count = (problem.nb + kNTile - 1) / kNTile;
    const std::size_t k32_blocks = problem.dim / kKTile;
    for (std::size_t tile = 0; tile < tile_count; ++tile) {
        const std::size_t base_begin = tile * kNTile;
        const std::size_t rows = std::min(kNTile, problem.nb - base_begin);
        const std::int8_t* packed_tile =
            packed_base + tile * kNTile * problem.dim;

        for (std::size_t query = 0; query < m4_queries; query += 4) {
            vector_ime_int8_ip_4x32_k(
                packed_queries.get() + query * problem.dim,
                packed_tile,
                k32_blocks,
                scores4.data());
            for (std::size_t lane = 0; lane < 4; ++lane) {
                std::copy_n(
                    scores4.data() + lane * kNTile,
                    rows,
                    problem.scores + (query + lane) * problem.score_stride + base_begin);
            }
        }
        for (std::size_t query = m4_queries; query < problem.nq; ++query) {
            vector_ime_int8_ip_1x32_k(
                problem.queries + query * problem.query_stride,
                packed_tile,
                k32_blocks,
                scores1.data());
            std::copy_n(
                scores1.data(),
                rows,
                problem.scores + query * problem.score_stride + base_begin);
        }
    }
    timing->kernel_ns = nanoseconds_since(kernel_start);
    timing->launch_sync_ns = 0;
    return Status::ok;
}

}  // namespace vector_ime
