from polyanvil.algebra.add import combine
from polyanvil.algebra.multiply import multiply
from polyanvil.service.inputs import poly_fields


def arithmetic(field, raw):
    args = poly_fields(field, raw, 'a', 'b')
    a, b = args['a'], args['b']
    return args, {'sum': combine(field,a,b), 'difference': combine(field,a,b,-1), 'product': multiply(field,a,b)}
