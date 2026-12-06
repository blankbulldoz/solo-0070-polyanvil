from polyanvil.algebra.errors import InputError
from polyanvil.algebra.poly import parse
from polyanvil.algebra.quotient import QuotientRing
from polyanvil.algebra.power import batch_modular_power
from polyanvil.service.inputs import object_fields, integer


def _entry(position, raw):
    if not isinstance(raw, dict) or set(raw) != {'exponent', 'required'}:
        raise InputError('每个指数项必须含 exponent 与 required 两个字段')
    exponent = integer(raw['exponent'], 0, 2**53-1)
    if type(raw['required']) is not bool:
        raise InputError('required 必须是布尔值')
    return (position, exponent, raw['required'])


def residue_power_batch(field, raw):
    object_fields(raw, ('base', 'modulus', 'exponents', 'budget'))
    base = parse(field, raw['base'])
    modulus = parse(field, raw['modulus'])
    if not isinstance(raw['exponents'], list) or not 1 <= len(raw['exponents']) <= 128:
        raise InputError('须提供 1 至 128 个指数项')
    budget = integer(raw['budget'], 0, 2**53-1)
    entries = [_entry(position, item)
               for position, item in enumerate(raw['exponents'])]
    ring = QuotientRing(field, modulus)
    result = batch_modular_power(ring, base, entries, budget)
    canonical_entries = [{'exponent': exponent, 'required': required}
                         for _, exponent, required in entries]
    args = {'base': base, 'modulus': modulus,
            'exponents': canonical_entries, 'budget': budget}
    return args, result
