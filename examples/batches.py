"""Reproducible batch-evaluation scenarios generated from fixed seeds.

Both families use p = 257 and a 128-entry coordinate request.  They differ
in what survives field reduction: the first has 128 distinct points, the
second only four, so its groups are charged for four points while the
request still carries 128 rows.  Budgets come in two tiers per family; the
tight tier is chosen so that the number of deliverable complete groups
differs from the roomy tier and leaves measurable slack.

Run with either of:

    python3 -m examples.batches            # both families, both tiers
    python3 -m examples.batches distinct   # one family
"""

import json
import random
import sys

P = 257
COUNT = 128
MAX_DEGREE = 80

BUDGETS = {
    'distinct': {'tight': {'mul_add': 260_000, 'retained': 4_000},
                 'roomy': {'mul_add': 800_000, 'retained': 8_000}},
    'reduced': {'tight': {'mul_add': 4_200, 'retained': 1_200},
                'roomy': {'mul_add': 20_000, 'retained': 4_000}},
}


def _polynomial(rng, degree, sparse=False):
    """A degree-``degree`` polynomial, dense unless ``sparse``."""
    if not sparse:
        return [rng.randrange(1, P)] + [rng.randrange(0, P) for _ in range(degree)]
    support = sorted(rng.sample(range(degree + 1), rng.randrange(6, 20)))
    support[-1] = degree
    poly = [0] * (degree + 1)
    for power in support:
        poly[power] = rng.randrange(1, P)
    return poly


def shared_block_groups():
    """Required groups whose members share most of their high coefficients.

    Each required group holds 12 polynomials of degree 40 to 80.  The
    members of a group reuse one high block and differ only in their low
    coefficients and corrections, so their costs are nearly equal while
    their values differ.  A low-priority tail is placed *before* the
    required groups in request order on purpose: a scheduler that just
    walked request order would spend the budget on the tail first and
    never reach the required groups.
    """
    rng = random.Random(11_003)
    groups = []
    for member in range(5):
        degree = rng.randrange(40, MAX_DEGREE + 1)
        low_size = rng.randrange(4, 10)
        high = [rng.randrange(1, P)] + [rng.randrange(0, P)
                                        for _ in range(degree - low_size)]
        variants = []
        for variant in range(12):
            low = [rng.randrange(0, P) for _ in range(low_size)]
            low[-1] = rng.randrange(1, P)
            variants.append(low + high)
        groups.append({'label': f'required-{member}', 'priority': 3,
                       'polynomials': variants})
    rng = random.Random(13_001)
    tail = []
    for member in range(6):
        degree = rng.randrange(40, 81)
        tail.append({'label': f'tail-{member}', 'priority': 0,
                     'polynomials': [_polynomial(rng, degree) for _ in range(2)]})
    return tail + groups


def distinct_coordinates():
    ordered = list(range(P))
    random.Random(7_007).shuffle(ordered)
    return ordered[:COUNT]


def reduced_coordinates():
    """128 integers that collapse to four distinct field points under mod p."""
    return [index % 4 + P * (index // 4 + 1) for index in range(COUNT)]


def sparse_groups():
    """All polynomials differ in non-zero exponents and coefficients."""
    rng = random.Random(20_011)
    groups = []
    for member in range(6):
        groups.append({'label': f'sparse-{member}', 'priority': 2 - member // 3,
                       'polynomials': [_polynomial(rng, rng.randrange(40, 81), sparse=True)
                                       for _ in range(9)]})
    return groups


def scenario_distinct(budget):
    return {'p': P, 'operation': 'evaluate',
            'arguments': {'xs': distinct_coordinates(),
                          'groups': shared_block_groups(),
                          'budget': dict(budget)}}


def scenario_reduced(budget):
    return {'p': P, 'operation': 'evaluate',
            'arguments': {'xs': reduced_coordinates(),
                          'groups': sparse_groups(),
                          'budget': dict(budget)}}


FAMILIES = {'distinct': scenario_distinct, 'reduced': scenario_reduced}


def scenarios():
    for family, build in FAMILIES.items():
        for tier, budget in BUDGETS[family].items():
            yield family, tier, build(budget)


if __name__ == '__main__':
    chosen = sys.argv[1] if len(sys.argv) > 1 else 'all'
    for family, tier, scenario in scenarios():
        if chosen not in ('all', family):
            continue
        print(json.dumps({'family': family, 'tier': tier, **scenario}, ensure_ascii=False))
