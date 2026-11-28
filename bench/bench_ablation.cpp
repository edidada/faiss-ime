#include "vector_ime/kernel_api.h"
#include "vector_ime/prepared.h"
#include "vector_ime/workspace.h"
#include "vector_ime/packing.h"
#include "vector_ime/clock.h"
#include <sched.h>
#include <sys/resource.h>
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <limits>
#include <memory>
#include <numeric>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

using vector_ime::RawClock;
struct Shape{std::size_t d,m,n;};
struct Variant{int method;bool distinct,retained;};
std::uint64_t mix(std::uint64_t x){x+=0x9e3779b97f4a7c15ULL;x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;x=(x^(x>>27))*0x94d049bb133111ebULL;return x^(x>>31);}
long frequency(){std::ifstream f("/sys/devices/system/cpu/cpu8/cpufreq/scaling_cur_freq");long v=-1;f>>v;return v;}
std::uint64_t fold(std::uint64_t hash,const std::int32_t* values,std::size_t count){
 for(std::size_t i=0;i<count;++i)for(unsigned s=0;s<32;s+=8){hash^=(static_cast<std::uint32_t>(values[i])>>s)&255;hash*=1099511628211ULL;}return hash;
}
rusage usage(){rusage r{};if(getrusage(RUSAGE_THREAD,&r)!=0)throw std::runtime_error("getrusage");return r;}

