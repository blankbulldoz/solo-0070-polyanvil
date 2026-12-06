"""Grouped batch evaluation under explicit work and working-set limits.

A batch is a sequence of groups evaluated on one shared coordinate sequence.
A group is all-or-nothing: either every polynomial in it is evaluated at
every reduced coordinate or nothing from that group is released.  Higher
priority groups are served first; inside one priority tier the largest
number of complete groups is selected, with request order breaking ties.

Work is measured in field multiply-adds performed by Horner evaluation: one
per coefficient per distinct reduced coordinate.  The retained intermediate
coefficients of a group are its normalised coefficient cells, one running
accumulator per distinct coordinate and one result cell per polynomial and
distinct coordinate.  ``budget.mul_add`` is the cumulative work the batch may
spend; ``budget.retained`` is the peak simultaneous working set allowed for
any one group.  The delivered rows follow the original request order and
keep duplicate coordinates, so any group can be checked against the request.
"""

from polyanvil.algebra.errors import InputError
from polyanvil.algebra.evaluate import evaluate
from polyanvil.algebra.poly import parse
from polyanvil.proof.identity import digest
from .inputs import integer, object_fields, scalars

MAX_GROUPS = 16
MAX_GROUP_POLYNOMIALS = 64
MAX_LABEL = 64
MAX_PRIORITY = 1000
MAX_BUDGET = 2**53 - 1


def _cost(polynomials, points):
    """Return the work and peak retained cells of one complete group.

    Horner evaluation performs one multiply-add per coefficient step, so a
    polynomial with ``n`` coefficients costs ``n`` steps per coordinate, and
    the zero polynomial costs none.
    """
    distinct = len(points)
    steps = sum(len(poly) for poly in polynomials)
    return {'mul_add': distinct * steps,
            'retained': steps + distinct + len(polynomials) * distinct}


def _group(field, index, entry):
    try:
        object_fields(entry, ('label', 'priority', 'polynomials'))
        label = entry['label']
        if not isinstance(label, str) or not 1 <= len(label) <= MAX_LABEL:
            raise InputError(f'组标签须为 1 至 {MAX_LABEL} 个字符')
        priority = integer(entry['priority'], 0, MAX_PRIORITY)
        values = entry['polynomials']
        if not isinstance(values, list) or not 1 <= len(values) <= MAX_GROUP_POLYNOMIALS:
            raise InputError(f'每组须提供 1 至 {MAX_GROUP_POLYNOMIALS} 条多项式')
        polynomials = tuple(parse(field, value) for value in values)
    except InputError as exc:
        return {'index': index, 'status': 'invalid', 'reason': str(exc),
                'raw': entry}
    return {'index': index, 'status': 'valid', 'label': label,
            'priority': priority, 'polynomials': polynomials, 'raw': entry}


def _canonical_arguments(groups, xs, budget):
    """Keep valid groups normalised and invalid groups exactly reproducible."""
    canonical = []
    for group in groups:
        if group['status'] == 'valid':
            canonical.append({'label': group['label'],
                              'priority': group['priority'],
                              'polynomials': [list(poly) for poly in group['polynomials']]})
        else:
            canonical.append(group['raw'])
    return {'xs': list(xs), 'groups': canonical, 'budget': budget}


def _choose(candidates, remaining_work):
    """Select as many candidate groups as fit the remaining work.

    The tier policy maximises the number of complete groups, then prefers the
    cheaper selection, then the one whose earliest group comes first in the
    request -- all deterministic, independent of dictionary or sort details.
    """
    count = len(candidates)
    best_key, best_mask = None, 0
    for mask in range(1 << count):
        chosen, work = [], 0
        for position in range(count):
            if mask >> position & 1:
                group = candidates[position]
                chosen.append(group['index'])
                work += group['cost']['mul_add']
        if work > remaining_work:
            continue
        key = (len(chosen), -work, tuple(-index for index in chosen))
        if best_key is None or key > best_key:
            best_key, best_mask = key, mask
    return {candidates[position]['index']
            for position in range(count) if best_mask >> position & 1}


