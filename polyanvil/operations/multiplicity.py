from polyanvil.algebra.derivative import differentiate
from polyanvil.algebra.gcd import extended
from polyanvil.algebra.poly import parse
from polyanvil.service.inputs import object_fields


def multiplicity(field, raw):
    object_fields(raw, ('poly',))
    poly = parse(field, raw['poly'])
    derivative = differentiate(field, poly)
    common, _, _, _ = extended(field, poly, derivative)
    if not poly:
        status = 'zero'
    elif len(poly) == 1:
        status = 'constant'
    elif not derivative:
        status = 'inseparable'
    elif common == (1,):
        status = 'squarefree'
    else:
        status = 'repeated'
    return {'poly': poly}, {'derivative': derivative, 'common': common, 'status': status}
