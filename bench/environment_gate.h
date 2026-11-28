#pragma once
#include "telemetry.h"
#include <stdexcept>

// Protocol stop policy, not a hardware temperature specification.
inline void check_environment(const bench_telemetry::Environment& env) {
    if(env.frequency_khz!=1800000)
        throw std::runtime_error("frequency stop gate: "+bench_telemetry::json(env));
    for(const auto& z:env.thermal_zones)
        if(z.temperature_millic && *z.temperature_millic>=85000)
            throw std::runtime_error("experiment thermal stop gate: "+bench_telemetry::json(env));
}
