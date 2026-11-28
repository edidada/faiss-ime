#include "vector_ime/kernel_api.h"
#include "vector_ime/prepared.h"
#include "vector_ime/clock.h"
#include "pmu_group.h"
#include <sched.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <limits>
#include <memory>
#include <random>
#include <set>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>
using vector_ime::RawClock;
using Shape=std::tuple<std::size_t,std::size_t,std::size_t>;
std::uint64_t mix(std::uint64_t x){x+=0x9e3779b97f4a7c15ULL;x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;x=(x^(x>>27))*0x94d049bb133111ebULL;return x^(x>>31);}
long frequency(){std::ifstream f("/sys/devices/system/cpu/cpu8/cpufreq/scaling_cur_freq");long v=-1;f>>v;return v;}
std::uint64_t hash_scores(const std::vector<std::int32_t>&out){std::uint64_t h=14695981039346656037ULL;for(auto v:out)for(unsigned s=0;s<32;s+=8){h^=(static_cast<std::uint32_t>(v)>>s)&255;h*=1099511628211ULL;}return h;}
int main(int argc,char**argv){
 try{
  const std::string mode=argc==2?argv[1]:"--matrix";const bool profile=mode=="--pmu",smoke=mode=="--smoke";
  if(mode!="--matrix" && !profile && !smoke)throw std::runtime_error("usage: bench_m1m4 --matrix|--smoke|--pmu");
  if(sched_getcpu()!=8)throw std::runtime_error("CPU8 required");
  std::set<Shape> shape_set;
  if(smoke)shape_set.emplace(32,5,33);
  else if(profile){shape_set={{128,4,32},{128,5,33},{768,16,512}};}
  else for(auto d:{128U,768U}){
   for(auto m:{1U,3U,4U,5U,7U,8U,9U,15U,16U,17U,64U})for(auto n:{31U,32U,33U})shape_set.emplace(d,m,n);
   for(auto m:{1U,4U,16U,64U})shape_set.emplace(d,m,512);
   for(auto mn:std::array<std::pair<unsigned,unsigned>,4>{{{1,128},{4,32},{16,8},{32,4}}})shape_set.emplace(d,mn.first,mn.second);
  }
  const std::array<const char*,6> names{"rvv-ref","rvv-accum","rvv-auto","m1-only","m1-pack-control","m4-tail"};
  const std::array<vector_ime::Backend,3> rvv{vector_ime::Backend::rvv,vector_ime::Backend::rvv_accum,vector_ime::Backend::rvv_auto};
  const std::array<vector_ime::ImeSchedule,3> schedules{vector_ime::ImeSchedule::m1_only,vector_ime::ImeSchedule::m1_pack_control,vector_ime::ImeSchedule::m4_tail};
  std::mt19937 generator(20260908);
  std::unique_ptr<PmuGroup> pmu;if(profile)pmu=std::make_unique<PmuGroup>();
  for(auto [d,m,n]:shape_set){
   std::vector<std::int8_t> q(m*d),db(n*d);std::vector<std::int32_t> out(m*n),expected(m*n);
   for(std::size_t i=0;i<q.size();++i)q[i]=static_cast<std::int8_t>(int(mix(20260904ULL+i)>>56)-128);
   for(std::size_t i=0;i<db.size();++i)db[i]=static_cast<std::int8_t>(int(mix((20260904ULL^0xd1b54a32d192ed03ULL)+i)>>56)-128);
   for(std::size_t i=0;i<m;++i)for(std::size_t j=0;j<n;++j){std::int64_t sum=0;for(std::size_t k=0;k<d;++k)sum+=static_cast<std::int64_t>(q[i*d+k])*db[j*d+k];expected[i*n+j]=static_cast<std::int32_t>(sum);}
   vector_ime::PackedDatabase packed;std::uint64_t prepare_ns=0;
   if(vector_ime::prepare_database(db.data(),n,d,d,packed,&prepare_ns)!=vector_ime::Status::ok)throw std::runtime_error("prepare");
   const auto prepared_hash=hash_scores(expected);
   const int warmups=smoke?1:5,repetitions=profile?5:smoke?2:30;
   const unsigned loops=profile?(n>=512?256:2048):1;
   auto invoke=[&](unsigned method,vector_ime::TimingBreakdown*timing){
    if(method<3){vector_ime::Problem p{q.data(),db.data(),out.data(),m,n,d,d,d,n};return vector_ime::run(p,{rvv[method],vector_ime::Metric::inner_product,vector_ime::PackMode::none},timing);}
    return vector_ime::run_prepacked_scheduled(q.data(),m,d,out.data(),n,packed,timing,schedules[method-3]);
   };
   for(int rep=-warmups;rep<repetitions;++rep){
    std::array<unsigned,6> order{0,1,2,3,4,5};std::shuffle(order.begin(),order.end(),generator);
    for(unsigned slot=0;slot<order.size();++slot){
     const auto method=order[slot];std::fill(out.begin(),out.end(),std::numeric_limits<std::int32_t>::min());
     const auto freq0=frequency();const int cpu0=sched_getcpu();std::uint64_t pack_sum=0,kernel_sum=0;
     PmuValues counters{};const bool measured_pmu=profile && rep>=0;
     if(measured_pmu)pmu->start();
     const auto start=RawClock::now();
     for(unsigned iteration=0;iteration<loops;++iteration){vector_ime::TimingBreakdown t{};if(invoke(method,&t)!=vector_ime::Status::ok)throw std::runtime_error("kernel status");pack_sum+=t.pack_ns;kernel_sum+=t.kernel_ns;}
     const auto total_ns=(RawClock::now()-start).count();
     if(measured_pmu)counters=pmu->stop();
     const int cpu1=sched_getcpu();const auto freq1=frequency();const bool correct=out==expected;
     const auto q4=m/4,tail=m%4;
     const auto m4_calls=method==5?q4:0,m1_calls=method>=3?(method==5?tail:m):0;
     const std::size_t padded_n=((n+31)/32)*32;
     const std::size_t base_requested=method>=3?(m4_calls+m1_calls)*padded_n*d:0;
     std::cout<<"{\"schema\":\"m1m4-v1\",\"mode\":\""<<mode<<"\",\"method\":\""<<names[method]<<"\",\"dim\":"<<d<<",\"nq\":"<<m<<",\"nb\":"<<n
      <<",\"warmup\":"<<(rep<0?"true":"false")<<",\"repetition\":"<<(rep<0?rep+warmups:rep)<<",\"order_slot\":"<<slot<<",\"loops\":"<<loops
      <<",\"total_ns\":"<<total_ns<<",\"pack_ns\":"<<pack_sum<<",\"kernel_ns\":"<<kernel_sum
      <<",\"db_prepare_ns_once\":"<<prepare_ns<<",\"db_prepared_bytes\":"<<packed.bytes()<<",\"padded_candidates\":"<<padded_n
      <<",\"m1_calls_per_tile\":"<<m1_calls<<",\"m4_calls_per_tile\":"<<m4_calls<<",\"base_requested_bytes_estimate_per_call\":"<<base_requested
      <<",\"cpu_start\":"<<cpu0<<",\"cpu_end\":"<<cpu1<<",\"frequency_before_khz\":"<<freq0<<",\"frequency_after_khz\":"<<freq1
      <<",\"pmu_measured\":"<<(measured_pmu?"true":"false")<<",\"time_enabled_ns\":"<<counters.enabled<<",\"time_running_ns\":"<<counters.running
      <<",\"cycles_raw\":"<<counters.cycles<<",\"instructions_raw\":"<<counters.instructions<<",\"branches_raw\":"<<counters.branches<<",\"branch_misses_raw\":"<<counters.branch_misses
      <<",\"score_checksum\":\""<<hash_scores(out)<<"\",\"expected_checksum\":\""<<prepared_hash<<"\",\"correct\":"<<(correct?"true":"false")<<"}\n";
     if(!correct || cpu0!=8 || cpu1!=8)return 1;
    }
   }
  }
  return 0;
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}
}
