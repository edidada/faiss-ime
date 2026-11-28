#include "a100_mask.h"
#include <cstring>
#include <iostream>
#include <random>
#include <stdexcept>

bool reference(const cpu_set_t& mask) {
    if(CPU_COUNT(&mask)==0)return false;
    for(int i=0;i<CPU_SETSIZE;++i)if(CPU_ISSET(i,&mask) && (i<8 || i>15))return false;
    return true;
}
int main() {
    try {
        unsigned cases=0;
        auto check=[&](const cpu_set_t& mask) {
            const auto before=mask;
            const bool result=CPU_COUNT(&mask)>0 && vector_ime::detail::mask_subset_a100_words(mask);
            if(result!=reference(mask) || std::memcmp(&before,&mask,sizeof(mask))!=0)
                throw std::runtime_error("mask equivalence/immutability failure");
            ++cases;
        };
        for(unsigned bits=0;bits<256;++bits){cpu_set_t mask;CPU_ZERO(&mask);for(unsigned i=0;i<8;++i)if(bits&(1U<<i))CPU_SET(8+i,&mask);check(mask);}
        for(int i=0;i<CPU_SETSIZE;++i)if(i<8 || i>15){cpu_set_t mask;CPU_ZERO(&mask);CPU_SET(i,&mask);check(mask);CPU_SET(8,&mask);CPU_SET(15,&mask);check(mask);}
        cpu_set_t full;CPU_ZERO(&full);for(int i=0;i<CPU_SETSIZE;++i)CPU_SET(i,&full);check(full);
        std::mt19937 rng(20260905);
        for(unsigned k=0;k<10000;++k){cpu_set_t mask;CPU_ZERO(&mask);for(unsigned j=0;j<32;++j)if(rng()&1)CPU_SET(rng()%CPU_SETSIZE,&mask);check(mask);}
        std::cout<<"{\"test\":\"a100_mask\",\"cases\":"<<cases<<",\"cpu_setsize\":"<<CPU_SETSIZE<<",\"failures\":0}\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
