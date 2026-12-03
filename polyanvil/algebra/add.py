from .poly import trim


def combine(field, a, b, sign=1):
    size = max(len(a), len(b))
    return trim(((a[i] if i < len(a) else 0) + sign * (b[i] if i < len(b) else 0)) % field.p
                for i in range(size))


def scale(field, a, coefficient):
    return trim(value * coefficient % field.p for value in a)
