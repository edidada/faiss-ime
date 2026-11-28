#include "vector_ime/kernel_api.h"
#include "vector_ime/clock.h"
namespace vector_ime {
Status run_rvv_auto(const Problem& p, TimingBreakdown* timing) {
    const auto start=RawClock::now();
    const std::int8_t* __restrict queries=p.queries;
    const std::int8_t* __restrict database=p.database;
    std::int32_t* __restrict scores=p.scores;
    for (std::size_t q=0;q<p.nq;++q) for(std::size_t n=0;n<p.nb;++n) {
        std::int32_t sum=0;
        for(std::size_t k=0;k<p.dim;++k)
            sum+=static_cast<std::int32_t>(queries[q*p.query_stride+k])*
                 static_cast<std::int32_t>(database[n*p.database_stride+k]);
        scores[q*p.score_stride+n]=sum;
    }
    timing->kernel_ns=(RawClock::now()-start).count();
    return Status::ok;
}
}
