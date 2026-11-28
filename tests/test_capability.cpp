#include "vector_ime/kernel_api.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <string_view>

namespace {

using vector_ime::Backend;
using vector_ime::Metric;
using vector_ime::PackMode;
using vector_ime::Problem;
using vector_ime::RunConfig;
using vector_ime::Status;
using vector_ime::TimingBreakdown;

int failures = 0;

void expect_status(Status actual, Status expected, std::string_view name) {
    if (actual != expected) {
        std::cerr << name << ": expected " << static_cast<int>(expected) << ", got "
                  << static_cast<int>(actual) << '\n';
        ++failures;
    }
}

}  // namespace

int main(int argc, char** argv) {
    std::array<std::int8_t, 32> query{};
    std::array<std::int8_t, 32> database{};
    std::array<std::int32_t, 1> scores{};
    Problem valid{query.data(), database.data(), scores.data(), 1, 1, 32, 32, 32, 1};
    const RunConfig ime_ip{Backend::ime, Metric::inner_product, PackMode::online_pack};

    Problem invalid = valid;
    invalid.queries = nullptr;
    expect_status(vector_ime::validate(invalid, ime_ip), Status::invalid_argument, "null query");

    invalid = valid;
    invalid.dim = 31;
    expect_status(vector_ime::validate(invalid, ime_ip), Status::invalid_argument, "dim tail");

    invalid = valid;
    invalid.nq = std::numeric_limits<std::size_t>::max();
    expect_status(vector_ime::validate(invalid, ime_ip), Status::invalid_argument, "size overflow");

    const RunConfig ime_l2{Backend::ime, Metric::l2, PackMode::online_pack};
    expect_status(vector_ime::validate(valid, ime_l2), Status::unsupported, "L2 route");

    invalid = valid;
    invalid.dim = 131072;
    invalid.query_stride = invalid.dim;
    invalid.database_stride = invalid.dim;
    expect_status(
        vector_ime::validate(invalid, ime_ip), Status::invalid_argument, "int32 overflow");

    const bool expect_supported =
        argc == 2 && std::string_view(argv[1]) == "--expect-ime-supported";
    expect_status(
        vector_ime::validate(valid, ime_ip),
        expect_supported ? Status::ok : Status::unsupported,
        expect_supported ? "A100 IME capability" : "unprobed IME capability");

    TimingBreakdown timing{1, 1, 1};
    expect_status(
        vector_ime::run(valid, ime_ip, &timing),
        expect_supported ? Status::ok : Status::unsupported,
        "online IME execution");
    if (expect_supported && scores[0] != 0) {
        std::cerr << "zero query must produce zero score\n";
        ++failures;
    }
    if (!expect_supported && (timing.pack_ns != 0 || timing.kernel_ns != 0 || timing.launch_sync_ns != 0)) {
        std::cerr << "unsupported run must zero timing output\n";
        ++failures;
    }

    const RunConfig prepacked{Backend::ime, Metric::inner_product, PackMode::prepacked};
    scores[0] = 12345;
    expect_status(vector_ime::run(valid, prepacked, &timing), Status::unsupported, "prepacked deferred");
    if (scores[0] != 12345) {
        std::cerr << "unsupported route modified output\n";
        ++failures;
    }
    invalid = valid;
    invalid.score_stride = static_cast<std::size_t>(std::numeric_limits<std::ptrdiff_t>::max());
    expect_status(vector_ime::validate(invalid, ime_ip), Status::invalid_argument, "score byte overflow");
    std::cout << "{\"test\":\"capability\",\"expect_a100\":"
              << (expect_supported ? "true" : "false") << ",\"failures\":" << failures << "}\n";

    return failures == 0 ? EXIT_SUCCESS : EXIT_FAILURE;
}
