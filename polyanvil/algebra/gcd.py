from .add import combine, scale
from .divide import divide
from .multiply import multiply


def gcd(field, a, b):
    left, right = a, b
    while right:
        left, right = right, divide(field, left, right)[1]
    if not left:
        return ()
    return scale(field, left, field.inverse(left[-1]))


def extended(field, a, b):
    left, right = a, b
    s0, s1 = (1,), ()
    t0, t1 = (), (1,)
    history = []
    while right:
        q, r, steps = divide(field, left, right)
        history.append({'quotient': q, 'remainder': r, 'steps': steps})
        left, right = right, r
        s0, s1 = s1, combine(field, s0, multiply(field, q, s1), -1)
        t0, t1 = t1, combine(field, t0, multiply(field, q, t1), -1)
    if not left:
        return (), (), (), history
    inverse = field.inverse(left[-1])
    return scale(field, left, inverse), scale(field, s0, inverse), scale(field, t0, inverse), history
