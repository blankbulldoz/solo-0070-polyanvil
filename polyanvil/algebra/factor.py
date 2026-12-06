"""Irreducible factorization over prime fields under a caller-set work budget.

The budget meters two kinds of work: quotient-ring multiplications during
modular powering, and candidate factor checks (each gcd that tests a degree
slice or a splitting candidate).  Deterministic preprocessing such as
derivatives, squarefree decomposition and p-th root extraction is not metered.
When the budget runs out, every piece not yet confirmed irreducible is
returned as pending; pending pieces are never marked irreducible.
"""
from .add import combine, scale
from .derivative import differentiate
from .divide import divide
from .gcd import gcd
from .multiply import multiply
from .poly import degree, trim
from .power import modular_power
from .quotient import QuotientRing


class BudgetExhausted(Exception):
    """The work budget ran out before the factorization completed."""


class Budget:
    def __init__(self, limit):
        self.limit = limit
        self.ring_ops = 0
        self.checks = 0

    @property
    def spent(self):
        return self.ring_ops + self.checks

    @property
    def exhausted(self):
        return self.spent >= self.limit

    def charge_ring(self):
        if self.exhausted:
            raise BudgetExhausted()
        self.ring_ops += 1

    def charge_check(self):
        if self.exhausted:
            raise BudgetExhausted()
        self.checks += 1

    def summary(self):
        return {'limit': self.limit, 'spent': self.spent, 'ring_ops': self.ring_ops,
                'checks': self.checks, 'exhausted': self.exhausted}


class MeteredRing:
    """Quotient ring wrapper charging each multiplication to the budget."""

    def __init__(self, field, modulus, budget):
        self.ring = QuotientRing(field, modulus)
        self.budget = budget

    def reduce(self, value):
        return self.ring.reduce(value)

    def multiply(self, left, right):
        self.budget.charge_ring()
        return self.ring.multiply(left, right)


def pth_root(field, poly):
    # A zero derivative means poly = sum a_i x^(p i) = (sum a_i x^i)^p,
    # since coefficients in a prime field are fixed by the Frobenius map.
    return trim(poly[::field.p])


def squarefree_parts(field, poly, steps):
    """Split a monic positive-degree polynomial into squarefree parts.

    Returns (squarefree monic, multiplicity) pairs.  When the derivative
    vanishes the polynomial is a p-th power; the descent into the p-th
    root scales multiplicities by p and may recur.
    """
    parts = []

    def descend(f, multiplier):
        derivative = differentiate(field, f)
        if not derivative:
            root = pth_root(field, f)
            steps.append({'stage': 'frobenius', 'root': root, 'multiplicity': multiplier * field.p})
            descend(root, multiplier * field.p)
            return
        common = gcd(field, f, derivative)
        w = divide(field, f, common)[0]
        multiplicity = 1
        while len(w) > 1:
            y = gcd(field, w, common)
            z = divide(field, w, y)[0]
            if len(z) > 1:
                parts.append((z, multiplier * multiplicity))
            w, common = y, divide(field, common, y)[0]
            multiplicity += 1
        if len(common) > 1:
            root = pth_root(field, common)
            steps.append({'stage': 'frobenius', 'root': root, 'multiplicity': multiplier * field.p})
            descend(root, multiplier * field.p)

    descend(poly, 1)
    return parts


class Collector:
    def __init__(self, budget, steps):
        self.budget = budget
        self.steps = steps
        self.factors = {}
        self.pending = []

    def found(self, factor, multiplicity, reason):
        self.factors[factor] = self.factors.get(factor, 0) + multiplicity
        self.steps.append({'stage': 'irreducible', 'factor': factor,
                           'multiplicity': multiplicity, 'reason': reason})

    def defer(self, poly, multiplicity):
        if len(poly) > 1:
            self.pending.append((poly, multiplicity))
            self.steps.append({'stage': 'pending', 'poly': poly, 'multiplicity': multiplicity})


def checked_gcd(field, a, b, collector):
    collector.budget.charge_check()
    return gcd(field, a, b)


def candidate_poly(field, k):
    # k = p, p+1, ... enumerates every non-constant polynomial by base-p digits.
    digits = []
    while k:
        digits.append(k % field.p)
        k //= field.p
    return tuple(digits)


