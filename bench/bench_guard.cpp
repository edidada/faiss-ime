#include "vector_ime/kernel_api.h"
#include "vector_ime/clock.h"
#include "guard_mode.h"
#include "pmu_group.h"
#include "telemetry.h"
#include "environment_gate.h"
#include <sched.h>
#include <array>
#include <algorithm>
#include <iostream>
#include <random>

int main() {
    try {
        if(sched_getcpu()!=8)throw std::runtime_error("CPU8 required");
        bench_telemetry::Probe probe;
        PmuGroup pmu;
        std::array<std::int8_t,32> q{};std::array<std::int8_t,1024> db{};
        std::array<std::int32_t,32> out{};
        vector_ime::Problem p{q.data(),db.data(),out.data(),1,32,32,32,32,32};
        std::mt19937 rng(20260904);
        for(int rep=-5;rep<15;++rep){
            std::array<unsigned,2> order{0,1};std::shuffle(order.begin(),order.end(),rng);
            for(unsigned slot=0;slot<2;++slot){
                const auto method=order[slot];const auto env0=probe.read();check_environment(env0);
                const int cpu0=sched_getcpu();unsigned accepted=0;PmuValues counts{};
                const vector_ime::RunConfig config{method?vector_ime::Backend::rvv:vector_ime::Backend::scalar,vector_ime::Metric::inner_product,vector_ime::PackMode::none};
                if(rep>=0)pmu.start();
                const auto start=vector_ime::RawClock::now();
                for(unsigned i=0;i<4096;++i)accepted+=vector_ime::validate(p,config)==vector_ime::Status::ok;
                const auto total=(vector_ime::RawClock::now()-start).count();
                if(rep>=0)counts=pmu.stop();
                const int cpu1=sched_getcpu();const auto env1=probe.read();check_environment(env1);
                std::cout<<"{\"schema\":\"guard-v1\",\"guard_mode\":\""<<kGuardMode<<"\",\"method\":\""<<(method?"rvv-validate":"scalar-validate")
                    <<"\",\"warmup\":"<<(rep<0?"true":"false")<<",\"repetition\":"<<(rep<0?rep+5:rep)<<",\"order_slot\":"<<slot
                    <<",\"loops\":4096,\"status_ok\":"<<accepted<<",\"total_ns\":"<<total<<",\"cpu_start\":"<<cpu0<<",\"cpu_end\":"<<cpu1
                    <<",\"enabled_ns\":"<<counts.enabled<<",\"running_ns\":"<<counts.running<<",\"cycles\":"<<counts.cycles
                    <<",\"instructions\":"<<counts.instructions<<",\"branches\":"<<counts.branches<<",\"branch_misses\":"<<counts.branch_misses
                    <<",\"environment_before\":"<<bench_telemetry::json(env0)<<",\"environment_after\":"<<bench_telemetry::json(env1)<<"}\n";
                if(accepted!=4096 || cpu0!=8 || cpu1!=8)return 1;
            }
        }
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
