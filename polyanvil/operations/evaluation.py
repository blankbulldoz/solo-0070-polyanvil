from polyanvil.algebra.evaluate import evaluate
from polyanvil.algebra.poly import parse
from polyanvil.service.batch import batch_evaluation
from polyanvil.service.inputs import object_fields, scalars


def evaluation(field, raw):
    """Single-polynomial row evaluation or a grouped budgeted batch.

    A single request keeps its original shape (``poly`` and ``xs``) and
    meaning.  A batch request carries ``groups`` and ``budget`` instead of
    ``poly``; both share the same field reduction of ``xs``.
    """
    if isinstance(raw, dict) and 'groups' in raw and 'poly' not in raw:
        return batch_evaluation(field, raw)
    object_fields(raw, ('poly', 'xs'))
    poly, xs = parse(field, raw['poly']), scalars(field, raw['xs'])
    rows = [{'x': x, 'y': evaluate(field, poly, x)} for x in xs]
    return {'poly': poly, 'xs': xs}, {'rows': rows}
