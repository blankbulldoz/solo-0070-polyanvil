from .divide import divide
from .multiply import multiply
from .errors import InputError


class QuotientRing:
    """余式环：模归约与环内乘法，自身即一个证据调用范围。

    构造时提供 trace，则每次归约的逐次消项都进入该范围；否则
    内部归约不构造任何过程记录。环由单次计算持有，交错计算各自
    使用自己的环，证据互不混入。
    """

    def __init__(self, field, modulus, trace=None):
        if len(modulus) < 2:
            raise InputError('模多项式次数必须为正')
        self.field = field
        self.modulus = modulus
        self.trace = trace

    def reduce(self, value):
        return divide(self.field, value, self.modulus, self.trace)[1]

    def multiply(self, left, right):
        return self.reduce(multiply(self.field, left, right))
