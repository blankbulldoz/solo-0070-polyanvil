from polyanvil.algebra.divide import divide
from polyanvil.algebra.multiply import multiply
from polyanvil.algebra.add import combine
from polyanvil.service.inputs import poly_fields


def division(field, raw):
    args = poly_fields(field, raw, 'a', 'b')
    a, b = args['a'], args['b']
    q, r, steps = divide(field, a, b)
    return args, {'quotient': q, 'remainder': r, 'steps': steps,
                  'identity': combine(field, multiply(field, b, q), r) == a,
                  'remainder_bound': len(r) < len(b)}
