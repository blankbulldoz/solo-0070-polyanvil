from .add import combine
from .computation import Computation
from .divide import divide
from .gcd import extended
from .multiply import multiply
from .errors import InputError


class Merge(Computation):
    """互素模合并的计算状态：按规范输入顺序逐条并入模约束。

    公开证据只记录合并层的模、余式与修正量；每步内部的扩展公因
    式与带余除法不进入任何证据范围，不构造未公开的过程记录。
    """

    def __init__(self, field, entries):
        self.field = field
        self.entries = entries
        self.modulus, self.residue = (1,), ()
        self.index = 0

    @property
    def done(self):
        return self.index >= len(self.entries)

    def step(self, trace=None):
        next_modulus, residue = self.entries[self.index]
        self.index += 1
        gcd, u, _ = extended(self.field, self.modulus, next_modulus)
        if gcd != (1,):
            raise InputError('互素合并要求各模多项式两两互素')
        correction = divide(self.field, multiply(self.field, u, combine(self.field, residue, self.residue, -1)),
                            next_modulus)[1]
        self.residue = combine(self.field, self.residue, multiply(self.field, self.modulus, correction))
        self.modulus = multiply(self.field, self.modulus, next_modulus)
        if trace is not None:
            trace.record({'modulus': self.modulus, 'residue': self.residue,
                          'correction': correction})

    def result(self):
        return self.modulus, self.residue


def merge(field, entries, trace=None):
    """互素模合并：返回合并模与余式；trace 只收集合并层记录。"""
    return Merge(field, entries).run(trace)
