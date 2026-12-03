from .poly import trim


def multiply(field, a, b):
    if not a or not b:
        return ()
    coefficients = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                coefficients[i+j] = (coefficients[i+j] + x*y) % field.p
    return trim(coefficients)
