from .errors import InputError

MAX_DEGREE = 128


def trim(values):
    result = list(values)
    while result and result[-1] == 0:
        result.pop()
    return tuple(result)


def parse(field, values):
    if not isinstance(values, list) or len(values) > MAX_DEGREE + 1:
        raise InputError('系数须为低次到高次的整数数组，次数不超过 128')
    return trim(field.scalar(value) for value in values)


def degree(poly):
    return len(poly) - 1


def monomial(coefficient, power):
    return (0,) * power + (coefficient,) if coefficient else ()
