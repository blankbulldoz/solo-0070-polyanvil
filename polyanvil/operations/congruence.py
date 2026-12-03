from polyanvil.algebra.crt import merge
from polyanvil.algebra.divide import divide
from polyanvil.service.inputs import object_fields
from polyanvil.service.congruences import constraints


def congruence(field, raw):
    object_fields(raw, ('constraints',))
    entries = constraints(field, raw['constraints'])
    modulus, result, steps = merge(field, entries)
    args = {'constraints': [{'modulus': m, 'residue': r} for m,r in entries]}
    return args, {'modulus': modulus, 'residue': result, 'steps': steps,
                  'matches': [divide(field, result, m)[1] == r for m,r in entries]}
