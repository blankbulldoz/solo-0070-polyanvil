from .add import combine, scale
from .computation import Computation
from .evaluate import evaluate
from .multiply import multiply


class Interpolation(Computation):
    """点值插值的计算状态：逐点修正结果并推进基多项式。

    提供 trace 时记录每点的修正量、当前多项式与基；内部调用不
    传 trace，同样的实现不构造任何过程记录。
    """

    def __init__(self, field, points):
        self.field = field
        self.points = points
        self.poly, self.basis = (), (1,)
        self.index = 0

    @property
    def done(self):
        return self.index >= len(self.points)

    def step(self, trace=None):
        x, y = self.points[self.index]
        self.index += 1
        discrepancy = (y - evaluate(self.field, self.poly, x)) % self.field.p
        denominator = evaluate(self.field, self.basis, x)
        correction = discrepancy * self.field.inverse(denominator) % self.field.p
        self.poly = combine(self.field, self.poly, scale(self.field, self.basis, correction))
        self.basis = multiply(self.field, self.basis, ((-x) % self.field.p, 1))
        if trace is not None:
            trace.record({'x': x, 'correction': correction,
                          'polynomial': self.poly, 'basis': self.basis})

    def result(self):
        return self.poly


def interpolate(field, points, trace=None):
    """点值插值：返回插值多项式；提供 trace 时收集每点修正。"""
    return Interpolation(field, points).run(trace)
