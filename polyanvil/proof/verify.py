from polyanvil.algebra.errors import InputError
from polyanvil.service.engine import run
from .identity import canonical


def verify(receipt):
    if not isinstance(receipt, dict) or set(receipt) != {'schema','request','result','input_id','receipt_id'}:
        raise InputError('计算凭证结构不合法')
    recomputed = run(receipt['request'])
    if canonical(recomputed) != canonical(receipt):
        raise InputError('凭证内容与确定性复算结果不符')
    return recomputed
