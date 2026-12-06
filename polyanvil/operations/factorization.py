from polyanvil.algebra.factor import factor_polynomial
from polyanvil.algebra.poly import parse
from polyanvil.service.inputs import integer, object_fields


def factorization(field, raw):
    object_fields(raw, ('poly', 'budget'))
    poly = parse(field, raw['poly'])
    budget = integer(raw['budget'], 0, 50000)
    return {'poly': poly, 'budget': budget}, factor_polynomial(field, poly, budget)
