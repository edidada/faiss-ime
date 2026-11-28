#include "vector_ime/kernel_api.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <string_view>
#include <vector>

namespace {

constexpr std::int32_t kSentinel = 0x5a5a5a5a;
int failures = 0;
std::size_t cases = 0;
std::size_t scores_checked = 0;

std::int8_t value_for(int pattern, std::size_t row, std::size_t k, bool query) {
    switch (pattern) {
        case 0:
            return 0;
        case 1:
            return 1;
        case 2:
            return static_cast<std::int8_t>(((row + k + (query ? 0 : 1)) & 1) ? 127 : -128);
        case 4:
            return -128;
        case 5:
            return 127;
        default: {
            std::uint64_t value = 20260904ULL + row * 131ULL + k * 17ULL +
                (query ? 0x9e3779b97f4a7c15ULL : 0xd1b54a32d192ed03ULL);
            value ^= value >> 30;
            value *= 0xbf58476d1ce4e5b9ULL;
            value ^= value >> 27;
            return static_cast<std::int8_t>(static_cast<int>(value >> 56) - 128);
        }
    }
}

void run_case(
    std::size_t nq,
    std::size_t nb,
    std::size_t dim,
    int pattern,
    vector_ime::Backend backend) {
    ++cases;
    const std::size_t query_stride = dim + 5;
    const std::size_t database_stride = dim + 7;
    std::vector<std::int8_t> queries(nq * query_stride, -71);
    std::vector<std::int8_t> database(nb * database_stride, 83);
    for (std::size_t q = 0; q < nq; ++q) {
        for (std::size_t k = 0; k < dim; ++k) {
            queries[q * query_stride + k] = value_for(pattern, q, k, true);
        }
    }
    for (std::size_t n = 0; n < nb; ++n) {
        for (std::size_t k = 0; k < dim; ++k) {
            database[n * database_stride + k] = value_for(pattern, n, k, false);
        }
    }

    const auto original_queries = queries;
    const auto original_database = database;
    const std::size_t score_stride = nb + 3;
    std::vector<std::int32_t> storage(nq * score_stride + 2, kSentinel);
    vector_ime::Problem problem{
        queries.data(),
        database.data(),
        storage.data() + 1,
        nq,
        nb,
        dim,
        query_stride,
        database_stride,
        score_stride,
    };
    vector_ime::TimingBreakdown timing{};
    const vector_ime::RunConfig config{
        backend,
        vector_ime::Metric::inner_product,
        backend == vector_ime::Backend::ime ? vector_ime::PackMode::online_pack
                                             : vector_ime::PackMode::none,
    };
    const auto status = vector_ime::run(problem, config, &timing);
    if (status != vector_ime::Status::ok) {
        std::cerr << "backend=" << static_cast<int>(backend) << " unsupported for nq="
                  << nq << " nb=" << nb
                  << " dim=" << dim << " pattern=" << pattern << '\n';
        ++failures;
        return;
    }

    for (std::size_t q = 0; q < nq; ++q) {
        for (std::size_t n = 0; n < nb; ++n) {
            std::int64_t expected = 0;
            for (std::size_t k = 0; k < dim; ++k) {
                expected += static_cast<std::int64_t>(queries[q * query_stride + k]) *
                    static_cast<std::int64_t>(database[n * database_stride + k]);
            }
            ++scores_checked;
            const std::int32_t actual = storage[1 + q * score_stride + n];
            if (actual != expected) {
                std::cerr << "score mismatch nq=" << nq << " nb=" << nb << " dim=" << dim
                          << " pattern=" << pattern << " q=" << q << " n=" << n
                          << " expected=" << expected << " actual=" << actual << '\n';
                ++failures;
                return;
            }
        }
        for (std::size_t n = nb; n < score_stride; ++n) {
            if (storage[1 + q * score_stride + n] != kSentinel) {
                std::cerr << "score padding overwritten\n";
                ++failures;
                return;
            }
        }
    }
    if (storage.front() != kSentinel || storage.back() != kSentinel) {
        std::cerr << "score guard overwritten\n";
        ++failures;
    }
    if (queries != original_queries || database != original_database) {
        std::cerr << "input modified\n";
        ++failures;
    }
}

}  // namespace

int main(int argc, char** argv) {
    vector_ime::Backend backend = vector_ime::Backend::scalar;
    if (argc == 3 && std::string_view(argv[1]) == "--backend" &&
        std::string_view(argv[2]) == "rvv") {
        backend = vector_ime::Backend::rvv;
    } else if (argc == 3 && std::string_view(argv[1]) == "--backend" &&
        std::string_view(argv[2]) == "ime") {
        backend = vector_ime::Backend::ime;
    } else if (argc == 3 && std::string_view(argv[1]) == "--backend" &&
        std::string_view(argv[2]) == "rvv-accum") {
        backend = vector_ime::Backend::rvv_accum;
    } else if (argc == 3 && std::string_view(argv[1]) == "--backend" &&
        std::string_view(argv[2]) == "rvv-auto") {
        backend = vector_ime::Backend::rvv_auto;
    } else if (argc != 1) {
        std::cerr << "usage: test_kernel_correctness [--backend rvv|ime]\n";
        return EXIT_FAILURE;
    }

    if (backend != vector_ime::Backend::scalar) {
        run_case(1, 1, 32, 3, backend);
        if (failures != 0) {
            return EXIT_FAILURE;
        }
    }

    const bool is_rvv = backend == vector_ime::Backend::rvv ||
        backend == vector_ime::Backend::rvv_accum || backend == vector_ime::Backend::rvv_auto;
    const std::vector<std::size_t> nq_values = backend == vector_ime::Backend::ime
        ? std::vector<std::size_t>{1, 2, 3, 4, 5, 15, 16, 17}
        : is_rvv ? std::vector<std::size_t>{1, 2, 4}
                                               : std::vector<std::size_t>{1, 4};
    const std::vector<std::size_t> nb_values = backend == vector_ime::Backend::ime
        ? std::vector<std::size_t>{1, 31, 32, 33, 63, 64, 65}
        : is_rvv
        ? std::vector<std::size_t>{1, 31, 32, 33, 65}
        : std::vector<std::size_t>{1, 31, 32, 33};
    const std::vector<std::size_t> dim_values =
        backend == vector_ime::Backend::scalar
        ? std::vector<std::size_t>{32, 64, 96}
        : std::vector<std::size_t>{32, 64, 96, 128, 384, 768};
    for (const std::size_t nq : nq_values) {
        for (const std::size_t nb : nb_values) {
            for (const std::size_t dim : dim_values) {
                for (int pattern = 0; pattern < 4; ++pattern) {
                    run_case(nq, nb, dim, pattern, backend);
                }
            }
        }
    }
    // Supplement the original four-pattern matrix with all-negative/all-positive
    // extrema, repeated K loops, and the largest supported multiple of K32.
    for (int pattern : {4, 5}) {
        run_case(5, 33, 768, pattern, backend);
        run_case(5, 33, 131040, pattern, backend);
    }
    std::cout << "{\"backend\":" << static_cast<int>(backend)
              << ",\"cases\":" << cases << ",\"scores_checked\":" << scores_checked
              << ",\"failures\":" << failures << "}\n";
    return failures == 0 ? EXIT_SUCCESS : EXIT_FAILURE;
}
