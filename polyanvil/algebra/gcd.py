from .add import combine, scale
from .computation import Computation
from .divide import divide
from .multiply import multiply


class Euclid(Computation):
    """扩展公因式的计算状态：每轮一次带余除法并更新组合系数。

    提供 trace 时每轮记录商与余式，该轮除法的逐次消项收进独立
    的子范围并嵌套并入——复合计算自己的证据边界。内部调用（互素
    合并、重因子判定）不传 trace，不为未公开的过程分配记录。
    """

    def __init__(self, field, a, b):
        self.field = field
        self.left, self.right = a, b
        self.s0, self.s1 = (1,), ()
        self.t0, self.t1 = (), (1,)

    @property
    def done(self):
        return not self.right

    def step(self, trace=None):
        round_trace = trace.child() if trace is not None else None
        quotient, remainder = divide(self.field, self.left, self.right, round_trace)
        if trace is not None:
            trace.record({'quotient': quotient, 'remainder': remainder,
                          'steps': round_trace.entries})
        self.left, self.right = self.right, remainder
        self.s0, self.s1 = self.s1, combine(self.field, self.s0, multiply(self.field, quotient, self.s1), -1)
        self.t0, self.t1 = self.t1, combine(self.field, self.t0, multiply(self.field, quotient, self.t1), -1)

    def result(self):
        if not self.left:
            return (), (), ()
        inverse = self.field.inverse(self.left[-1])
        return (scale(self.field, self.left, inverse),
                scale(self.field, self.s0, inverse),
                scale(self.field, self.t0, inverse))


def extended(field, a, b, trace=None):
    """扩展公因式：返回首一公因式与组合系数；trace 收集各轮证据。"""
    return Euclid(field, a, b).run(trace)
