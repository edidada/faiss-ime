#include "vector_ime/packing.h"

#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <vector>

namespace {

constexpr std::int8_t kGuard = 91;
int failures = 0;

void run_case(std::size_t nb, std::size_t dim) {
    const std::size_t database_stride = dim + 5;
    std::vector<std::int8_t> database(nb * database_stride, -37);
    for (std::size_t row = 0; row < nb; ++row) {
        for (std::size_t k = 0; k < dim; ++k) {
            database[row * database_stride + k] =
                static_cast<std::int8_t>((row * 17 + k * 13 + 20260904) & 0xff);
        }
    }

    std::size_t packed_bytes = 0;
    if (vector_ime::packed_n32_k32_size(nb, dim, &packed_bytes) !=
        vector_ime::Status::ok) {
        std::cerr << "packed size unsupported nb=" << nb << " dim=" << dim << '\n';
        ++failures;
        return;
    }
    const std::size_t expected_bytes = ((nb + 31) / 32) * 32 * dim;
    if (packed_bytes != expected_bytes) {
        std::cerr << "packed size mismatch\n";
        ++failures;
        return;
    }

    std::vector<std::int8_t> storage(packed_bytes + 2, kGuard);
    if (vector_ime::pack_database_n32_k32(
            database.data(),
            nb,
            dim,
            database_stride,
            storage.data() + 1,
            packed_bytes) != vector_ime::Status::ok) {
        std::cerr << "packing unsupported nb=" << nb << " dim=" << dim << '\n';
        ++failures;
        return;
    }

    const std::size_t padded_rows = ((nb + 31) / 32) * 32;
    for (std::size_t row = 0; row < padded_rows; ++row) {
        const std::size_t tile = row / 32;
        const std::size_t row_in_tile = row % 32;
        for (std::size_t k = 0; k < dim; ++k) {
            const std::size_t k0 = (k / 32) * 32;
            const std::size_t kin = k % 32;
            const std::size_t offset =
                tile * (32 * dim) + k0 * 32 + row_in_tile * 32 + kin;
            const std::int8_t expected =
                row < nb ? database[row * database_stride + k] : 0;
            if (storage[1 + offset] != expected) {
                std::cerr << "packing mismatch row=" << row << " k=" << k
                          << " expected=" << static_cast<int>(expected)
                          << " actual=" << static_cast<int>(storage[1 + offset]) << '\n';
                ++failures;
                return;
            }
        }
    }
    if (storage.front() != kGuard || storage.back() != kGuard) {
        std::cerr << "packing guard overwritten\n";
        ++failures;
    }
}

}  // namespace

int main() {
    for (const std::size_t nb : {1U, 31U, 32U, 33U, 65U}) {
        for (const std::size_t dim : {32U, 64U, 96U}) {
            run_case(nb, dim);
        }
    }
    return failures == 0 ? EXIT_SUCCESS : EXIT_FAILURE;
}
