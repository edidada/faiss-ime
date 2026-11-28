#include "vector_ime/workspace.h"
#include "vector_ime/packing.h"
#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <vector>
void check(bool pass,const char* message){if(!pass)throw std::runtime_error(message);}
int main(){
 try {
  std::size_t cases=0,scores=0;
  for(std::size_t d:{32U,128U,768U,131040U}) for(std::size_t m:{1U,4U,5U}) for(std::size_t n:{1U,31U,32U,33U,65U}){
   std::size_t bytes=0;check(vector_ime::packed_n32_k32_size(n,d,&bytes)==vector_ime::Status::ok,"size");
   std::unique_ptr<std::int8_t,decltype(&std::free)> memory(static_cast<std::int8_t*>(std::aligned_alloc(128,bytes+256)),&std::free);
   check(bool(memory),"allocation");std::fill_n(memory.get(),bytes+256,91);auto workspace=memory.get()+128;
   const auto qs=d+3,ds=d+5,ss=n+2;
   std::vector<std::int8_t> q(m*qs,51),db(n*ds,-61);
   for(int repeat=0;repeat<2;++repeat){
    for(std::size_t i=0;i<m;++i)for(std::size_t k=0;k<d;++k) q[i*qs+k]=static_cast<std::int8_t>(int((i*11+k*7+repeat*19)%256)-128);
    for(std::size_t i=0;i<n;++i)for(std::size_t k=0;k<d;++k) db[i*ds+k]=static_cast<std::int8_t>(int((i*13+k*17+repeat*31)%256)-128);
    auto q0=q,db0=db;std::vector<std::int32_t> out(m*ss+2,1234567);
    vector_ime::Problem p{q.data(),db.data(),out.data()+1,m,n,d,qs,ds,ss};vector_ime::TimingBreakdown t{};
    check(vector_ime::run_ime_workspace(p,workspace,bytes,&t)==vector_ime::Status::ok,"workspace run");
    check(q==q0 && db==db0,"inputs unchanged");
    for(std::size_t i=0;i<m;++i){
     for(std::size_t j=0;j<n;++j){std::int64_t expected=0;for(std::size_t k=0;k<d;++k)expected+=static_cast<std::int64_t>(q0[i*qs+k])*db0[j*ds+k];check(out[1+i*ss+j]==expected,"score");++scores;}
     check(out[1+i*ss+n]==1234567 && out[1+i*ss+n+1]==1234567,"row guard");
    }
    check(out.front()==1234567 && out.back()==1234567,"outer guard");
    check(std::all_of(memory.get(),memory.get()+128,[](auto v){return v==91;}) && std::all_of(workspace+bytes,workspace+bytes+128,[](auto v){return v==91;}),"workspace guards");
    auto saved=out;
    check(vector_ime::run_ime_workspace(p,workspace,bytes-1,&t)==vector_ime::Status::invalid_argument,"short workspace");
    check(vector_ime::run_ime_workspace(p,workspace+1,bytes,&t)==vector_ime::Status::invalid_argument,"unaligned workspace");
    check(out==saved,"failed output unchanged");++cases;
   }
  }
  std::cout<<"{\"test\":\"workspace\",\"cases\":"<<cases<<",\"scores_checked\":"<<scores<<",\"failures\":0}\n";
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}
}
