import json
from polyanvil.algebra.errors import InputError


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise InputError('JSON 字段重复')
        obj[key] = value
    return obj


def decode(raw):
    try:
        return json.loads(raw, object_pairs_hook=unique, parse_constant=lambda _: (_ for _ in ()).throw(InputError('非法数值')))
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise InputError('无法解析 JSON：' + str(exc)) from exc
