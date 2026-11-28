#include "vector_ime/kernel_api.h"
#include "vector_ime/prepared.h"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string_view>
#include <utility>
#include <vector>

namespace {
using namespace vector_ime;
constexpr std::int32_t kSentinel = 0x5a5a5a5a;
std::size_t cases = 0;
std::size_t scores_checked = 0;
std::size_t rejected_calls = 0;

void check(bool pass, const char* message) {
    if (!pass) throw std::runtime_error(message);
}

bool timing_is_zero(const TimingBreakdown& timing) {
    return timing.pack_ns == 0 && timing.kernel_ns == 0 && timing.launch_sync_ns == 0;
}

std::int8_t value_for(int pattern, std::size_t row, std::size_t k, bool query) {
    switch (pattern) {
        case 0: return 0;
        case 1: return 1;
        case 2: return -128;
        case 3: return 127;
        case 4: return query ? -128 : 127;
        case 5: return ((row + k + (query ? 0 : 1)) & 1) ? 127 : -128;
        default:
            return static_cast<std::int8_t>(static_cast<int>(
                (row * (query ? 19 : 13) + k * (query ? 11 : 7) + k / 17) % 256) - 128);
    }
}

void run_case(std::size_t nq, std::size_t nb, std::size_t dim, int pattern,
              bool check_packed = true) {
    const auto qs = dim + 5, ds = dim + 7, ss = nb + 3;
    std::vector<std::int8_t> queries(nq * qs, 83), database(nb * ds, -71);
    for (std::size_t m = 0; m < nq; ++m)
        for (std::size_t k = 0; k < dim; ++k)
            queries[m * qs + k] = value_for(pattern, m, k, true);
    for (std::size_t n = 0; n < nb; ++n)
        for (std::size_t k = 0; k < dim; ++k)
            database[n * ds + k] = value_for(pattern, n, k, false);
    const auto query_copy = queries, database_copy = database;
    std::vector<std::int64_t> expected(nq * nb, 0);
    for (std::size_t m = 0; m < nq; ++m)
        for (std::size_t n = 0; n < nb; ++n)
            for (std::size_t k = 0; k < dim; ++k)
                expected[m * nb + n] += static_cast<std::int64_t>(queries[m * qs + k]) *
                    static_cast<std::int64_t>(database[n * ds + k]);

    PackedDatabase packed;
    std::vector<std::int8_t> packed_copy;
    if (check_packed) {
        std::uint64_t prepare_ns = 0;
        check(prepare_database(database.data(), nb, dim, ds, packed, &prepare_ns) == Status::ok,
              "prepare database");
        check(packed.rows() == nb && packed.dim() == dim &&
              packed.bytes() == ((nb + 31) / 32) * 32 * dim, "packed metadata");
        packed_copy.assign(packed.data(), packed.data() + packed.bytes());
    }

    for (int route = 0; route < (check_packed ? 3 : 2); ++route) {
        for (int repeat = 0; repeat < 2; ++repeat) {
            std::vector<std::int32_t> output(nq * ss + 2, kSentinel);
            TimingBreakdown timing{7, 11, 13};
            const Problem problem{queries.data(), database.data(), output.data() + 1,
                                  nq, nb, dim, qs, ds, ss};
            const auto status = route == 2
                ? run_prepacked_rvv(queries.data(), nq, qs, output.data() + 1, ss, packed, &timing)
                : run(problem, {route == 0 ? Backend::rvv_stock : Backend::rvv_batch4,
                                Metric::inner_product, PackMode::none}, &timing);
            check(status == Status::ok, "strong RVV execution (requires A100 affinity)");
            check(timing.pack_ns == 0 && timing.launch_sync_ns == 0, "RVV timing components");
            for (std::size_t m = 0; m < nq; ++m) {
                for (std::size_t n = 0; n < nb; ++n) {
                    if (output[1 + m * ss + n] != expected[m * nb + n]) {
                        std::cerr << "route=" << route << " nq=" << nq << " nb=" << nb
                                  << " dim=" << dim << " pattern=" << pattern << " repeat="
                                  << repeat << " m=" << m << " n=" << n << " expected="
                                  << expected[m * nb + n] << " actual=" << output[1 + m * ss + n]
                                  << '\n';
                        throw std::runtime_error("INT64 oracle mismatch");
                    }
                    ++scores_checked;
                }
                for (std::size_t n = nb; n < ss; ++n)
                    check(output[1 + m * ss + n] == kSentinel, "output stride padding");
            }
            check(output.front() == kSentinel && output.back() == kSentinel, "output outer guards");
            check(queries == query_copy && database == database_copy, "row-major inputs immutable");
            if (check_packed)
                check(std::equal(packed_copy.begin(), packed_copy.end(), packed.data()),
                      "packed input immutable across routes and repetitions");
        }
    }
    ++cases;
}

void check_rejections(bool expect_supported) {
    std::vector<std::int8_t> queries(2 * 37, 3), database(3 * 39, -7);
    std::vector<std::int32_t> output(2 * 6 + 2, kSentinel);
    const auto query_copy = queries, database_copy = database;
    const auto output_copy = output;
    const Problem valid{queries.data(), database.data(), output.data() + 1, 2, 3, 32, 37, 39, 6};
    const auto limit = static_cast<std::size_t>(std::numeric_limits<std::ptrdiff_t>::max());
    const auto maximum = std::numeric_limits<std::size_t>::max();
    for (auto backend : {Backend::rvv_stock, Backend::rvv_batch4}) {
        const RunConfig config{backend, Metric::inner_product, PackMode::none};
        const auto reject = [&](const Problem& p, const RunConfig& c, Status expected) {
            TimingBreakdown timing{7, 11, 13};
            check(run(p, c, &timing) == expected, "row-major rejected status");
            check(timing_is_zero(timing), "row-major rejection resets timings");
            check(output == output_copy, "row-major rejection preserves all output bytes");
            ++rejected_calls;
        };
        Problem p = valid; p.queries = nullptr; reject(p, config, Status::invalid_argument);
        p = valid; p.database = nullptr; reject(p, config, Status::invalid_argument);
        p = valid; p.scores = nullptr; reject(p, config, Status::invalid_argument);
        p = valid; p.nq = 0; reject(p, config, Status::invalid_argument);
        p = valid; p.nb = 0; reject(p, config, Status::invalid_argument);
        p = valid; p.dim = 0; reject(p, config, Status::invalid_argument);
        p = valid; p.query_stride = 31; reject(p, config, Status::invalid_argument);
        p = valid; p.database_stride = 31; reject(p, config, Status::invalid_argument);
        p = valid; p.score_stride = 2; reject(p, config, Status::invalid_argument);
        p = valid; p.nq = maximum; reject(p, config, Status::invalid_argument);
        p = valid; p.nb = maximum; reject(p, config, Status::invalid_argument);
        p = valid; p.query_stride = maximum; reject(p, config, Status::invalid_argument);
        p = valid; p.database_stride = maximum; reject(p, config, Status::invalid_argument);
        p = valid; p.score_stride = limit; reject(p, config, Status::invalid_argument);
        p = valid; p.dim = p.query_stride = p.database_stride = 131072;
        reject(p, config, Status::invalid_argument);
        reject(valid, {backend, Metric::l2, PackMode::none}, Status::unsupported);
        reject(valid, {backend, Metric::inner_product, PackMode::online_pack}, Status::unsupported);
        reject(valid, {backend, Metric::inner_product, PackMode::prepacked}, Status::unsupported);
        check(run(valid, config, nullptr) == Status::invalid_argument, "null row-major timing");
        check(output == output_copy, "null row-major timing preserves output");
        ++rejected_calls;
        const auto domain_status = expect_supported ? Status::ok : Status::unsupported;
        check(validate(valid, config) == domain_status, "new backend domain guard");
        check(validate(valid, {Backend::rvv, Metric::inner_product, PackMode::none}) == domain_status,
              "same domain as legacy RVV");
        if (!expect_supported) reject(valid, config, Status::unsupported);
    }

    PackedDatabase packed;
    std::uint64_t prepare_ns = 0;
    check(prepare_database(database.data(), 3, 32, 39, packed, &prepare_ns) == Status::ok,
          "prepare for rejection checks");
    const std::vector<std::int8_t> packed_copy(packed.data(), packed.data() + packed.bytes());
    const auto reject_packed = [&](const std::int8_t* q, std::size_t nq, std::size_t qs,
                                   std::int32_t* out, std::size_t ss,
                                   const PackedDatabase& db, Status expected) {
        TimingBreakdown timing{7, 11, 13};
        check(run_prepacked_rvv(q, nq, qs, out, ss, db, &timing) == expected,
              "packed rejected status");
        check(timing_is_zero(timing), "packed rejection resets timings");
        check(output == output_copy, "packed rejection preserves all output bytes");
        check(queries == query_copy && database == database_copy, "rejections preserve inputs");
        check(std::equal(packed_copy.begin(), packed_copy.end(), packed.data()),
              "rejections preserve packed bytes");
        ++rejected_calls;
    };
    reject_packed(nullptr, 2, 37, valid.scores, 6, packed, Status::invalid_argument);
    reject_packed(valid.queries, 0, 37, valid.scores, 6, packed, Status::invalid_argument);
    reject_packed(valid.queries, 2, 31, valid.scores, 6, packed, Status::invalid_argument);
    reject_packed(valid.queries, 2, 37, nullptr, 6, packed, Status::invalid_argument);
    reject_packed(valid.queries, 2, 37, valid.scores, 2, packed, Status::invalid_argument);
    reject_packed(valid.queries, maximum, 37, valid.scores, 6, packed, Status::invalid_argument);
    reject_packed(valid.queries, 2, maximum, valid.scores, 6, packed, Status::invalid_argument);
    reject_packed(valid.queries, 2, 37, valid.scores, limit, packed, Status::invalid_argument);
    PackedDatabase empty;
    reject_packed(valid.queries, 2, 37, valid.scores, 6, empty, Status::invalid_argument);
    check(run_prepacked_rvv(valid.queries, 2, 37, valid.scores, 6, packed, nullptr) ==
          Status::invalid_argument, "null packed timing");
    check(output == output_copy, "null packed timing preserves output");
    ++rejected_calls;
    check(validate(valid, {Backend::ime, Metric::inner_product, PackMode::online_pack}) ==
          (expect_supported ? Status::ok : Status::unsupported), "same domain as IME");
    if (!expect_supported)
        reject_packed(valid.queries, 2, 37, valid.scores, 6, packed, Status::unsupported);
    for (auto invalid_dim : {0U, 31U, 131072U}) {
        prepare_ns = 19;
        check(prepare_database(database.data(), 3, invalid_dim, invalid_dim, packed, &prepare_ns) ==
              Status::invalid_argument, "prepare rejects invalid dimension");
        check(prepare_ns == 0, "failed preparation resets timing");
        check(std::equal(packed_copy.begin(), packed_copy.end(), packed.data()),
              "failed preparation preserves existing packed object");
    }
    PackedDatabase moved = std::move(packed);
    TimingBreakdown timing{7, 11, 13};
    check(run_prepacked_rvv(valid.queries, 2, 37, valid.scores, 6, packed, &timing) ==
          Status::invalid_argument, "reject moved-from packed object");
    check(timing_is_zero(timing) && output == output_copy, "moved-from rejection has no effects");
    check(std::equal(packed_copy.begin(), packed_copy.end(), moved.data()), "move preserves bytes");
    moved.reset();
    timing = {7, 11, 13};
    check(run_prepacked_rvv(valid.queries, 2, 37, valid.scores, 6, moved, &timing) ==
          Status::invalid_argument, "reject reset packed object");
    check(timing_is_zero(timing) && output == output_copy, "reset rejection has no effects");
    check(queries == query_copy && database == database_copy, "all rejections preserve inputs");
    rejected_calls += 2;
}
}  // namespace

