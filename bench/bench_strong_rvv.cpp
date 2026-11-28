#include "vector_ime/kernel_api.h"
#include "vector_ime/prepared.h"
#include "vector_ime/clock.h"
#include "telemetry.h"
#include "environment_gate.h"
#include "guard_mode.h"
#include <sched.h>
#include <unistd.h>
#include <algorithm>
#include <array>
#include <charconv>
#include <cstdint>
#include <iostream>
#include <limits>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

using vector_ime::RawClock;
namespace {
std::uint64_t number(const char* text) {
    std::uint64_t value=0;
    const std::string s(text);
    const auto parsed=std::from_chars(s.data(),s.data()+s.size(),value);
    if(parsed.ec!=std::errc{} || parsed.ptr!=s.data()+s.size())
        throw std::runtime_error("invalid integer");
    return value;
}
std::uint64_t mix(std::uint64_t x) {
    x+=0x9e3779b97f4a7c15ULL;
    x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;
    x=(x^(x>>27))*0x94d049bb133111ebULL;
    return x^(x>>31);
}
std::uint64_t bytes_hash(const std::int8_t* data,std::size_t size) {
    std::uint64_t h=14695981039346656037ULL;
    for(std::size_t i=0;i<size;++i){h^=static_cast<std::uint8_t>(data[i]);h*=1099511628211ULL;}
    return h;
}
std::uint64_t scores_hash(const std::int32_t* data,std::size_t size) {
    std::uint64_t h=14695981039346656037ULL;
    for(std::size_t i=0;i<size;++i) for(unsigned s=0;s<32;s+=8){
        h^=(static_cast<std::uint32_t>(data[i])>>s)&255;h*=1099511628211ULL;
    }
    return h;
}
void require(vector_ime::Status status) {
    if(status!=vector_ime::Status::ok)throw std::runtime_error("kernel call failed");
}
}

