#include "vector_ime/workspace.h"
#include "vector_ime/packing.h"
#include "vector_ime/clock.h"
namespace vector_ime {
Status run_ime_from_packed(const Problem&,const std::int8_t*,TimingBreakdown*);
Status run_ime_workspace(const Problem& p,std::int8_t* workspace,std::size_t bytes,TimingBreakdown* timing) {
    if(!timing) return Status::invalid_argument;
    *timing={};
    const auto valid=validate(p,{Backend::ime,Metric::inner_product,PackMode::online_pack});
    if(valid!=Status::ok) return valid;
    std::size_t required=0;
    if(!workspace || reinterpret_cast<std::uintptr_t>(workspace)%128!=0 ||
       packed_n32_k32_size(p.nb,p.dim,&required)!=Status::ok || bytes<required)
        return Status::invalid_argument;
    const auto start=RawClock::now();
    const auto packed=pack_database_n32_k32(p.database,p.nb,p.dim,p.database_stride,workspace,bytes);
    if(packed!=Status::ok) return packed;
    const auto pack_ns=static_cast<std::uint64_t>((RawClock::now()-start).count());
    const auto result=run_ime_from_packed(p,workspace,timing);
    timing->pack_ns+=pack_ns;
    return result;
}
}