def _rows(field, polynomials, points, xs):
    columns = [dict.fromkeys(points) for _ in polynomials]
    for column, poly in zip(columns, polynomials):
        for x in points:
            column[x] = evaluate(field, poly, x)
    return [{'index': index, 'x': x,
             'values': [column[x] for column in columns]}
            for index, x in enumerate(xs)]


def _deliver(field, group, points, xs):
    rows = _rows(field, group['polynomials'], points, xs)
    evidence = {'index': group['index'], 'label': group['label'],
                'priority': group['priority'], 'xs': list(xs),
                'polynomials': [list(poly) for poly in group['polynomials']],
                'rows': rows}
    return {'index': group['index'], 'label': group['label'],
            'priority': group['priority'], 'status': 'delivered',
            'xs': evidence['xs'], 'polynomials': evidence['polynomials'],
            'rows': rows, 'evidence_id': digest(evidence), 'work': group['cost']}


def batch_evaluation(field, raw):
    object_fields(raw, ('xs', 'groups', 'budget'))
    xs = scalars(field, raw['xs'])
    if not isinstance(raw['groups'], list) or not 1 <= len(raw['groups']) <= MAX_GROUPS:
        raise InputError(f'须提供 1 至 {MAX_GROUPS} 个分组')
    object_fields(raw['budget'], ('mul_add', 'retained'))
    budget = {'mul_add': integer(raw['budget']['mul_add'], 0, MAX_BUDGET),
              'retained': integer(raw['budget']['retained'], 0, MAX_BUDGET)}

    points = tuple(dict.fromkeys(xs))
    groups = [_group(field, index, entry) for index, entry in enumerate(raw['groups'])]
    for group in groups:
        if group['status'] == 'valid':
            group['cost'] = _cost(group['polynomials'], points)

    delivered = set()
    remaining_work = budget['mul_add']
    tiers = sorted({group['priority'] for group in groups if group['status'] == 'valid'},
                   reverse=True)
    for priority in tiers:
        tier = [group for group in groups
                if group['status'] == 'valid' and group['priority'] == priority]
        affordable = [group for group in tier
                      if group['cost']['retained'] <= budget['retained']]
        chosen = _choose(affordable, remaining_work)
        delivered |= chosen
        for group in affordable:
            if group['index'] in chosen:
                remaining_work -= group['cost']['mul_add']
    delivery_order = [group['index'] for group in groups
                      if group['status'] == 'valid' and group['index'] in delivered]

    results = []
    used = 0
    retained_peak = 0
    for group in groups:
        if group['status'] == 'invalid':
            results.append({'index': group['index'], 'status': 'invalid',
                            'reason': group['reason']})
            continue
        required = group['cost']
        oversized_work = required['mul_add'] > budget['mul_add']
        oversized_retained = required['retained'] > budget['retained']
        if oversized_work or oversized_retained:
            reasons = []
            if oversized_work:
                reasons.append('乘加预算连整组都无法覆盖')
            if oversized_retained:
                reasons.append('中间系数上限连整组都无法覆盖')
            results.append({'index': group['index'], 'label': group['label'],
                            'priority': group['priority'],
                            'status': 'insufficient_budget',
                            'reason': '；'.join(reasons), 'required': required})
        elif group['index'] in delivered:
            results.append(_deliver(field, group, points, xs))
            used += required['mul_add']
            retained_peak = max(retained_peak, required['retained'])
        else:
            results.append({'index': group['index'], 'label': group['label'],
                            'priority': group['priority'],
                            'status': 'incomplete',
                            'reason': '较高优先级组或同档完整组已用尽剩余预算',
                            'required': required})

    counts = {'requested': len(groups), 'delivered': len(delivery_order)}
    for state in ('invalid', 'insufficient_budget', 'incomplete'):
        counts[state] = sum(1 for result in results if result['status'] == state)
    args = _canonical_arguments(groups, xs, budget)
    result = {'groups': results, 'delivery_order': delivery_order,
              'counts': counts,
              'coordinates': {'requested': len(xs), 'distinct': len(points),
                              'reduced': list(points)},
              'budget': budget,
              'work': {'mul_add_used': used,
                       'mul_add_remaining': budget['mul_add'] - used,
                       'retained_peak': retained_peak,
                       'retained_limit': budget['retained']}}
    return args, result
