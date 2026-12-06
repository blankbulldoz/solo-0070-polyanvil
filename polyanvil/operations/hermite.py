from polyanvil.algebra.hermite import hasse, solve as solve_expansions
from polyanvil.algebra.poly import trim
from polyanvil.service.inputs import degree_bound, object_fields
from polyanvil.service.observations import observations


def hermite(field, raw):
    """Solve a degree-bounded polynomial against specified expansion coefficients.

    Every record supplies the coefficient of a given order in the expansion around a
    coordinate; records sharing a coordinate may carry different orders, and
    intermediate orders may be absent.  The result reports a witness polynomial with a
    per-record check list, a nullspace basis proving the freedom of a multi-solution
    answer, or weights over the original records whose weighted coefficients cancel
    every unknown while their weighted values do not cancel.  The response keeps the
    request's record order and reduced coordinates so callers can map each row back
    to the observation they submitted.
    """
    object_fields(raw, ('degree', 'observations'))
    degree = degree_bound(raw['degree'])
    data = observations(field, raw['observations'])
    solved = solve_expansions(field, degree, data)
    args = {'degree': degree,
            'observations': [{'x': x, 'order': order, 'value': value}
                             for x, order, value in solved['observations']]}
    if solved['status'] == 'inconsistent':
        weights = solved['weights']
        terms = [{'index': index, 'x': x, 'order': order, 'value': value, 'weight': weight}
                 for index, ((x, order, value), weight) in enumerate(zip(data, weights))
                 if weight]
        return args, {'status': 'inconsistent', 'degree_bound': degree,
                      'rank': solved['rank'], 'weights': weights,
                      'residue': solved['residue'], 'functional': solved['functional'],
                      'support': solved['support'], 'terms': terms}
    polynomial = solved['solution']
    checks = []
    freedom = []
    for index, (x, order, value) in enumerate(data):
        derived = hasse(field, polynomial, x, order)
        checks.append({'index': index, 'x': x, 'order': order, 'value': value,
                       'derived': derived, 'holds': derived == value})
    for item in solved['nullspace']:
        vector = item['vector']
        freedom.append({'column': item['column'], 'vector': vector,
                        'residues': item['residues'],
                        'partner': trim([(polynomial[index] if index < len(polynomial) else 0)
                                         + vector[index] for index in range(degree + 1)])})
    return args, {'status': solved['status'], 'degree_bound': degree,
                  'rank': solved['rank'], 'dimension': len(freedom),
                  'poly': polynomial, 'degree': len(polynomial) - 1,
                  'checks': checks,
                  'matches': all(item['holds'] for item in checks),
                  'freedom': freedom}