int main(int argc,char**argv){
 try{
  const std::string mode=argc==2?argv[1]:"--alloc";
  if(mode!="--alloc" && mode!="--workset" && mode!="--smoke")throw std::runtime_error("usage: bench_ablation --alloc|--workset|--smoke");
  if(sched_getcpu()!=8)throw std::runtime_error("CPU8 required");
  const bool smoke=mode=="--smoke";
  const std::vector<std::string> experiments=smoke?std::vector<std::string>{"alloc","workset"}:std::vector<std::string>{mode.substr(2)};
  const std::vector<Shape> shapes=smoke?std::vector<Shape>{{32,4,33}}:std::vector<Shape>{{768,1,512},{128,64,512},{128,4,33}};
  const std::vector<std::string> names{"rvv-ref","rvv-accum","rvv-auto","ime-online","ime-workspace","ime-prepacked","ime-online-reserved"};
  const std::vector<vector_ime::Backend> rvv{vector_ime::Backend::rvv,vector_ime::Backend::rvv_accum,vector_ime::Backend::rvv_auto};
  std::mt19937 generator(20260906);
  for(const auto& experiment:experiments){
   const std::vector<unsigned> repeats=smoke?std::vector<unsigned>{2}:experiment=="alloc"?std::vector<unsigned>{1,4,16}:std::vector<unsigned>{1,4,16,32};
   const unsigned maxR=repeats.back();
   for(auto shape:shapes){
    const auto d=shape.d,m=shape.m,n=shape.n,qbytes=m*d,score_count=m*n;
    std::vector<std::int8_t> queries(maxR*qbytes),database(n*d);
    for(std::size_t i=0;i<database.size();++i)database[i]=static_cast<std::int8_t>(int(mix((20260904ULL^0xd1b54a32d192ed03ULL)+i)>>56)-128);
    for(std::size_t r=0;r<maxR;++r)for(std::size_t i=0;i<qbytes;++i)queries[r*qbytes+i]=static_cast<std::int8_t>(int(mix(20260904ULL+r*0x9e3779b97f4a7c15ULL+i)>>56)-128);
    std::vector<std::int32_t> expected(maxR*score_count),out(maxR*score_count),gold_reference(maxR*score_count);
    for(std::size_t r=0;r<maxR;++r)for(std::size_t q=0;q<m;++q)for(std::size_t b=0;b<n;++b){
     std::int64_t sum=0;for(std::size_t k=0;k<d;++k)sum+=static_cast<std::int64_t>(queries[(r*m+q)*d+k])*database[b*d+k];
     expected[r*score_count+q*n+b]=static_cast<std::int32_t>(sum);
    }
    std::size_t workspace_bytes=0;
    if(vector_ime::packed_n32_k32_size(n,d,&workspace_bytes)!=vector_ime::Status::ok)throw std::runtime_error("packing size");
    std::vector<Variant> variants;
    if(experiment=="alloc")for(int method=0;method<7;++method)variants.push_back({method,true,true});
    else for(int method:{0,1,2,5})for(bool distinct:{false,true})for(bool retained:{false,true})variants.push_back({method,distinct,retained});
    for(auto R:repeats)for(int rep=-(smoke?1:5);rep<(smoke?2:30);++rep){
     auto ordered=variants;std::shuffle(ordered.begin(),ordered.end(),generator);
     for(std::size_t slot=0;slot<ordered.size();++slot){
      auto v=ordered[slot];
      if(experiment=="workset")for(std::size_t r=0;r<maxR;++r)
       std::copy_n(expected.data()+(v.distinct?r:0)*score_count,score_count,gold_reference.data()+r*score_count);
      vector_ime::PackedDatabase packed;
      std::unique_ptr<std::int8_t,decltype(&std::free)> workspace(nullptr,&std::free);
      if(experiment=="alloc")for(std::size_t i=0;i<R*score_count;++i)out[i]=~expected[i];
      bool correct=true;std::uint64_t hash=14695981039346656037ULL;
      std::uint64_t setup_ns=0,release_ns=0,calls_ns=0,pack_ns=0,kernel_ns=0;
      const auto freq0=frequency();const int cpu0=sched_getcpu();const auto usage0=usage();
      const auto start=RawClock::now();
      if(v.method==4 || v.method==5 || v.method==6){
       const auto setup=RawClock::now();
       if(v.method==4 || v.method==6){workspace.reset(static_cast<std::int8_t*>(std::aligned_alloc(128,workspace_bytes)));if(!workspace)throw std::runtime_error("workspace allocation");}
       else{std::uint64_t inner=0;if(vector_ime::prepare_database(database.data(),n,d,d,packed,&inner)!=vector_ime::Status::ok)throw std::runtime_error("prepare");}
       setup_ns=(RawClock::now()-setup).count();
      }
      const auto all_calls_start=RawClock::now();
      for(std::size_t r=0;r<R;++r){
       const auto query_index=v.distinct?r:0,output_index=v.retained?r:0;
       auto dst=out.data()+output_index*score_count;const auto src=queries.data()+query_index*qbytes;
       const auto gold=gold_reference.data()+r*score_count;
       if(experiment=="workset")std::fill_n(dst,score_count,std::numeric_limits<std::int32_t>::min());
       vector_ime::Problem p{src,database.data(),dst,m,n,d,d,d,n};vector_ime::TimingBreakdown timing{};
       RawClock::time_point call_start{};
       if(experiment=="workset")call_start=RawClock::now();
       vector_ime::Status status;
       if(v.method<3)status=vector_ime::run(p,{rvv[v.method],vector_ime::Metric::inner_product,vector_ime::PackMode::none},&timing);
       else if(v.method==3 || v.method==6)status=vector_ime::run(p,{vector_ime::Backend::ime,vector_ime::Metric::inner_product,vector_ime::PackMode::online_pack},&timing);
       else if(v.method==4)status=vector_ime::run_ime_workspace(p,workspace.get(),workspace_bytes,&timing);
       else status=vector_ime::run_prepacked(src,m,d,dst,n,packed,&timing);
       if(experiment=="workset")calls_ns+=(RawClock::now()-call_start).count();
       if(status!=vector_ime::Status::ok)throw std::runtime_error("kernel status");
       pack_ns+=timing.pack_ns;kernel_ns+=timing.kernel_ns;
       if(experiment=="workset"){
        correct=correct && std::equal(dst,dst+score_count,gold);
        hash=fold(hash,dst,score_count);
       }
      }
      if(experiment=="alloc")calls_ns=(RawClock::now()-all_calls_start).count();
      if(v.method==4 || v.method==5 || v.method==6){const auto release=RawClock::now();workspace.reset();packed.reset();release_ns=(RawClock::now()-release).count();}
      const auto wall_ns=(RawClock::now()-start).count();const auto usage1=usage();const int cpu1=sched_getcpu();const auto freq1=frequency();
      if(experiment=="alloc"){
       correct=std::equal(out.begin(),out.begin()+R*score_count,expected.begin());hash=fold(hash,out.data(),R*score_count);
      }
      const auto total_ns=experiment=="alloc"?static_cast<std::uint64_t>(wall_ns):setup_ns+calls_ns+release_ns;
      std::cout<<"{\"schema\":\"ablation-v1\",\"experiment\":\""<<experiment<<"\",\"method\":\""<<names[v.method]
       <<"\",\"query_mode\":\""<<(v.distinct?"distinct":"same")<<"\",\"output_mode\":\""<<(v.retained?"retained":"rolling")
       <<"\",\"dim\":"<<d<<",\"nq\":"<<m<<",\"nb\":"<<n<<",\"reuse\":"<<R
       <<",\"warmup\":"<<(rep<0?"true":"false")<<",\"repetition\":"<<(rep<0?rep+(smoke?1:5):rep)<<",\"order_slot\":"<<slot
       <<",\"setup_ns\":"<<setup_ns<<",\"release_ns\":"<<release_ns<<",\"calls_ns\":"<<calls_ns
       <<",\"total_ns\":"<<total_ns<<",\"wall_episode_ns\":"<<wall_ns<<",\"pack_ns\":"<<pack_ns<<",\"kernel_ns\":"<<kernel_ns
       <<",\"extra_db_bytes\":"<<((v.method==4 || v.method==5 || v.method==6)?workspace_bytes:0)
       <<",\"transient_db_peak_bytes\":"<<((v.method==3 || v.method==6)?workspace_bytes:0)
       <<",\"db_buffer_peak_bytes\":"<<((v.method==6?2:(v.method>=3?1:0))*workspace_bytes)
       <<",\"active_query_bytes\":"<<(v.distinct?R:1)*qbytes<<",\"active_output_bytes\":"<<(v.retained?R:1)*score_count*4
       <<",\"query_capacity_bytes\":"<<queries.size()<<",\"output_capacity_bytes\":"<<out.size()*4
       <<",\"active_reference_bytes\":"<<(experiment=="workset"?R*score_count*4:0)<<",\"reference_capacity_bytes\":"<<gold_reference.size()*4
       <<",\"minor_faults\":"<<usage1.ru_minflt-usage0.ru_minflt<<",\"major_faults\":"<<usage1.ru_majflt-usage0.ru_majflt
       <<",\"voluntary_switches\":"<<usage1.ru_nvcsw-usage0.ru_nvcsw<<",\"involuntary_switches\":"<<usage1.ru_nivcsw-usage0.ru_nivcsw
       <<",\"cpu_start\":"<<cpu0<<",\"cpu_end\":"<<cpu1<<",\"frequency_before_khz\":"<<freq0<<",\"frequency_after_khz\":"<<freq1
       <<",\"score_checksum\":\""<<hash<<"\",\"correct\":"<<(correct?"true":"false")<<"}\n";
      if(!correct || cpu0!=8 || cpu1!=8)return 1;
     }
    }
   }
  }
  return 0;
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}
}
