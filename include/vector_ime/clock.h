#pragma once
#include <chrono>
#include <ctime>
#include <stdexcept>
namespace vector_ime {
struct RawClock {
    using duration = std::chrono::nanoseconds;
    using rep = duration::rep;
    using period = duration::period;
    using time_point = std::chrono::time_point<RawClock>;
    static constexpr bool is_steady = true;
    static time_point now() {
        timespec stamp{};
        if (clock_gettime(CLOCK_MONOTONIC_RAW, &stamp) != 0)
            throw std::runtime_error("CLOCK_MONOTONIC_RAW unavailable");
        return time_point(duration(static_cast<rep>(stamp.tv_sec)*1000000000 + stamp.tv_nsec));
    }
};
}
