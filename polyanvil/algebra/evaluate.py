def evaluate(field, poly, x):
    value = 0
    for coefficient in reversed(poly):
        value = (value*x + coefficient) % field.p
    return value
