from polyanvil.algebra.errors import InputError
from polyanvil.algebra.poly import MAX_DEGREE
from .inputs import integer, object_fields

MAX_OBSERVATIONS = 256


def observations(field, raw):
    """Validate expansion observations and reduce every entry to the field.

    A record is (coordinate, order, value) and may be written either as an object
    with keys x/order/value or as a three-element array.  Different records may
    share the reduced coordinate, and the same record may be repeated.  Records
    are kept in their original order so result checks line up with the request.
    """
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_OBSERVATIONS:
        raise InputError(f'须提供 1 至 {MAX_OBSERVATIONS} 项高阶点约束')
    entries = []
    for record in raw:
        if isinstance(record, list):
            if len(record) != 3:
                raise InputError('每项约束必须含坐标、阶数和值')
            x, order, value = record
        elif isinstance(record, dict):
            object_fields(record, ('x', 'order', 'value'))
            x, order, value = record['x'], record['order'], record['value']
        else:
            raise InputError('每项约束必须是对象或三元数组')
        entries.append((field.scalar(x), integer(order, 0, MAX_DEGREE), field.scalar(value)))
    return tuple(entries)
