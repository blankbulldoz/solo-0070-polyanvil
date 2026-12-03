from .poly import trim


def differentiate(field, poly):
    return trim(i * poly[i] % field.p for i in range(1, len(poly)))
