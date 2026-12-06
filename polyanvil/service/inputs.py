from polyanvil.algebra.errors import InputError
from polyanvil.algebra.poly import parse, MAX_DEGREE


def object_fields(obj, expected):
    if not isinstance(obj, dict) or set(obj) != set(expected):
        raise InputError('请求字段必须为 ' + '、'.join(expected))


def poly_fields(field, data, *names):
    object_fields(data, names)
    return {name: parse(field, data[name]) for name in names}


def scalars(field, values):
    if not isinstance(values, list) or not 1 <= len(values) <= 128:
        raise InputError('须提供 1 至 128 个坐标')
    return tuple(field.scalar(x) for x in values)


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise InputError(f'整数必须在 {low} 至 {high} 之间')
    return value


def degree_bound(value):
    if type(value) is not int or not 0 <= value <= MAX_DEGREE:
        raise InputError('次数上限必须是 0 至 128 之间的整数')
    return value


def degree_bound(value):
    if type(value) is not int or not 0 <= value <= MAX_DEGREE:
        raise InputError('次数上限必须是 0 至 128 之间的整数')
    return value
