"""广义模综合的请求规范化：字段形状、预算别名与约束上限。

代数规范化（系数归约、首一化、余式归约）位于
``polyanvil.algebra.union``；本模块只负责 HTTP/服务请求形状与预算参数。
"""

from polyanvil.algebra.errors import InputError
from polyanvil.algebra.union import MAX_CONSTRAINTS

# 预算参数允许的名称；规范凭证只保留 division_budget 一个键。
BUDGET_KEYS = ('division_budget', 'budget', 'division_steps_budget', 'max_division_steps')


def parse_union_request(raw):
    """校验综合请求，返回规范参数 ``{'constraints': [...], 'division_budget': int|None}``。

    约束条目保持调用方顺序（下标即原始位置），不做排序或去重；
    每项模次数不超过 128 由 ``polyanvil.algebra.poly.parse`` 强制，
    全部模次数之和不设上限（最终公共模次数另作 ≤128 容量校验）。
    """
    if not isinstance(raw, dict):
        raise InputError('计算参数必须是 JSON 对象')
    unknown = set(raw) - {'constraints', *BUDGET_KEYS}
    if unknown:
        raise InputError('请求含未知字段：' + '、'.join(sorted(unknown)))
    if 'constraints' not in raw:
        raise InputError('请求字段必须包含 constraints')
    raw_constraints = raw['constraints']
    if not isinstance(raw_constraints, list) or not 1 <= len(raw_constraints) <= MAX_CONSTRAINTS:
        raise InputError(f'须提供 1 至 {MAX_CONSTRAINTS} 项模约束（每项模次数不超过 128）')

    provided = {key: raw[key] for key in BUDGET_KEYS
                if key in raw and raw[key] is not None}
    if len(provided) > 1:
        raise InputError('除法预算只能通过 division_budget 给出，不要同时使用多个预算别名')
    budget = None
    if provided:
        value = next(iter(provided.values()))
        if type(value) is not int or isinstance(value, bool) or value < 0:
            raise InputError('division_budget 须为非负整数（除法消项步数上限），或 null 表示不限')
        budget = value
    return {'constraints': raw_constraints, 'division_budget': budget}, budget
