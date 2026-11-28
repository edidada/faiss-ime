#pragma once

#include "vector_ime/kernel_api.h"

#include <cstddef>
#include <cstdint>

namespace vector_ime {

Status packed_n32_k32_size(std::size_t nb, std::size_t dim, std::size_t* bytes);

Status pack_database_n32_k32(
    const std::int8_t* database,
    std::size_t nb,
    std::size_t dim,
    std::size_t database_stride,
    std::int8_t* packed,
    std::size_t packed_bytes);

}  // namespace vector_ime
