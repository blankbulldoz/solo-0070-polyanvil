from polyanvil.algebra.poly import degree
from polyanvil.service.inputs import poly_fields


def normalization(field, raw):
    args = poly_fields(field, raw, 'poly')
    poly = args['poly']
    return args, {'poly': poly, 'degree': degree(poly), 'nonzero_terms': sum(bool(x) for x in poly)}
