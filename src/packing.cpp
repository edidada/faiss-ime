#include "vector_ime/packing.h"

#include <cstring>
#include <limits>

namespace vector_ime {
namespace {

constexpr std::size_t kNTile = 32;
constexpr std::size_t kKTile = 32;

bool multiply_overflows(std::size_t left, std::size_t right) {
    return right != 0 && left > std::numeric_limits<std::size_t>::max() / right;
}

}  // namespace

Status packed_n32_k32_size(std::size_t nb, std::size_t dim, std::size_t* bytes) {
    if (bytes == nullptr || nb == 0 || dim == 0 || dim % kKTile != 0 ||
        nb > std::numeric_limits<std::size_t>::max() - (kNTile - 1)) {
        return Status::invalid_argument;
    }
    const std::size_t tile_count = (nb + kNTile - 1) / kNTile;
    if (multiply_overflows(tile_count, kNTile) ||
        multiply_overflows(tile_count * kNTile, dim)) {
        return Status::invalid_argument;
    }
    *bytes = tile_count * kNTile * dim;
    return Status::ok;
}

Status pack_database_n32_k32(
    const std::int8_t* database,
    std::size_t nb,
    std::size_t dim,
    std::size_t database_stride,
    std::int8_t* packed,
    std::size_t packed_bytes) {
    std::size_t required_bytes = 0;
    if (database == nullptr || packed == nullptr || database_stride < dim ||
        multiply_overflows(nb, database_stride) ||
        packed_n32_k32_size(nb, dim, &required_bytes) != Status::ok ||
        packed_bytes < required_bytes) {
        return Status::invalid_argument;
    }

    const std::size_t tile_count = (nb + kNTile - 1) / kNTile;
    for (std::size_t tile = 0; tile < tile_count; ++tile) {
        const std::size_t first_row = tile * kNTile;
        const std::size_t rows =
            first_row + kNTile <= nb ? kNTile : nb - first_row;
        std::int8_t* packed_tile = packed + tile * kNTile * dim;
        for (std::size_t k0 = 0; k0 < dim; k0 += kKTile) {
            for (std::size_t row = 0; row < rows; ++row) {
                std::memcpy(
                    packed_tile + k0 * kNTile + row * kKTile,
                    database + (first_row + row) * database_stride + k0,
                    kKTile);
            }
            if (rows < kNTile) {
                std::memset(
                    packed_tile + k0 * kNTile + rows * kKTile,
                    0,
                    (kNTile - rows) * kKTile);
            }
        }
    }
    return Status::ok;
}

}  // namespace vector_ime
