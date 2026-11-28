#include "pmu_group.h"
#include "vector_ime/clock.h"
#include <iostream>
#include <stdexcept>
int main(){
 try{
  PmuGroup group;volatile std::uint64_t sink=0;
  for(unsigned iterations:{2000000U,4000000U,1000000U}){
   const auto start=vector_ime::RawClock::now();group.start();
   for(unsigned i=0;i<iterations;++i)sink+=i*7ULL;
   auto value=group.stop();const auto wall=(vector_ime::RawClock::now()-start).count();
   if(!value.cycles || !value.instructions || !value.enabled || value.running>value.enabled || value.running<double(value.enabled)*.99 || value.enabled>double(wall)*1.01+5000)
    throw std::runtime_error("invalid/scaled/cumulative PMU interval");
   std::cout<<"{\"loops\":"<<iterations<<",\"wall_ns\":"<<wall<<",\"enabled_ns\":"<<value.enabled<<",\"running_ns\":"<<value.running<<",\"cycles\":"<<value.cycles<<",\"instructions\":"<<value.instructions<<"}\n";
  }
  return sink==0?1:0;
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}
}
