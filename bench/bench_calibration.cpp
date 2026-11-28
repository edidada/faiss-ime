#include "vector_ime/kernel_api.h"
#include <sched.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

using Clock = std::chrono::steady_clock;

std::uint64_t mix(std::uint64_t x) {
    x += 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

long frequency() {
    std::ifstream input("/sys/devices/system/cpu/cpu8/cpufreq/scaling_cur_freq");
    long value = -1;
    input >> value;
    return value;
}

std::uint64_t checksum(const std::vector<std::int32_t>& scores) {
    std::uint64_t hash = 14695981039346656037ULL;
    for (auto value : scores) {
        for (unsigned shift = 0; shift < 32; shift += 8) {
            hash ^= (static_cast<std::uint32_t>(value) >> shift) & 255;
            hash *= 1099511628211ULL;
        }
    }
    return hash;
}

int main(int argc, char** argv) {
    try {
        const bool smoke = argc == 2 && std::string(argv[1]) == "--smoke";
        if (argc != 1 && !smoke) throw std::invalid_argument("usage: bench_calibration [--smoke]");
        if (sched_getcpu() != 8) throw std::runtime_error("calibration requires CPU 8");
        const std::vector<std::size_t> dims = smoke ? std::vector<std::size_t>{32} : std::vector<std::size_t>{32,128,768};
        const std::vector<std::size_t> queries = smoke ? std::vector<std::size_t>{4} : std::vector<std::size_t>{1,4,16,64};
        const std::vector<std::size_t> candidates = smoke ? std::vector<std::size_t>{33} : std::vector<std::size_t>{32,128,512};
        const int warmups = smoke ? 1 : 5, repeats = smoke ? 2 : 30;
        const std::array<const char*,3> names{"scalar", "rvv", "ime-online"};
        std::mt19937 order_generator(20260905);
        for (auto dim : dims) for (auto nq : queries) for (auto nb : candidates) {
            std::vector<std::int8_t> q(nq*dim), db(nb*dim);
            for (std::size_t i=0; i<q.size(); ++i) q[i] = static_cast<std::int8_t>(static_cast<int>(mix(20260904ULL+i) >> 56)-128);
            for (std::size_t i=0; i<db.size(); ++i) db[i] = static_cast<std::int8_t>(static_cast<int>(mix((20260904ULL^0xd1b54a32d192ed03ULL)+i) >> 56)-128);
            std::vector<std::int32_t> expected(nq*nb), scores(nq*nb);
            for (std::size_t m=0; m<nq; ++m) for (std::size_t n=0; n<nb; ++n) {
                std::int64_t sum=0;
                for (std::size_t k=0; k<dim; ++k) sum += static_cast<std::int64_t>(q[m*dim+k])*db[n*dim+k];
                expected[m*nb+n] = static_cast<std::int32_t>(sum);
            }
            for (int repeat=-warmups; repeat<repeats; ++repeat) {
                std::array<int,3> order{0,1,2};
                std::shuffle(order.begin(), order.end(), order_generator);
                for (int slot=0; slot<3; ++slot) {
                    const int backend = order[slot];
                    vector_ime::Problem p{q.data(),db.data(),scores.data(),nq,nb,dim,dim,dim,nb};
                    vector_ime::RunConfig config{static_cast<vector_ime::Backend>(backend),vector_ime::Metric::inner_product,
                        backend==2 ? vector_ime::PackMode::online_pack : vector_ime::PackMode::none};
                    vector_ime::TimingBreakdown timing{};
                    const long freq_before=frequency();
                    const int cpu_before=sched_getcpu();
                    const auto start=Clock::now();
                    const auto status=vector_ime::run(p,config,&timing);
                    const auto stop=Clock::now();
                    const int cpu_after=sched_getcpu();
                    const long freq_after=frequency();
                    const bool correct=status==vector_ime::Status::ok && scores==expected;
                    const auto total=std::chrono::duration_cast<std::chrono::nanoseconds>(stop-start).count();
                    std::cout << "{\"schema\":\"student-calibration-v1\",\"backend\":\"" << names[backend]
                        << "\",\"dim\":" << dim << ",\"nq\":" << nq << ",\"nb\":" << nb
                        << ",\"seed\":20260904,\"order_seed\":20260905,\"order_slot\":" << slot
                        << ",\"warmup\":" << (repeat<0?"true":"false") << ",\"repetition\":" << (repeat<0?repeat+warmups:repeat)
                        << ",\"total_ns\":" << total << ",\"pack_ns\":" << timing.pack_ns << ",\"kernel_ns\":" << timing.kernel_ns
                        << ",\"cpu_start\":" << cpu_before << ",\"cpu_end\":" << cpu_after
                        << ",\"frequency_before_khz\":" << freq_before << ",\"frequency_after_khz\":" << freq_after
                        << ",\"correct\":" << (correct?"true":"false") << ",\"status_code\":" << static_cast<int>(status)
                        << ",\"score_checksum\":\"" << checksum(scores) << "\"}\n";
                    if (!correct || cpu_before!=8 || cpu_after!=8) return 1;
                }
            }
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
