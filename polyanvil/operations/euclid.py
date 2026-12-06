from polyanvil.algebra.gcd import extended
from polyanvil.algebra.multiply import multiply
from polyanvil.algebra.add import combine
from polyanvil.algebra.divide import divide
from polyanvil.algebra.trace import Trace
from polyanvil.service.inputs import poly_fields


def euclid(field, raw):
    args = poly_fields(field, raw, 'a', 'b')
    a, b = args['a'], args['b']
    trace = Trace()
    gcd, u, v = extended(field, a, b, trace)
    return args, {'gcd': gcd, 'u': u, 'v': v, 'steps': trace.entries,
                  'combination': combine(field, multiply(field,a,u), multiply(field,b,v)) == gcd,
                  'divides': (not a and not b) if not gcd else not divide(field,a,gcd)[1] and not divide(field,b,gcd)[1]}