int main(int argc,char** argv) {
    try {
        if(argc!=8)throw std::runtime_error("usage: bench_strong_rvv DIM NQ NB WARMUPS REPETITIONS ORDER_SEED PROCESS_REPLICATE");
        const auto d=number(argv[1]),m=number(argv[2]),n=number(argv[3]);
        const auto warmups=number(argv[4]),repetitions=number(argv[5]),seed=number(argv[6]),replica=number(argv[7]);
        if(!d || d>1536 || d%32 || !m || m>1024 || !n || n>8192 || warmups>100 ||
           !repetitions || repetitions>1000 || replica>=5 || seed!=20260907+replica*101)
            throw std::runtime_error("outside benchmark contract");
        if(std::string(kGuardMode)!="word")throw std::runtime_error("word build required");
        if(sched_getcpu()!=8)throw std::runtime_error("CPU8 required");
        const auto pid=getpid();
        bench_telemetry::Probe probe;
        auto boundary=[&](const char* kind,int rep) {
            const auto env=probe.read();
            // Flush raw environment even if a stop gate fires.
            std::cerr<<"{\"schema\":\"strong-rvv-boundary-v1\",\"kind\":\""<<kind
                <<"\",\"rep\":"<<rep<<",\"pid\":"<<pid
                <<",\"environment\":"<<bench_telemetry::json(env)<<"}"<<std::endl;
            check_environment(env);
            if(env.thermal_zones.size()!=7)throw std::runtime_error("seven sensors required");
            for(const auto& zone:env.thermal_zones)
                if(!zone.temperature_millic || *zone.temperature_millic<0 || zone.type.empty())
                    throw std::runtime_error("missing sensor data");
        };
        boundary("preflight",-static_cast<int>(warmups));
        std::vector<std::int8_t> q(m*d),db(n*d);
        for(std::size_t i=0;i<q.size();++i)q[i]=static_cast<std::int8_t>(int(mix(20260904ULL+i)>>56)-128);
        for(std::size_t i=0;i<db.size();++i)db[i]=static_cast<std::int8_t>(int(mix((20260904ULL^0xd1b54a32d192ed03ULL)+i)>>56)-128);
        std::vector<std::int32_t> gold(m*n),storage(m*n+64);
        auto* scores=storage.data()+32;
        for(std::size_t i=0;i<m;++i)for(std::size_t j=0;j<n;++j){
            std::int64_t sum=0;
            for(std::size_t k=0;k<d;++k)sum+=static_cast<std::int64_t>(q[i*d+k])*db[j*d+k];
            gold[i*n+j]=static_cast<std::int32_t>(sum);
        }
        vector_ime::PackedDatabase persistent;
        std::uint64_t prepare_reference_ns=0;
        require(vector_ime::prepare_database(db.data(),n,d,d,persistent,&prepare_reference_ns));
        const auto q_hash=bytes_hash(q.data(),q.size()),db_hash=bytes_hash(db.data(),db.size());
        const auto packed_hash=bytes_hash(persistent.data(),persistent.bytes());
        const auto expected=scores_hash(gold.data(),gold.size());
        const std::array<const char*,11> names{"scalar","rvv-ref","rvv-accum","rvv-auto","rvv-stock","rvv-batch4",
            "rvv-packed-steady","rvv-packed-lifecycle","ime-online","ime-prepacked","ime-lifecycle"};
        const std::array<vector_ime::Backend,6> native{vector_ime::Backend::scalar,vector_ime::Backend::rvv,
            vector_ime::Backend::rvv_accum,vector_ime::Backend::rvv_auto,vector_ime::Backend::rvv_stock,vector_ime::Backend::rvv_batch4};
        std::mt19937 random(static_cast<unsigned>(seed));
        constexpr auto poison=std::numeric_limits<std::int32_t>::min();
        for(int rep=-static_cast<int>(warmups);rep<static_cast<int>(repetitions);++rep){
            boundary("before",rep);
            std::array<unsigned,11> order{0,1,2,3,4,5,6,7,8,9,10};
            std::shuffle(order.begin(),order.end(),random);
            for(unsigned slot=0;slot<order.size();++slot){
                const auto method=order[slot];
                const bool lifecycle=method==7 || method==10;
                std::fill(storage.begin(),storage.end(),poison);
                const auto frequency_before=probe.read_frequency();
                const auto cpu_before=sched_getcpu();
                if(frequency_before!=1800000 || cpu_before!=8)throw std::runtime_error("pre-call CPU/frequency gate");
                vector_ime::PackedDatabase transient;
                vector_ime::TimingBreakdown timing{};
                std::uint64_t prepare_ns=0,release_ns=0;
                const auto start=RawClock::now();
                if(lifecycle){
                    const auto begin=RawClock::now();std::uint64_t inner=0;
                    require(vector_ime::prepare_database(db.data(),n,d,d,transient,&inner));
                    prepare_ns=(RawClock::now()-begin).count();
                }
                const auto call_start=RawClock::now();
                if(method==6 || method==7)
                    require(vector_ime::run_prepacked_rvv(q.data(),m,d,scores,n,lifecycle?transient:persistent,&timing));
                else if(method==9 || method==10)
                    require(vector_ime::run_prepacked(q.data(),m,d,scores,n,lifecycle?transient:persistent,&timing));
                else {
                    const vector_ime::Problem problem{q.data(),db.data(),scores,m,n,d,d,d,n};
                    require(vector_ime::run(problem,{method==8?vector_ime::Backend::ime:native[method],
                        vector_ime::Metric::inner_product,method==8?vector_ime::PackMode::online_pack:vector_ime::PackMode::none},&timing));
                }
                const auto calls_ns=(RawClock::now()-call_start).count();
                if(lifecycle){const auto begin=RawClock::now();transient.reset();release_ns=(RawClock::now()-begin).count();}
                const auto total_ns=(RawClock::now()-start).count();
                const auto cpu_after=sched_getcpu();
                const auto frequency_after=probe.read_frequency();
                const bool correct=std::equal(gold.begin(),gold.end(),scores);
                const bool guard_ok=std::all_of(storage.begin(),storage.begin()+32,[](auto x){return x==poison;}) &&
                    std::all_of(storage.end()-32,storage.end(),[](auto x){return x==poison;});
                const bool unchanged=bytes_hash(q.data(),q.size())==q_hash && bytes_hash(db.data(),db.size())==db_hash &&
                    bytes_hash(persistent.data(),persistent.bytes())==packed_hash;
                std::cout<<"{\"schema\":\"strong-rvv-v1\",\"backend\":\""<<names[method]<<"\",\"dim\":"<<d<<",\"nq\":"<<m<<",\"nb\":"<<n
                    <<",\"pid\":"<<pid<<",\"process_replicate\":"<<replica<<",\"order_seed\":"<<seed<<",\"guard_mode\":\""<<kGuardMode<<"\""
                    <<",\"warmup\":"<<(rep<0?"true":"false")<<",\"repetition\":"<<(rep<0?rep+static_cast<int>(warmups):rep)<<",\"order_slot\":"<<slot
                    <<",\"prepare_ns\":"<<prepare_ns<<",\"calls_ns\":"<<calls_ns<<",\"release_ns\":"<<release_ns<<",\"total_ns\":"<<total_ns
                    <<",\"pack_ns\":"<<timing.pack_ns<<",\"kernel_ns\":"<<timing.kernel_ns
                    <<",\"db_prepare_reference_ns\":"<<prepare_reference_ns<<",\"db_prepared_bytes\":"<<persistent.bytes()
                    <<",\"db_buffer_peak_bytes\":"<<persistent.bytes()*(lifecycle || method==8?2:1)
                    <<",\"raw_db_bytes\":"<<db.size()<<",\"query_bytes\":"<<q.size()<<",\"output_bytes\":"<<storage.size()*sizeof(std::int32_t)
                    <<",\"oracle_bytes\":"<<gold.size()*sizeof(std::int32_t)
                    <<",\"output_address_low16\":"<<(reinterpret_cast<std::uintptr_t>(scores)&65535)
                    <<",\"query_address_low16\":"<<(reinterpret_cast<std::uintptr_t>(q.data())&65535)
                    <<",\"database_address_low16\":"<<(reinterpret_cast<std::uintptr_t>(db.data())&65535)
                    <<",\"packed_address_low16\":"<<(reinterpret_cast<std::uintptr_t>(persistent.data())&65535)
                    <<",\"cpu_start\":"<<cpu_before<<",\"cpu_end\":"<<cpu_after<<",\"frequency_before\":"<<frequency_before<<",\"frequency_after\":"<<frequency_after
                    <<",\"checksum\":\""<<scores_hash(scores,m*n)<<"\",\"expected_checksum\":\""<<expected<<"\",\"query_checksum\":\""<<q_hash
                    <<"\",\"database_checksum\":\""<<db_hash<<"\",\"scores_checked\":"<<m*n<<",\"score_stride\":"<<n
                    <<",\"guard_ok\":"<<(guard_ok?"true":"false")<<",\"inputs_unchanged\":"<<(unchanged?"true":"false")
                    <<",\"status\":\""<<(correct?"ok":"mismatch")<<"\"}"<<std::endl;
                if(!correct || !guard_ok || !unchanged || cpu_after!=8 || frequency_after!=1800000)return 1;
            }
            boundary("after",rep);
        }
        return 0;
    }catch(const std::exception& error){std::cerr<<error.what()<<std::endl;return 2;}
}
