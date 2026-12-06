from .computation import Computation
from .errors import InputError
from .poly import trim


class Division(Computation):
    """带余除法的计算状态：每步消去余式的当前最高项。

    提供 trace 时逐次记录消项（直接带余除法的公开证据）；内部
    调用不传 trace，同样的实现不构造任何过程记录。
    """

    def __init__(self, field, dividend, divisor):
        if not divisor:
            raise InputError('除式不能为零多项式')
        self.field = field
        self.divisor = divisor
        self.remainder = list(dividend)
        self.quotient = [0] * max(0, len(self.remainder) - len(divisor) + 1)
        self.inverse = field.inverse(divisor[-1])

    @property
    def done(self):
        return len(self.remainder) < len(self.divisor)

    def step(self, trace=None):
        power_offset = len(self.remainder) - len(self.divisor)
        factor = self.remainder[-1] * self.inverse % self.field.p
        self.quotient[power_offset] = factor
        for j, value in enumerate(self.divisor):
            self.remainder[j + power_offset] = (self.remainder[j + power_offset] - factor * value) % self.field.p
        self.remainder = list(trim(self.remainder))
        if trace is not None:
            trace.record({'power_offset': power_offset, 'factor': factor,
                          'remaining_degree': len(self.remainder) - 1})

    def result(self):
        return trim(self.quotient), tuple(self.remainder)


def divide(field, dividend, divisor, trace=None):
    """带余除法：返回商与余式；提供 trace 时同时收集逐次消项。"""
    return Division(field, dividend, divisor).run(trace)
