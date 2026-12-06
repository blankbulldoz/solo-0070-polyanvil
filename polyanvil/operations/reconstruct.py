from polyanvil.algebra.interpolate import interpolate
from polyanvil.algebra.evaluate import evaluate
from polyanvil.algebra.poly import MAX_DEGREE
from polyanvil.algebra.robust import (
    solve_bounded,
    DEFAULT_TICK_LIMIT,
    MIN_TICK_LIMIT,
    MAX_TICK_LIMIT,
)
from polyanvil.algebra.errors import InputError
from polyanvil.service.inputs import object_fields, integer
from polyanvil.service.points import points

ROBUST_KEYS = {'points', 'max_degree', 'max_errors', 'budget_ticks'}


def _optional_integer(raw, key, low, high):
    if key not in raw:
        return None
    return integer(raw[key], low, high)


def reconstruction(field, raw):
    if not isinstance(raw, dict):
        raise InputError('插值参数必须是 JSON 对象')

    # 不填任何限制：保持原有“每个观测都正确、互异坐标、次数严格小于点数”
    # 的点值插值语义，结果结构与过程证据完全不变。
    if set(raw) == {'points'}:
        object_fields(raw, ('points',))
        data = points(field, raw['points'])
        poly, steps = interpolate(field, data)
        return {'points': data}, {
            'poly': poly,
            'steps': steps,
            'degree_bound': len(data) - 1,
            'matches': all(evaluate(field, poly, x) == y for x, y in data),
        }

    unknown = set(raw) - ROBUST_KEYS
    if unknown:
        raise InputError(
            '点值插值参数仅支持 points、max_degree（最高次数）、'
            'max_errors（允许错误点数）、budget_ticks（搜索预算）'
        )
    if 'points' not in raw:
        raise InputError('须提供 points 坐标对')

    data = points(field, raw['points'])
    n = len(data)

    max_degree = _optional_integer(raw, 'max_degree', 0, MAX_DEGREE)
    max_errors = _optional_integer(raw, 'max_errors', 0, n)
    budget_ticks = _optional_integer(raw, 'budget_ticks', MIN_TICK_LIMIT, MAX_TICK_LIMIT)

    # 稳健模式下的缺省：次数界沿用通常插值 n-1，错误预算为 0（即要求全对）。
    if max_degree is None:
        max_degree = n - 1
    if max_errors is None:
        max_errors = 0
    tick_limit = budget_ticks if budget_ticks is not None else DEFAULT_TICK_LIMIT

    result = solve_bounded(field, data, max_degree, max_errors, tick_limit)

    # 回写规范化后的请求参数；凭证的 request 由它密封，复算时按同一规范
    # 参数重执行，保证预算计数与结论逐位可复现。
    args = {'points': [[x, y] for x, y in data]}
    if 'max_degree' in raw:
        args['max_degree'] = max_degree
    if 'max_errors' in raw:
        args['max_errors'] = max_errors
    if 'budget_ticks' in raw:
        args['budget_ticks'] = budget_ticks
    return args, result
