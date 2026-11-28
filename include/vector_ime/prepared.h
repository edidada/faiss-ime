#pragma once
#include "vector_ime/kernel_api.h"
#include <cstdlib>
#include <memory>

namespace vector_ime {
enum class ImeSchedule { m4_tail, m1_only, m1_pack_control };

// A local immutable buffer for a microbenchmark. No index ownership, caching,
// concurrent publication or policy is implemented here.
class PackedDatabase {
public:
    PackedDatabase() = default;
    PackedDatabase(PackedDatabase&&) = default;
    PackedDatabase& operator=(PackedDatabase&&) = default;
    PackedDatabase(const PackedDatabase&) = delete;
    PackedDatabase& operator=(const PackedDatabase&) = delete;
    const std::int8_t* data() const { return storage_.get(); }
    std::size_t rows() const { return rows_; }
    std::size_t dim() const { return dim_; }
    std::size_t bytes() const { return bytes_; }
    void reset() { storage_.reset(); rows_=dim_=bytes_=0; }
private:
    struct Deleter { void operator()(std::int8_t* p) const { std::free(p); } };
    std::unique_ptr<std::int8_t, Deleter> storage_;
    std::size_t rows_=0, dim_=0, bytes_=0;
    friend Status prepare_database(const std::int8_t*, std::size_t, std::size_t,
                                   std::size_t, PackedDatabase&, std::uint64_t*);
};

Status prepare_database(const std::int8_t* database, std::size_t nb, std::size_t dim,
                        std::size_t stride, PackedDatabase& output, std::uint64_t* prepare_ns);
Status run_prepacked(const std::int8_t* queries, std::size_t nq, std::size_t query_stride,
                     std::int32_t* scores, std::size_t score_stride,
                     const PackedDatabase& database, TimingBreakdown* timing);
// RVV control constrained to the same N32xK32 layout and entry domain as IME.
// This is not an independently optimized RVV packing format. Queries stay row-major.
Status run_prepacked_rvv(const std::int8_t* queries, std::size_t nq, std::size_t query_stride,
                         std::int32_t* scores, std::size_t score_stride,
                         const PackedDatabase& database, TimingBreakdown* timing);
Status run_prepacked_scheduled(const std::int8_t* queries, std::size_t nq, std::size_t query_stride,
                     std::int32_t* scores, std::size_t score_stride,
                     const PackedDatabase& database, TimingBreakdown* timing, ImeSchedule schedule);
}
