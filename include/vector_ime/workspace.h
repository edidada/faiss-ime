#pragma once
#include "vector_ime/kernel_api.h"

namespace vector_ime {
// Experimental caller-owned database workspace. All buffers must be disjoint;
// workspace is 128-byte aligned and sized by packed_n32_k32_size(). Every call
// repacks the current database. There is no caching or index lifecycle policy.
Status run_ime_workspace(const Problem& problem, std::int8_t* workspace,
                         std::size_t workspace_bytes, TimingBreakdown* timing);
}
