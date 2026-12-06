from .computation import Computation


class Power(Computation):
    """余式幂的计算状态：按指数的二进制位逐位平方、择位乘底。

    公开证据只记录每个二进制前缀的余式；环内归约是否留记录由
    环自己的范围决定，本层不为未公开的内部过程分配记录。
    """

    def __init__(self, ring, base, exponent):
        self.ring = ring
        self.residue = ring.reduce((1,))
        self.base = ring.reduce(base)
        self.bits = bin(exponent)[2:] if exponent else ''
        self.index = 0

    @property
    def done(self):
        return self.index >= len(self.bits)

    def step(self, trace=None):
        bit = self.bits[self.index]
        self.index += 1
        self.residue = self.ring.multiply(self.residue, self.residue)
        if bit == '1':
            self.residue = self.ring.multiply(self.residue, self.base)
        if trace is not None:
            trace.record({'bit': int(bit), 'residue': self.residue})

    def result(self):
        return self.residue


def modular_power(ring, base, exponent, trace=None):
    """余式幂：返回底数的幂余式；trace 只收集二进制前缀余式。"""
    return Power(ring, base, exponent).run(trace)
