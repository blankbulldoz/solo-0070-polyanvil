from dataclasses import dataclass
from math import isqrt
from .errors import InputError

@dataclass(frozen=True)
class Field:
    p: int

    def __post_init__(self):
        if type(self.p) is not int or not 2 <= self.p <= 1009:
            raise InputError('特征必须是 2 至 1009 之间的素数')
        if any(self.p % n == 0 for n in range(2, isqrt(self.p) + 1)):
            raise InputError('域特征必须是素数')

    def scalar(self, value):
        if type(value) is not int:
            raise InputError('系数与坐标必须是整数')
        return value % self.p

    def inverse(self, value):
        value = self.scalar(value)
        if value == 0:
            raise InputError('零没有乘法逆元')
        return pow(value, -1, self.p)