int main(int argc, char** argv) {
    try {
        const bool unsupported = argc == 2 && std::string_view(argv[1]) == "--expect-unsupported";
        if (argc != 1 && !unsupported) {
            std::cerr << "usage: test_strong_rvv [--expect-unsupported]\n";
            return 1;
        }
        check_rejections(!unsupported);
        if (!unsupported) {
            for (auto dim : {32U, 64U, 96U, 128U, 384U, 768U})
                for (auto nq : {1U, 3U, 4U, 5U})
                    for (auto nb : {1U, 3U, 4U, 5U, 31U, 32U, 33U, 65U})
                        run_case(nq, nb, dim, 6);
            for (int pattern = 0; pattern <= 5; ++pattern)
                run_case(5, 33, 768, pattern);
            run_case(2, 2, 96, 6);
            run_case(6, 6, 384, 6);
            for (int pattern : {2, 3, 4, 5})
                run_case(5, 33, 131040, pattern);
            // Exercise row-major VL tails independently of the packed K32 contract.
            for (auto dim : {1U, 31U, 63U, 127U, 129U, 191U, 255U, 257U, 511U, 513U, 131071U})
                run_case(5, 5, dim, dim == 131071 ? 2 : 6, false);
        }
        std::cout << "{\"test\":\"strong_rvv\",\"expect_supported\":"
                  << (unsupported ? "false" : "true") << ",\"cases\":" << cases
                  << ",\"reuse_rounds\":2,\"scores_checked\":" << scores_checked
                  << ",\"rejected_calls\":" << rejected_calls << ",\"failures\":0}\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
