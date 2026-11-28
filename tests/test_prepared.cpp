#include "vector_ime/prepared.h"
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <vector>

void check(bool pass, const char* message) { if (!pass) throw std::runtime_error(message); }
int main() {
    try {
        std::size_t cases=0,scores_checked=0;
        for (std::size_t dim : {32U,64U,128U,768U,131040U})
        for (std::size_t nq : {1U,3U,4U,5U,17U})
        for (std::size_t nb : {1U,31U,32U,33U,65U}) {
            const auto qs=dim+3,ds=dim+7,ss=nb+2;
            std::vector<std::int8_t> q(nq*qs,51),db(nb*ds,-59);
            for (std::size_t n=0;n<nb;++n) for(std::size_t k=0;k<dim;++k)
                db[n*ds+k]=static_cast<std::int8_t>(static_cast<int>((n*13+k*7)%256)-128);
            const auto db_copy=db;
            vector_ime::PackedDatabase packed;
            std::uint64_t prep=0;
            check(vector_ime::prepare_database(db.data(),nb,dim,ds,packed,&prep)==vector_ime::Status::ok,"prepare must succeed");
            check(packed.rows()==nb && packed.dim()==dim && packed.bytes()==((nb+31)/32)*32*dim,"layout metadata");
            check(reinterpret_cast<std::uintptr_t>(packed.data())%128==0,"packed alignment");
            const std::vector<std::int8_t> packed_copy(packed.data(),packed.data()+packed.bytes());
            for (int repeat=0; repeat<3; ++repeat) {
                for (std::size_t m=0;m<nq;++m) for(std::size_t k=0;k<dim;++k)
                    q[m*qs+k]=static_cast<std::int8_t>(static_cast<int>((m*19+k*11+repeat*17)%256)-128);
                std::vector<std::int32_t> out(nq*ss+2,1234567);
                const auto query_copy=q;
                vector_ime::TimingBreakdown timing{};
                check(vector_ime::run_prepacked(q.data(),nq,qs,out.data()+1,ss,packed,&timing)==vector_ime::Status::ok,"run prepared");
                check(q==query_copy,"query immutable");
                for(std::size_t m=0;m<nq;++m) {
                    for(std::size_t n=0;n<nb;++n) {
                        std::int64_t expected=0;
                        for(std::size_t k=0;k<dim;++k) expected+=static_cast<std::int64_t>(query_copy[m*qs+k])*db_copy[n*ds+k];
                        check(out[1+m*ss+n]==expected,"exact prepared score"); ++scores_checked;
                    }
                    check(out[1+m*ss+nb]==1234567 && out[1+m*ss+nb+1]==1234567,"padding guard");
                }
                check(out.front()==1234567 && out.back()==1234567,"outer guard");
            }
            check(db==db_copy && std::equal(packed_copy.begin(),packed_copy.end(),packed.data()),"input immutable");
            auto old_data=packed.data();
            check(vector_ime::prepare_database(nullptr,nb,dim,ds,packed,&prep)==vector_ime::Status::invalid_argument,"reject null");
            check(packed.data()==old_data,"failed prepare preserves buffer");
            vector_ime::PackedDatabase moved=std::move(packed);
            check(moved.data()==old_data && packed.data()==nullptr,"move ownership");
            moved.reset(); check(moved.data()==nullptr && moved.bytes()==0,"release metadata");
            ++cases;
        }
        std::int8_t value=1; std::int32_t output=999;
        vector_ime::PackedDatabase empty; vector_ime::TimingBreakdown t{}; std::uint64_t p=0;
        check(vector_ime::run_prepacked(&value,1,32,&output,1,empty,&t)==vector_ime::Status::invalid_argument,"reject empty");
        check(output==999,"failed output unchanged");
        check(vector_ime::prepare_database(&value,1,31,31,empty,&p)==vector_ime::Status::invalid_argument,"reject K tail");
        check(vector_ime::prepare_database(&value,std::numeric_limits<std::size_t>::max(),32,32,empty,&p)==vector_ime::Status::invalid_argument,"reject size overflow");
        std::cout << "{\"test\":\"prepared\",\"cases\":" << cases << ",\"reuse_rounds\":3,\"scores_checked\":" << scores_checked << ",\"failures\":0}\n";
        return 0;
    } catch(const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
