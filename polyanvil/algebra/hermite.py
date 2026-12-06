from .errors import InputError
from .poly import MAX_DEGREE, trim

MAX_OBSERVATIONS = 256


def binomial_table(field, degree):
    """C(i, k) modulo p for 0 <= k <= i <= degree."""
    table = [[0] * (degree + 1) for _ in range(degree + 1)]
    for i in range(degree + 1):
        table[i][0] = 1
        for k in range(1, i + 1):
            table[i][k] = (table[i-1][k-1] + table[i-1][k]) % field.p
    return table


def powers(field, x, degree):
    values = [1]
    for _ in range(degree):
        values.append(values[-1] * x % field.p)
    return values


def expansion_row(field, table, x_powers, order, degree):
    """Coefficient row of the order-``order`` term of the expansion P(x + T).

    For P(T) = sum a_i T^i the coefficient of T^order in
    P(x + T) = sum_k D_k(x) T^k is D_order(x) = sum_i C(i, order) a_i x^(i-order).
    That coefficient is a Hasse derivative.  It must not be computed as the
    ordinary order-th derivative divided by order!: the factorial is not
    invertible when the characteristic is smaller than the order, so the two
    differ in small characteristic.  An order above the degree bound contributes
    the zero row because no bounded polynomial can supply it.
    """
    if order > degree:
        return [0] * (degree + 1)
    return [table[i][order] * x_powers[i-order] % field.p if i >= order else 0
            for i in range(degree + 1)]


def hasse(field, poly, x, order):
    """Hasse term of order ``order`` of a coefficient array at the reduced coordinate."""
    degree = len(poly) - 1
    if order < 0 or degree < order:
        return 0
    table = binomial_table(field, degree)
    row = expansion_row(field, table, powers(field, field.scalar(x), degree), order, degree)
    return sum(coefficient * weight for coefficient, weight in zip(poly, row)) % field.p


def _validate(field, degree, observations):
    if type(degree) is not int or not 0 <= degree <= MAX_DEGREE:
        raise InputError('次数上限必须是 0 至 128 之间的整数')
    if not isinstance(observations, (tuple, list)) or not 1 <= len(observations) <= MAX_OBSERVATIONS:
        raise InputError(f'须提供 1 至 {MAX_OBSERVATIONS} 项高阶点约束')
    records = []
    for record in observations:
        if not isinstance(record, (tuple, list)) or len(record) != 3:
            raise InputError('每项约束必须含坐标、阶数和值')
        x, order, value = record
        if type(order) is not int or not 0 <= order <= MAX_DEGREE:
            raise InputError('约束阶数必须是 0 至 128 之间的整数')
        records.append((field.scalar(x), order, field.scalar(value)))
    return tuple(records)


def _system(field, degree, observations):
    table = binomial_table(field, degree)
    matrix = [expansion_row(field, table, powers(field, x, degree), order, degree)
              for x, order, _value in observations]
    return matrix, [value for _x, _order, value in observations]


def _rref(field, matrix, target):
    """Reduced row echelon form with an identity block over the records.

    Row operations act on the attached identity block as well, so a row that is
    zero on the coefficient columns but nonzero on the right-hand side carries
    weights w with sum_i w_i * row_i = 0 while sum_i w_i * value_i != 0.
    """
    p = field.p
    rows_count, columns = len(matrix), len(matrix[0])
    rhs, weights = columns, columns + 1
    rows = []
    for index, (coefficients, value) in enumerate(zip(matrix, target)):
        row = list(coefficients) + [value] + [0] * rows_count
        row[weights + index] = 1
        rows.append(row)
    pivots, pivot_row = [], 0
    for column in range(columns):
        selected = next((index for index in range(pivot_row, rows_count)
                         if rows[index][column]), None)
        if selected is None:
            continue
        rows[pivot_row], rows[selected] = rows[selected], rows[pivot_row]
        inverse = field.inverse(rows[pivot_row][column])
        rows[pivot_row] = [value * inverse % p for value in rows[pivot_row]]
        for index in range(rows_count):
            if index != pivot_row and rows[index][column]:
                factor = rows[index][column]
                rows[index] = [(left - factor * right) % p
                               for left, right in zip(rows[index], rows[pivot_row])]
        pivots.append(column)
        pivot_row += 1
        if pivot_row == rows_count:
            break
    return pivots, rows, rhs, weights


def solve(field, degree, observations):
    """Find every degree-bounded polynomial matching expansion observations.

    The witness ``solution`` is a coefficient array from constant term upward.  Each
    ``nullspace`` item is one free coefficient choice with a unit in column
    ``column`` and residues zero on every observation, so adding any field multiple
    of ``vector`` to the witness yields another valid polynomial.  A system with no
    solution returns observation ``weights`` that annihilate every coefficient row
    (``functional`` is the zero row) while ``residue`` is the nonzero weighted value
    sum.  Records sharing a reduced coordinate describe different expansion orders
    at the same field point, intermediate orders may be absent, and repeated
    records are harmless.
    """
    data = _validate(field, degree, observations)
    matrix, target = _system(field, degree, data)
    columns, rows_count = degree + 1, len(matrix)
    pivots, rows, rhs, weights = _rref(field, matrix, target)
    for index in range(len(pivots), rows_count):
        if rows[index][rhs]:
            weight_row = tuple(rows[index][weights:])
            functional = tuple(sum(weight * row[column]
                                   for weight, row in zip(weight_row, matrix)) % field.p
                               for column in range(columns))
            return {'status': 'inconsistent', 'degree_bound': degree,
                    'rank': len(pivots), 'weights': weight_row,
                    'residue': rows[index][rhs] % field.p,
                    'functional': functional,
                    'support': tuple(index for index, weight in enumerate(weight_row) if weight),
                    'observations': data}
    solution = [0] * columns
    for index, column in enumerate(pivots):
        solution[column] = rows[index][rhs]
    freedom = []
    for column in range(columns):
        if column in pivots:
            continue
        vector = [0] * columns
        vector[column] = 1
        for index, pivot in enumerate(pivots):
            vector[pivot] = (-rows[index][column]) % field.p
        vector = tuple(vector)
        residues = tuple(sum(weight * value for weight, value in zip(row, vector)) % field.p
                         for row in matrix)
        freedom.append({'column': column, 'vector': vector, 'residues': residues})
    return {'status': 'unique' if not freedom else 'multiple',
            'degree_bound': degree, 'rank': len(pivots),
            'solution': trim(solution), 'nullspace': freedom,
            'pivot_columns': tuple(pivots),
            'free_columns': tuple(item['column'] for item in freedom),
            'observations': data}
