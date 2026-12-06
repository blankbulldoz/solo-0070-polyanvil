from polyanvil.algebra.interpolate import interpolate
from polyanvil.algebra.evaluate import evaluate
from polyanvil.algebra.trace import Trace
from polyanvil.service.inputs import object_fields
from polyanvil.service.points import points


def reconstruction(field, raw):
    object_fields(raw, ('points',))
    data = points(field, raw['points'])
    trace = Trace()
    poly = interpolate(field, data, trace)
    return {'points': data}, {'poly': poly, 'steps': trace.entries, 'degree_bound': len(data)-1,
                             'matches': all(evaluate(field, poly, x) == y for x,y in data)}
