#include "vector_ime/kernel_api.h"
#include "vector_ime/clock.h"
#include <riscv_vector.h>

namespace vector_ime {
Status run_rvv_accum(const Problem& p, TimingBreakdown* timing) {
    const auto start=RawClock::now();
    const std::size_t vlmax=__riscv_vsetvlmax_e8m1();
    for (std::size_t q=0;q<p.nq;++q) for(std::size_t n=0;n<p.nb;++n) {
        vint32m4_t accum=__riscv_vmv_v_x_i32m4(0,vlmax);
        std::size_t k=0;
        while(k<p.dim) {
            const std::size_t vl=__riscv_vsetvl_e8m1(p.dim-k);
            const auto a=__riscv_vle8_v_i8m1(p.queries+q*p.query_stride+k,vl);
            const auto b=__riscv_vle8_v_i8m1(p.database+n*p.database_stride+k,vl);
            const auto product=__riscv_vwmul_vv_i16m2(a,b,vl);
            // Tail-undisturbed retains sums in inactive lanes on the last chunk.
            accum=__riscv_vwadd_wv_i32m4_tu(accum,accum,product,vl);
            k+=vl;
        }
        const auto zero=__riscv_vmv_v_x_i32m1(0,1);
        const auto sum=__riscv_vredsum_vs_i32m4_i32m1(accum,zero,vlmax);
        p.scores[q*p.score_stride+n]=__riscv_vmv_x_s_i32m1_i32(sum);
    }
    timing->kernel_ns=(RawClock::now()-start).count();
    return Status::ok;
}
}
