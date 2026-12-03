from polyanvil.algebra.evaluate import evaluate
from polyanvil.algebra.poly import parse
from polyanvil.service.inputs import object_fields, scalars


def evaluation(field, raw):
    object_fields(raw, ('poly', 'xs'))
    poly, xs = parse(field, raw['poly']), scalars(field, raw['xs'])
    rows = [{'x': x, 'y': evaluate(field, poly, x)} for x in xs]
    return {'poly': poly, 'xs': xs}, {'rows': rows}
