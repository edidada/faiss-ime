#include <sched.h>

#include <array>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iostream>

extern "C" std::size_t vector_ime_probe_read_vlenb();
extern "C" void vector_ime_probe_int8_ip_1x32_k(
    const std::int8_t* query,
    const std::int8_t* packed_base,
    std::size_t k32_blocks,
    std::int32_t* scores_32);

int main() {
    const int cpu_id = sched_getcpu();
    const std::size_t vlenb = vector_ime_probe_read_vlenb();
    if (cpu_id < 8 || cpu_id > 15 || vlenb != 128) {
        std::cerr << "probe requires A100 CPU 8-15 and vlenb=128, got cpu=" << cpu_id
                  << " vlenb=" << vlenb << '\n';
        return EXIT_FAILURE;
    }

    alignas(128) std::array<std::int8_t, 32> query{};
    alignas(128) std::array<std::int8_t, 32 * 32> packed_base{};
    alignas(128) std::array<std::int32_t, 32> scores{};
    for (std::size_t k = 0; k < query.size(); ++k) {
        query[k] = static_cast<std::int8_t>(static_cast<int>(k % 7) - 3);
    }
    for (std::size_t row = 0; row < 32; ++row) {
        for (std::size_t k = 0; k < 32; ++k) {
            packed_base[row * 32 + k] =
                static_cast<std::int8_t>(static_cast<int>((row + k) % 11) - 5);
        }
    }

    vector_ime_probe_int8_ip_1x32_k(query.data(), packed_base.data(), 1, scores.data());

    std::size_t mismatches = 0;
    std::int64_t checksum = 0;
    for (std::size_t row = 0; row < 32; ++row) {
        std::int32_t expected = 0;
        for (std::size_t k = 0; k < 32; ++k) {
            expected += static_cast<std::int32_t>(query[k]) *
                static_cast<std::int32_t>(packed_base[row * 32 + k]);
        }
        if (scores[row] != expected) {
            std::cerr << "row=" << row << " expected=" << expected
                      << " actual=" << scores[row] << '\n';
            ++mismatches;
        }
        checksum += scores[row];
    }

    std::cout << "{\"cpu_id\":" << cpu_id << ",\"vlenb\":" << vlenb
              << ",\"vmadot\":\"supported\",\"score_mismatches\":" << mismatches
              << ",\"checksum\":" << checksum << "}\n";
    return mismatches == 0 ? EXIT_SUCCESS : EXIT_FAILURE;
}
