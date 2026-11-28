"""Shape contracts for the resumable strong-RVV formal matrix."""
import itertools

DIMS = (32, 96, 128, 384, 768, 1024, 1536)
MAP_M = (1, 2, 4, 8, 16, 32, 64)
NBS = (8, 32, 128, 512, 2048, 8192)
HIGH_DIMS = (32, 128, 768)
HIGH_M = (128, 256, 1024)
HIGH_NBS = (32, 512, 8192)
WORK_CAP = 1536 * 64 * 8192


def need(condition, message):
    if not condition:
        raise ValueError(message)


def validate_shape(shape):
    need(type(shape) in (tuple, list) and len(shape) == 3, "shape triple")
    d, m, n = shape
    need(all(type(value) is int for value in shape), "integer shape")
    need(0 < d <= 1536 and d % 32 == 0, "dimension contract")
    need(0 < m <= 1024 and 0 < n <= 8192, "M/N contract")
    return (d, m, n)


def map_shapes():
    dense = list(itertools.product(DIMS, MAP_M, NBS))
    high = [shape for shape in itertools.product(HIGH_DIMS, HIGH_M, HIGH_NBS)
            if shape[0] * shape[1] * shape[2] <= WORK_CAP]
    result = sorted(set(dense + high))
    need(len(dense) == 294 and len(high) == 24 and len(result) == 318,
         "registered map coverage")
    return result


def budget_shapes():
    return [
        (768, 64, 8192),
        (1536, 64, 8192),
        (128, 1024, 512),
        (768, 128, 8192),
    ]


def load_confirm_shapes(value):
    need(type(value) is list and value, "non-empty confirm shape list")
    shapes = [validate_shape(shape) for shape in value]
    need(len(set(shapes)) == len(shapes), "duplicate confirm shape")
    need(6 <= len(shapes) <= 30, "confirm shape count must be 6..30")
    return shapes


def protocol(mode):
    if mode == "budget":
        return budget_shapes(), 1, 3, 1
    if mode == "map":
        return map_shapes(), 1, 5, 1
    if mode == "confirm":
        return None, 5, 30, 5
    raise ValueError("unknown mode")


def timeout_for(shape, mode):
    work = shape[0] * shape[1] * shape[2]
    if mode == "confirm":
        if work > WORK_CAP:
            return 3600
        if work > WORK_CAP // 4:
            return 1800
        return 900
    if work > WORK_CAP:
        return 900
    if work > WORK_CAP // 4:
        return 600
    return 300
