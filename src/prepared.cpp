#include "vector_ime/prepared.h"
#include "vector_ime/packing.h"
#include "vector_ime/clock.h"
#include <limits>
namespace vector_ime {
Status run_ime_from_packed(const Problem&, const std::int8_t*, TimingBreakdown*);
Status run_ime_from_packed_scheduled(const Problem&, const std::int8_t*, TimingBreakdown*, ImeSchedule);
Status run_rvv_from_packed(const Problem&, const std::int8_t*, TimingBreakdown*);
Status prepare_database(const std::int8_t* database, std::size_t nb, std::size_t dim,
                        std::size_t stride, PackedDatabase& output, std::uint64_t* prepare_ns) {
    if (!prepare_ns) return Status::invalid_argument;
    *prepare_ns=0;
    std::size_t bytes=0;
    const auto limit=static_cast<std::size_t>(std::numeric_limits<std::ptrdiff_t>::max());
    if (!database || stride<dim || dim>131071 || !stride || nb>limit/stride ||
        packed_n32_k32_size(nb,dim,&bytes)!=Status::ok || bytes>limit)
        return Status::invalid_argument;
    const auto start=RawClock::now();
    PackedDatabase candidate;
    candidate.storage_.reset(static_cast<std::int8_t*>(std::aligned_alloc(128,bytes)));
    if (!candidate.storage_) return Status::execution_failed;
    const auto status=pack_database_n32_k32(database,nb,dim,stride,candidate.storage_.get(),bytes);
    if (status!=Status::ok) return status;
    candidate.rows_=nb; candidate.dim_=dim; candidate.bytes_=bytes;
    output=std::move(candidate);
    *prepare_ns=static_cast<std::uint64_t>((RawClock::now()-start).count());
    return Status::ok;
}
Status run_prepacked(const std::int8_t* queries, std::size_t nq, std::size_t query_stride,
                     std::int32_t* scores, std::size_t score_stride,
                     const PackedDatabase& database, TimingBreakdown* timing) {
    return run_prepacked_scheduled(queries,nq,query_stride,scores,score_stride,database,timing,ImeSchedule::m4_tail);
}
Status run_prepacked_rvv(const std::int8_t* queries, std::size_t nq, std::size_t query_stride,
                         std::int32_t* scores, std::size_t score_stride,
                         const PackedDatabase& database, TimingBreakdown* timing) {
    if (!timing) return Status::invalid_argument;
    *timing={};
    const Problem p{queries,database.data(),scores,nq,database.rows(),database.dim(),
                    query_stride,database.dim(),score_stride};
    // Reuse the IME validation contract, including K32 and the affinity/VLEN guard.
    const auto valid=validate(p,{Backend::ime,Metric::inner_product,PackMode::online_pack});
    if (valid!=Status::ok) return valid;
    return run_rvv_from_packed(p,database.data(),timing);
}
Status run_prepacked_scheduled(const std::int8_t* queries, std::size_t nq, std::size_t query_stride,
                     std::int32_t* scores, std::size_t score_stride,
                     const PackedDatabase& database, TimingBreakdown* timing,ImeSchedule schedule) {
    if (!timing) return Status::invalid_argument;
    *timing={};
    if(schedule!=ImeSchedule::m4_tail && schedule!=ImeSchedule::m1_only && schedule!=ImeSchedule::m1_pack_control)
        return Status::invalid_argument;
    // The packed object supplies its own dimensions. No raw database pointer is
    // accepted by this API, preventing ambiguity between raw and packed layouts.
    Problem p{queries,database.data(),scores,nq,database.rows(),database.dim(),
              query_stride,database.dim(),score_stride};
    const auto valid=validate(p,{Backend::ime,Metric::inner_product,PackMode::online_pack});
    if (valid!=Status::ok) return valid;
    return run_ime_from_packed_scheduled(p,database.data(),timing,schedule);
}
}
