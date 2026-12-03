from .add import combine, scale
from .evaluate import evaluate
from .multiply import multiply


def interpolate(field, points):
    result, basis = (), (1,)
    steps = []
    for x, y in points:
        discrepancy = (y-evaluate(field, result, x)) % field.p
        denominator = evaluate(field, basis, x)
        correction = discrepancy*field.inverse(denominator) % field.p
        result = combine(field, result, scale(field, basis, correction))
        basis = multiply(field, basis, ((-x) % field.p, 1))
        steps.append({'x': x, 'correction': correction, 'polynomial': result, 'basis': basis})
    return result, steps
