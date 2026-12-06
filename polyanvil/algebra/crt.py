from .add import combine
from .multiply import multiply
from .divide import divide
from .gcd import extended
from .errors import InputError
# 共享非平凡因子的广义综合入口（独立实现，见 union.py）；此处再导出以便从
# 原模综合锚点统一导入。原互素合并 merge 的行为与凭证保持不变。
from .union import solve_constraints as merge_general  # noqa: F401


def merge(field, entries):
    modulus, result = (1,), ()
    history = []
    for next_modulus, residue in entries:
        gcd, u, _, _ = extended(field, modulus, next_modulus)
        if gcd != (1,):
            raise InputError('互素合并要求各模多项式两两互素')
        correction = divide(field, multiply(field, u, combine(field, residue, result, -1)), next_modulus)[1]
        result = combine(field, result, multiply(field, modulus, correction))
        modulus = multiply(field, modulus, next_modulus)
        history.append({'modulus': modulus, 'residue': result, 'correction': correction})
    return modulus, result, history
