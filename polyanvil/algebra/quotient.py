from .divide import divide
from .multiply import multiply
from .errors import InputError


class QuotientRing:
    def __init__(self, field, modulus):
        if len(modulus) < 2:
            raise InputError('模多项式次数必须为正')
        self.field = field
        self.modulus = modulus

    def reduce(self, value):
        return divide(self.field, value, self.modulus)[1]

    def multiply(self, left, right):
        return self.reduce(multiply(self.field, left, right))
