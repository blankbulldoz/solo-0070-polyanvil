def modular_power(ring, base, exponent):
    result = ring.reduce((1,))
    base = ring.reduce(base)
    steps = []
    for bit in bin(exponent)[2:] if exponent else '':
        result = ring.multiply(result, result)
        if bit == '1':
            result = ring.multiply(result, base)
        steps.append({'bit': int(bit), 'residue': result})
    return result, steps
