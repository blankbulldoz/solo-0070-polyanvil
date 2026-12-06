from polyanvil.algebra.derivative import differentiate
from polyanvil.algebra.gcd import extended
from polyanvil.algebra.poly import parse
from polyanvil.service.inputs import object_fields


def multiplicity(field, raw):
    object_fields(raw, ('poly',))
    poly = parse(field, raw['poly'])
    derivative = differentiate(field, poly)
    # 重因子判定只需要公因式本身：同一扩展公因式实现，不进入任何证据范围
    common, _, _ = extended(field, poly, derivative)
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
