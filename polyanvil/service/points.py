from polyanvil.algebra.errors import InputError
from polyanvil.algebra.poly import MAX_DEGREE


def points(field, values):
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_DEGREE:
        raise InputError('须提供 1 至 128 个坐标对')
    seen = {}
    for pair in values:
        if not isinstance(pair, list) or len(pair) != 2:
            raise InputError('每个坐标对必须含横坐标和值')
        x, y = map(field.scalar, pair)
        if x in seen:
            raise InputError('归约后的横坐标必须互异')
        seen[x] = y
    return tuple(sorted(seen.items()))
