#include "vector_ime/prepared.h"
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <vector>
void check(bool pass,const char* message){if(!pass)throw std::runtime_error(message);}
int main(){
 try{
  std::size_t cases=0,scores=0;
  for(std::size_t d:{32U,128U,768U,131040U})for(std::size_t m:{1U,3U,4U,5U,7U,8U,9U,17U})for(std::size_t n:{1U,31U,32U,33U,65U}){
   const auto qs=d+3,ds=d+5,ss=n+2;
   std::vector<std::int8_t> q(m*qs,61),db(n*ds,-53);
   for(std::size_t i=0;i<m;++i)for(std::size_t k=0;k<d;++k)q[i*qs+k]=static_cast<std::int8_t>(int((i*11+k*7)%256)-128);
   for(std::size_t i=0;i<n;++i)for(std::size_t k=0;k<d;++k)db[i*ds+k]=static_cast<std::int8_t>(int((i*13+k*17)%256)-128);
   const auto q0=q,db0=db;std::vector<std::int64_t> expected(m*n);
   for(std::size_t i=0;i<m;++i)for(std::size_t j=0;j<n;++j)for(std::size_t k=0;k<d;++k)expected[i*n+j]+=static_cast<std::int64_t>(q0[i*qs+k])*db0[j*ds+k];
   vector_ime::PackedDatabase packed;std::uint64_t prep=0;
   check(vector_ime::prepare_database(db.data(),n,d,ds,packed,&prep)==vector_ime::Status::ok,"prepare");
   const std::vector<std::int8_t> packed0(packed.data(),packed.data()+packed.bytes());
   for(auto schedule:{vector_ime::ImeSchedule::m1_only,vector_ime::ImeSchedule::m1_pack_control,vector_ime::ImeSchedule::m4_tail}){
    std::vector<std::int32_t> out(m*ss+2,std::numeric_limits<std::int32_t>::min());vector_ime::TimingBreakdown t{};
    check(vector_ime::run_prepacked_scheduled(q.data(),m,qs,out.data()+1,ss,packed,&t,schedule)==vector_ime::Status::ok,"scheduled run");
    check(q==q0 && db==db0 && std::equal(packed0.begin(),packed0.end(),packed.data()),"immutable inputs");
    for(std::size_t i=0;i<m;++i){for(std::size_t j=0;j<n;++j){check(out[1+i*ss+j]==expected[i*n+j],"score");++scores;}
     check(out[1+i*ss+n]==std::numeric_limits<std::int32_t>::min() && out[1+i*ss+n+1]==std::numeric_limits<std::int32_t>::min(),"row guard");}
    check(out.front()==std::numeric_limits<std::int32_t>::min() && out.back()==std::numeric_limits<std::int32_t>::min(),"outer guard");++cases;
   }
   std::int32_t sentinel=123;vector_ime::TimingBreakdown t{};
   check(vector_ime::run_prepacked_scheduled(q.data(),1,qs,&sentinel,1,packed,&t,static_cast<vector_ime::ImeSchedule>(99))==vector_ime::Status::invalid_argument,"invalid schedule");
   check(sentinel==123,"invalid schedule output");
  }
  std::cout<<"{\"test\":\"schedules\",\"cases\":"<<cases<<",\"scores_checked\":"<<scores<<",\"failures\":0}\n";
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}
}
