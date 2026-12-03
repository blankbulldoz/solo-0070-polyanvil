from .verify import verify
from .identity import canonical
from polyanvil.algebra.errors import InputError


def compare(left, right):
    left, right = verify(left), verify(right)
    if left['request']['operation'] != right['request']['operation']:
        raise InputError('请比较同类计算的凭证')
    fields = sorted(set(left['result']) | set(right['result']))
    differences = [{'field':key, 'before':left['result'].get(key), 'after':right['result'].get(key)}
                   for key in fields if canonical(left['result'].get(key)) != canonical(right['result'].get(key))]
    return {'same_domain':left['request']['p'] == right['request']['p'],
            'same_input': left['input_id'] == right['input_id'], 'differences':differences}
