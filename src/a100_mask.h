#pragma once
#include <sched.h>

namespace vector_ime::detail {
// Caller retains the nonempty and current-CPU/VLEN checks. Check the entire
// cpu_set_t: a high out-of-domain bit must not be lost by narrowing to CPU0..15.
inline bool mask_subset_a100_words(const cpu_set_t& allowed) {
    cpu_set_t domain, intersection;
    CPU_ZERO(&domain);
    for(int cpu=8;cpu<=15;++cpu)CPU_SET(cpu,&domain);
    CPU_AND(&intersection,&allowed,&domain);
    return CPU_EQUAL(&intersection,&allowed);
}
}
