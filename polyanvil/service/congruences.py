from polyanvil.algebra.poly import parse, MAX_DEGREE
from polyanvil.algebra.add import scale
from polyanvil.algebra.divide import divide
from polyanvil.algebra.errors import InputError
from .inputs import object_fields


def constraints(field, raw):
    if not isinstance(raw, list) or not 1 <= len(raw) <= 16:
        raise InputError('须提供 1 至 16 项模约束')
    entries = []
    total_degree = 0
    for entry in raw:
        object_fields(entry, ('modulus', 'residue'))
        modulus, residue = parse(field, entry['modulus']), parse(field, entry['residue'])
        if len(modulus) < 2:
            raise InputError('约束模多项式次数必须为正')
        modulus = scale(field, modulus, field.inverse(modulus[-1]))
        total_degree += len(modulus)-1
        if total_degree > MAX_DEGREE:
            raise InputError('全部模次数之和不得超过 128')
        entries.append((modulus, divide(field, residue, modulus)[1]))
    return tuple(sorted(entries))
