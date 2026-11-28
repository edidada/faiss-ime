#include "vector_ime/kernel_api.h"
#include "vector_ime/prepared.h"
#include "vector_ime/clock.h"
#include "telemetry.h"
#include "environment_gate.h"
#include "guard_mode.h"
#include <sched.h>
#include <sys/resource.h>
#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <limits>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

using vector_ime::RawClock;
std::uint64_t number(const char* text) {
    std::uint64_t value=0;
    const std::string s(text);
    const auto result=std::from_chars(s.data(),s.data()+s.size(),value);
    if(result.ec!=std::errc{} || result.ptr!=s.data()+s.size()) throw std::runtime_error("invalid integer");
    return value;
}
std::uint64_t mix(std::uint64_t x) {
    x+=0x9e3779b97f4a7c15ULL;x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;
    x=(x^(x>>27))*0x94d049bb133111ebULL;return x^(x>>31);
}
std::uint64_t checksum(const std::vector<std::int32_t>& values) {
    std::uint64_t h=14695981039346656037ULL;
    for(auto v:values)for(unsigned shift=0;shift<32;shift+=8){h^=(static_cast<std::uint32_t>(v)>>shift)&255;h*=1099511628211ULL;}
    return h;
}
rusage usage() {
    rusage value{};
    if(getrusage(RUSAGE_THREAD,&value)!=0)throw std::runtime_error("getrusage failed");
    return value;
}
void require(vector_ime::Status value) {
    if(value!=vector_ime::Status::ok)throw std::runtime_error("kernel status failure");
}
int main(int argc,char** argv) {
    try {
        if(argc!=8)throw std::runtime_error("usage: bench_entry_observer DIM NQ NB WARMUPS REPETITIONS ORDER_SEED sample|shape");
        const std::string observer(argv[7]);
        if(observer!="sample" && observer!="shape")throw std::runtime_error("invalid observer");
        const auto d=number(argv[1]),m=number(argv[2]),n=number(argv[3]);
        const auto warmups=number(argv[4]),repetitions=number(argv[5]),seed=number(argv[6]);
        if(d==0 || d>1536 || d%32 || m==0 || m>1024 || n==0 || n>8192 || warmups>100 || repetitions==0 || repetitions>1000 || seed>UINT32_MAX)
            throw std::runtime_error("outside planned benchmark limits");
        if(sched_getcpu()!=8)throw std::runtime_error("CPU8 required");
        bench_telemetry::Probe probe;
        std::uint64_t observation_ns=0,full_reads=0,frequency_reads=0;
        auto observe=[&](bool full) {
            const auto start=RawClock::now();
            auto env=full?probe.read():bench_telemetry::Environment{probe.read_frequency(),{}};
            observation_ns+=(RawClock::now()-start).count();
            if(full)++full_reads;else ++frequency_reads;
            check_environment(env);return env;
        };
        observe(true);
        std::vector<std::int8_t> q(m*d),db(n*d);
        std::vector<std::int32_t> out(m*n),gold(m*n);
        for(std::size_t i=0;i<q.size();++i)q[i]=static_cast<std::int8_t>(int(mix(20260904ULL+i)>>56)-128);
        for(std::size_t i=0;i<db.size();++i)db[i]=static_cast<std::int8_t>(int(mix((20260904ULL^0xd1b54a32d192ed03ULL)+i)>>56)-128);
        const auto oracle_start=RawClock::now();
        for(std::size_t i=0;i<m;++i)for(std::size_t j=0;j<n;++j){
            std::int64_t sum=0;
            for(std::size_t k=0;k<d;++k)sum+=static_cast<std::int64_t>(q[i*d+k])*db[j*d+k];
            gold[i*n+j]=static_cast<std::int32_t>(sum);
        }
        const auto oracle_ns=(RawClock::now()-oracle_start).count();
        const auto expected_checksum=checksum(gold);
        vector_ime::PackedDatabase persistent;
        std::uint64_t prepare_reference_ns=0;
        require(vector_ime::prepare_database(db.data(),n,d,d,persistent,&prepare_reference_ns));
        const std::array<const char*,7> names{"scalar","rvv-ref","rvv-accum","rvv-auto","ime-online","ime-prepacked","ime-lifecycle"};
        const std::array<vector_ime::Backend,5> backends{vector_ime::Backend::scalar,vector_ime::Backend::rvv,vector_ime::Backend::rvv_accum,vector_ime::Backend::rvv_auto,vector_ime::Backend::ime};
        std::mt19937 rng(static_cast<unsigned>(seed));
        const auto shape_before=observe(true);
        const auto obs_before=observation_ns;
        const auto loop_start=RawClock::now();
        for(int rep=-static_cast<int>(warmups);rep<static_cast<int>(repetitions);++rep){
            std::array<unsigned,7> order{0,1,2,3,4,5,6};std::shuffle(order.begin(),order.end(),rng);
            for(unsigned slot=0;slot<order.size();++slot){
                const auto method=order[slot];
                std::fill(out.begin(),out.end(),std::numeric_limits<std::int32_t>::min());
                const auto before=observe(observer=="sample");const int cpu0=sched_getcpu();
                const auto timestamp_ns=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::system_clock::now().time_since_epoch()).count();
                vector_ime::PackedDatabase transient;
                vector_ime::TimingBreakdown timing{};
                std::uint64_t prepare_ns=0,release_ns=0;
                const auto os_before=usage();const auto start=RawClock::now();
                if(method==6){
                    const auto pstart=RawClock::now();std::uint64_t inner=0;
                    require(vector_ime::prepare_database(db.data(),n,d,d,transient,&inner));
                    prepare_ns=(RawClock::now()-pstart).count();
                }
                const auto call_start=RawClock::now();
                if(method>=5)require(vector_ime::run_prepacked(q.data(),m,d,out.data(),n,method==6?transient:persistent,&timing));
                else {
                    vector_ime::Problem problem{q.data(),db.data(),out.data(),m,n,d,d,d,n};
                    require(vector_ime::run(problem,{backends[method],vector_ime::Metric::inner_product,method==4?vector_ime::PackMode::online_pack:vector_ime::PackMode::none},&timing));
                }
                const auto calls_ns=(RawClock::now()-call_start).count();
                if(method==6){const auto rstart=RawClock::now();transient.reset();release_ns=(RawClock::now()-rstart).count();}
                const auto total_ns=(RawClock::now()-start).count();const auto os_after=usage();
                const int cpu1=sched_getcpu();const auto after=observe(observer=="sample");
                const bool correct=out==gold;
                std::cout<<"{\"schema\":\"matrix-v1\",\"backend\":\""<<names[method]<<"\",\"dim\":"<<d<<",\"nq\":"<<m<<",\"nb\":"<<n
                    <<",\"guard_mode\":\""<<kGuardMode<<"\",\"observer\":\""<<observer<<"\""
                    <<",\"timestamp_ns\":"<<timestamp_ns<<",\"warmup\":"<<(rep<0?"true":"false")<<",\"warmup_count\":"<<warmups
                    <<",\"repetition\":"<<(rep<0?rep+static_cast<int>(warmups):rep)<<",\"order_slot\":"<<slot
                    <<",\"prepare_ns\":"<<prepare_ns<<",\"calls_ns\":"<<calls_ns<<",\"release_ns\":"<<release_ns
                    <<",\"total_ns\":"<<total_ns<<",\"pack_ns\":"<<timing.pack_ns<<",\"kernel_ns\":"<<timing.kernel_ns<<",\"launch_sync_ns\":"<<timing.launch_sync_ns
                    <<",\"db_prepare_reference_ns\":"<<prepare_reference_ns<<",\"db_prepared_bytes\":"<<persistent.bytes()
                    <<",\"db_buffer_peak_bytes\":"<<persistent.bytes()*(method==4 || method==6?2:1)<<",\"oracle_ns_once\":"<<oracle_ns
                    <<",\"cpu_start\":"<<cpu0<<",\"cpu_end\":"<<cpu1<<",\"environment_before\":"<<bench_telemetry::json(before)<<",\"environment_after\":"<<bench_telemetry::json(after)
                    <<",\"minor_faults\":"<<os_after.ru_minflt-os_before.ru_minflt<<",\"major_faults\":"<<os_after.ru_majflt-os_before.ru_majflt
                    <<",\"voluntary_switches\":"<<os_after.ru_nvcsw-os_before.ru_nvcsw<<",\"involuntary_switches\":"<<os_after.ru_nivcsw-os_before.ru_nivcsw
                    <<",\"checksum\":\""<<checksum(out)<<"\",\"expected_checksum\":\""<<expected_checksum<<"\",\"scores_checked\":"<<out.size()
                    <<",\"status\":\""<<(correct?"ok":"mismatch")<<"\"}"<<std::endl;
                if(!correct || cpu0!=8 || cpu1!=8)return 1;
            }
        }
        const auto loop_wall=(RawClock::now()-loop_start).count();
        const auto loop_observation=observation_ns-obs_before;
        const auto shape_after=observe(true);
        std::cerr<<"{\"schema\":\"entry-env-v1\",\"observer\":\""<<observer<<"\",\"guard_mode\":\""<<kGuardMode
                 <<"\",\"before\":"<<bench_telemetry::json(shape_before)<<",\"after\":"<<bench_telemetry::json(shape_after)
                 <<",\"full_reads\":"<<full_reads<<",\"frequency_reads\":"<<frequency_reads
                 <<",\"loop_wall_ns\":"<<loop_wall<<",\"loop_observation_ns\":"<<loop_observation
                 <<",\"total_observation_ns\":"<<observation_ns<<"}\n";
        return 0;
    }catch(const std::exception& error){std::cerr<<error.what()<<'\n';return 2;}
}
