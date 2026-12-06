from .errors import InputError
from .poly import trim


def divide(field, dividend, divisor, meter=None):
    if not divisor:
        raise InputError('除式不能为零多项式')
    if meter is not None:
        meter.note_call()
    remainder = list(dividend)
    quotient = [0] * max(0, len(remainder)-len(divisor)+1)
    inverse = field.inverse(divisor[-1])
    steps = []
    while len(remainder) >= len(divisor):
        power_offset = len(remainder)-len(divisor)
        factor = remainder[-1]*inverse % field.p
        quotient[power_offset] = factor
        for j, value in enumerate(divisor):
            remainder[j+power_offset] = (remainder[j+power_offset]-factor*value) % field.p
        remainder = list(trim(remainder))
        steps.append({'power_offset': power_offset, 'factor': factor, 'remaining_degree': len(remainder)-1})
        if meter is not None:
            meter.note_step()
    return trim(quotient), tuple(remainder), steps
