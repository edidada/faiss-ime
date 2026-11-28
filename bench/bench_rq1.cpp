#include "vector_ime/kernel_api.h"
#include "vector_ime/prepared.h"
#include "vector_ime/clock.h"
#include <sched.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

using vector_ime::RawClock;
struct Shape { std::size_t d,m,n; };
std::uint64_t mix(std::uint64_t x) {
    x+=0x9e3779b97f4a7c15ULL; x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;
    x=(x^(x>>27))*0x94d049bb133111ebULL; return x^(x>>31);
}
long frequency() { std::ifstream f("/sys/devices/system/cpu/cpu8/cpufreq/scaling_cur_freq");long v=-1;f>>v;return v; }
std::uint64_t checksum(const std::vector<std::int32_t>& values,std::size_t count) {
    std::uint64_t h=14695981039346656037ULL;
    for(std::size_t i=0;i<count;++i) for(unsigned shift=0;shift<32;shift+=8) {
        h^=(static_cast<std::uint32_t>(values[i])>>shift)&255;h*=1099511628211ULL;
    }
    return h;
}
int main(int argc,char**argv) {
    try {
        const std::string mode=argc==2?argv[1]:"--slice";
        if(mode!="--smoke" && mode!="--slice" && mode!="--reuse" && mode!="--reuse-zoom") throw std::runtime_error("usage: bench_rq1 --smoke|--slice|--reuse|--reuse-zoom");
        if(sched_getcpu()!=8) throw std::runtime_error("CPU8 required");
        std::vector<Shape> shapes;
        if(mode=="--smoke") shapes.push_back({32,4,33});
        else if(mode=="--reuse") shapes={{768,1,512},{128,64,512},{128,4,33}};
        else if(mode=="--reuse-zoom") shapes={{768,1,512}};
        else {
            for(auto d:{128U,768U}) for(auto m:{1U,4U,16U,64U}) for(auto n:{32U,512U}) shapes.push_back({d,m,n});
            shapes.push_back({128,4,33});
        }
        const std::vector<unsigned> reuses=mode=="--reuse-zoom"?std::vector<unsigned>{1,2,3,4,8,16,32}:
            mode=="--reuse"?std::vector<unsigned>{1,2,4,8,16,32}:std::vector<unsigned>{1};
        const unsigned max_reuse=reuses.back();
        const int warmups=mode=="--smoke"?1:5,repetitions=mode=="--smoke"?2:30;
        const std::array<const char*,6> names{"scalar","rvv-ref","rvv-accum","rvv-auto","ime-online","ime-prepacked"};
        const std::array<vector_ime::Backend,5> backends{vector_ime::Backend::scalar,vector_ime::Backend::rvv,
            vector_ime::Backend::rvv_accum,vector_ime::Backend::rvv_auto,vector_ime::Backend::ime};
        std::mt19937 generator(20260905);
        for(const auto shape:shapes) {
            const auto d=shape.d,m=shape.m,n=shape.n;
            std::vector<std::int8_t> queries(max_reuse*m*d),database(n*d);
            for(std::size_t i=0;i<database.size();++i) database[i]=static_cast<std::int8_t>(static_cast<int>(mix((20260904ULL^0xd1b54a32d192ed03ULL)+i)>>56)-128);
            for(std::size_t r=0;r<max_reuse;++r) for(std::size_t i=0;i<m*d;++i)
                queries[r*m*d+i]=static_cast<std::int8_t>(static_cast<int>(mix(20260904ULL+r*0x9e3779b97f4a7c15ULL+i)>>56)-128);
            std::vector<std::int32_t> expected(max_reuse*m*n),out(max_reuse*m*n);
            for(std::size_t r=0;r<max_reuse;++r) for(std::size_t q=0;q<m;++q) for(std::size_t b=0;b<n;++b) {
                std::int64_t sum=0;
                for(std::size_t k=0;k<d;++k) sum+=static_cast<std::int64_t>(queries[(r*m+q)*d+k])*database[b*d+k];
                expected[(r*m+q)*n+b]=static_cast<std::int32_t>(sum);
            }
            for(auto reuse:reuses) for(int repetition=-warmups;repetition<repetitions;++repetition) {
                std::array<unsigned,6> order{0,1,2,3,4,5};std::shuffle(order.begin(),order.end(),generator);
                for(unsigned slot=0;slot<order.size();++slot) {
                    const auto backend=order[slot];
                    // Identical preconditioning outside timing for all backends.
                    // A skipped/partial store cannot inherit another backend's result.
                    for(std::size_t i=0;i<reuse*m*n;++i) out[i]=~expected[i];
                    vector_ime::PackedDatabase packed;
                    std::uint64_t prepare_inner=0,prepare_outer=0,release_ns=0,pack_sum=0,kernel_sum=0;
                    std::size_t prepared_bytes=0;
                    const auto freq_before=frequency();const int cpu_before=sched_getcpu();
                    const auto episode_start=RawClock::now();
                    if(backend==5) {
                        const auto prep_start=RawClock::now();
                        if(vector_ime::prepare_database(database.data(),n,d,d,packed,&prepare_inner)!=vector_ime::Status::ok)
                            throw std::runtime_error("prepare failed");
                        prepare_outer=(RawClock::now()-prep_start).count();prepared_bytes=packed.bytes();
                    }
                    const auto calls_start=RawClock::now();
                    for(std::size_t r=0;r<reuse;++r) {
                        vector_ime::TimingBreakdown timing{};vector_ime::Status status;
                        if(backend==5) status=vector_ime::run_prepacked(queries.data()+r*m*d,m,d,out.data()+r*m*n,n,packed,&timing);
                        else {
                            vector_ime::Problem p{queries.data()+r*m*d,database.data(),out.data()+r*m*n,m,n,d,d,d,n};
                            status=vector_ime::run(p,{backends[backend],vector_ime::Metric::inner_product,
                                backend==4?vector_ime::PackMode::online_pack:vector_ime::PackMode::none},&timing);
                        }
                        if(status!=vector_ime::Status::ok) throw std::runtime_error("kernel failed");
                        pack_sum+=timing.pack_ns;kernel_sum+=timing.kernel_ns;
                    }
                    const auto calls_ns=(RawClock::now()-calls_start).count();
                    if(backend==5) {const auto release_start=RawClock::now();packed.reset();release_ns=(RawClock::now()-release_start).count();}
                    const auto episode_ns=(RawClock::now()-episode_start).count();
                    const int cpu_after=sched_getcpu();const auto freq_after=frequency();
                    const bool correct=std::equal(out.begin(),out.begin()+reuse*m*n,expected.begin());
                    std::cout << "{\"schema\":\"rq1-v1\",\"mode\":\"" << mode << "\",\"backend\":\"" << names[backend]
                      << "\",\"dim\":" << d << ",\"nq\":" << m << ",\"nb\":" << n << ",\"reuse\":" << reuse
                      << ",\"warmup\":" << (repetition<0?"true":"false") << ",\"repetition\":" << (repetition<0?repetition+warmups:repetition)
                      << ",\"order_slot\":" << slot << ",\"cpu_start\":" << cpu_before << ",\"cpu_end\":" << cpu_after
                      << ",\"frequency_before_khz\":" << freq_before << ",\"frequency_after_khz\":" << freq_after
                      << ",\"prepare_ns\":" << prepare_outer << ",\"prepare_inner_ns\":" << prepare_inner
                      << ",\"release_ns\":" << release_ns << ",\"calls_ns\":" << calls_ns << ",\"episode_ns\":" << episode_ns
                      << ",\"pack_sum_ns\":" << pack_sum << ",\"kernel_sum_ns\":" << kernel_sum
                      << ",\"prepared_bytes\":" << prepared_bytes << ",\"score_checksum\":\"" << checksum(out,reuse*m*n)
                      << "\",\"correct\":" << (correct?"true":"false") << "}\n";
                    if(!correct || cpu_before!=8 || cpu_after!=8) return 1;
                }
            }
        }
        return 0;
    } catch(const std::exception&e) {std::cerr<<e.what()<<'\n';return 2;}
}
