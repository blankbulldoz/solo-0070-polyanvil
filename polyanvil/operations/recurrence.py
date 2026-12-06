"""递推关系恢复操作：请求规范化并调用代数分析。"""
from polyanvil.algebra.recurrence import (
    analyze_recurrence,
    MAX_ORDER,
    MAX_SEQUENCE_LENGTH,
    DEFAULT_BUDGET,
    MAX_BUDGET,
    MAX_TARGET,
)
from polyanvil.algebra.errors import InputError
from polyanvil.service.inputs import integer

REQUIRED_FIELDS = ('train', 'holdout', 'max_order')
OPTIONAL_FIELDS = ('target', 'budget')
ALLOWED_FIELDS = REQUIRED_FIELDS + OPTIONAL_FIELDS


def _sequence(field, value, name):
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_SEQUENCE_LENGTH:
        raise InputError(f'{name} 须为 1 至 {MAX_SEQUENCE_LENGTH} 个整数的数组')
    normalized = []
    for item in value:
        if type(item) is not int:
            raise InputError(f'{name} 的样本必须是整数')
        normalized.append(field.scalar(item))
    return tuple(normalized)


def recurrence(field, raw):
    if not isinstance(raw, dict):
        raise InputError('请求参数必须是对象')
    unknown = set(raw) - set(ALLOWED_FIELDS)
    missing = [name for name in REQUIRED_FIELDS if name not in raw]
    if unknown or missing:
        details = []
        if missing:
            details.append('缺少字段 ' + '、'.join(missing))
        if unknown:
            details.append('未知字段 ' + '、'.join(sorted(unknown)))
        raise InputError('递推恢复参数字段为 train、holdout、max_order（必填）'
                          '与 target、budget（可选）；' + '；'.join(details))

    train = _sequence(field, raw['train'], 'train')
    holdout = _sequence(field, raw['holdout'], 'holdout')
    max_order = integer(raw['max_order'], 1, MAX_ORDER)

    target = None
    if raw.get('target') is not None:
        target = integer(raw['target'], 0, MAX_TARGET)
        if target < len(train) + len(holdout):
            raise InputError('target 是待预测的绝对序列下标，必须不小于训练前缀与留出段的样本总数 '
                             f'{len(train) + len(holdout)}（即落在已观测段之后）')

    budget = DEFAULT_BUDGET
    if raw.get('budget') is not None:
        budget = integer(raw['budget'], 1, MAX_BUDGET)

    arguments = {
        'train': list(train),
        'holdout': list(holdout),
        'max_order': max_order,
        'target': target,
        'budget': budget,
    }
    result = analyze_recurrence(field, train, holdout, max_order,
                               target=target, budget=budget)
    return arguments, result
