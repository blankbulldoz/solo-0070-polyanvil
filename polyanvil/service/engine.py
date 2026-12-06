from polyanvil.algebra.field import Field
from polyanvil.algebra.errors import InputError
from polyanvil.operations.basic import arithmetic
from polyanvil.operations.division import division
from polyanvil.operations.euclid import euclid
from polyanvil.operations.evaluation import evaluation
from polyanvil.operations.reconstruct import reconstruction
from polyanvil.operations.multiplicity import multiplicity
from polyanvil.operations.residue_power import residue_power
from polyanvil.operations.congruence import congruence
from polyanvil.operations.congruence_union import congruence_union
from polyanvil.operations.normalization import normalization
from polyanvil.proof.receipt import seal
from .inputs import object_fields

OPERATIONS = {'normalize': normalization, 'arithmetic': arithmetic, 'divide': division,
              'gcd': euclid, 'evaluate': evaluation, 'interpolate': reconstruction,
              'multiplicity': multiplicity, 'power': residue_power, 'crt': congruence,
              # 共享因子/非首一等价模的广义综合独立入口；下列别名指向同一实现，
              # 凭证中的 operation 仍按实际请求名固定，复算按同名入口执行。
              'crt_union': congruence_union,
              'general_crt': congruence_union,
              'crt_general': congruence_union,
              'congruence_union': congruence_union,
              'union_crt': congruence_union}


def run(request):
    object_fields(request, ('p','operation','arguments'))
    field = Field(request['p'])
    operation = request['operation']
    if not isinstance(operation, str) or operation not in OPERATIONS:
        raise InputError('未知计算类型')
    args, result = OPERATIONS[operation](field, request['arguments'])
    return seal(field, operation, args, result)
