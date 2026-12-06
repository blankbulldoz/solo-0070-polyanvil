from polyanvil.algebra.poly import parse
from polyanvil.algebra.quotient import QuotientRing
from polyanvil.algebra.power import modular_power
from polyanvil.algebra.trace import Trace
from polyanvil.service.inputs import object_fields, integer


def residue_power(field, raw):
    object_fields(raw, ('base','modulus','exponent'))
    base = parse(field, raw['base'])
    modulus = parse(field, raw['modulus'])
    exponent = integer(raw['exponent'], 0, 2**53-1)
    ring = QuotientRing(field, modulus)
    trace = Trace()
    result = modular_power(ring, base, exponent, trace)
    return {'base': base, 'modulus': modulus, 'exponent': exponent}, {'residue': result, 'steps': trace.entries}