def find_split(field, g, d, collector):
    """Find a nontrivial factor of g, a product of irreducibles of degree d."""
    size = degree(g)
    k = field.p
    while True:
        candidate = candidate_poly(field, k)
        ring = MeteredRing(field, g, collector.budget)
        if field.p == 2:
            probe = ring.reduce(candidate)
            term = probe
            for _ in range(d - 1):
                term = ring.multiply(term, term)
                probe = ring.reduce(combine(field, probe, term))
        else:
            probe = modular_power(ring, candidate, (field.p ** d - 1) // 2)[0]
            probe = combine(field, probe, (1,), -1)
        split = checked_gcd(field, probe, g, collector)
        hit = 0 < degree(split) < size
        collector.steps.append({'stage': 'edf', 'candidate': candidate, 'hit': hit})
        if hit:
            return split
        k += 1


def equal_degree(field, g, d, multiplicity, collector):
    """Split a monic product of irreducibles of known degree d."""
    if degree(g) == d:
        collector.found(g, multiplicity, 'equal-degree')
        return
    try:
        split = find_split(field, g, d, collector)
    except BudgetExhausted:
        collector.defer(g, multiplicity)
        raise
    rest = divide(field, g, split)[0]
    try:
        equal_degree(field, split, d, multiplicity, collector)
    except BudgetExhausted:
        collector.defer(rest, multiplicity)
        raise
    equal_degree(field, rest, d, multiplicity, collector)


def distinct_degree(field, z, multiplicity, collector):
    """Factor a monic squarefree polynomial by irreducible degrees."""
    rest = z
    h = (0, 1)
    d = 1
    while 2 * d <= degree(rest):
        try:
            h = modular_power(MeteredRing(field, rest, collector.budget), h, field.p)[0]
            slice_ = checked_gcd(field, combine(field, h, (0, 1), -1), rest, collector)
        except BudgetExhausted:
            collector.defer(rest, multiplicity)
            raise
        collector.steps.append({'stage': 'ddf', 'degree': d, 'factor': slice_})
        if len(slice_) > 1:
            rest = divide(field, rest, slice_)[0]
            h = divide(field, h, rest)[1] if len(rest) > 1 else ()
            try:
                equal_degree(field, slice_, d, multiplicity, collector)
            except BudgetExhausted:
                collector.defer(rest, multiplicity)
                raise
        d += 1
    if len(rest) > 1:
        collector.found(rest, multiplicity, 'degree')


def factor_monic(field, poly, budget, steps):
    collector = Collector(budget, steps)
    parts = squarefree_parts(field, poly, steps)
    for index, (z, multiplicity) in enumerate(parts):
        steps.append({'stage': 'squarefree', 'factor': z, 'multiplicity': multiplicity})
        try:
            distinct_degree(field, z, multiplicity, collector)
        except BudgetExhausted:
            for rest_poly, rest_multiplicity in parts[index + 1:]:
                collector.defer(rest_poly, rest_multiplicity)
            break
    return collector


def poly_power(field, base, exponent):
    result = (1,)
    while exponent:
        if exponent & 1:
            result = multiply(field, result, base)
        base = multiply(field, base, base)
        exponent >>= 1
    return result


def factor_polynomial(field, poly, limit):
    """Factor poly into monic irreducibles with multiplicities.

    Returns the leading coefficient separately so that
    coefficient * prod(factor^multiplicity) * remainder == poly, where
    remainder is the product of pending pieces left over when the budget
    runs out.  Zero and nonzero constants are reported as their own
    statuses and never enter the factorization machinery.
    """
    budget = Budget(limit)
    steps = []
    factors, pending = {}, []
    if not poly:
        status, coefficient = 'zero', 0
    elif len(poly) == 1:
        status, coefficient = 'constant', poly[0]
    else:
        coefficient = poly[-1]
        monic = scale(field, poly, field.inverse(coefficient))
        collector = factor_monic(field, monic, budget, steps)
        factors, pending = collector.factors, collector.pending
        status = 'partial' if pending else 'factored'
    ordered = sorted(factors.items(), key=lambda item: (len(item[0]), item[0]))
    remainder = (1,)
    for piece, multiplicity in pending:
        remainder = multiply(field, remainder, poly_power(field, piece, multiplicity))
    product = (coefficient,) if coefficient else ()
    for factor, multiplicity in ordered:
        product = multiply(field, product, poly_power(field, factor, multiplicity))
    product = multiply(field, product, remainder)
    return {'status': status, 'coefficient': coefficient,
            'factors': [{'factor': factor, 'multiplicity': multiplicity}
                        for factor, multiplicity in ordered],
            'remainder': remainder,
            'pending': [{'poly': piece, 'multiplicity': multiplicity}
                        for piece, multiplicity in pending],
            'budget': budget.summary(), 'steps': steps,
            'recombines': product == poly}
