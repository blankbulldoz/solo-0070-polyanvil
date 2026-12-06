from polyanvil.service.engine import run as run_operation
from polyanvil.service.samples import samples
from polyanvil.proof.verify import verify
from polyanvil.proof.compare import compare
from polyanvil.service.inputs import object_fields
from polyanvil.algebra.errors import InputError


def compare_requests(data):
    object_fields(data, ('left','right'))
    return compare(data['left'],data['right'])


def union_entry(data):
    """独立的广义模综合入口：POST /anvil/v1/union。

    请求体为 ``{"p": 5, "constraints": [...], "division_budget": 123}``，
    直接复用统一引擎与凭证封签，返回与 ``/run`` 的 ``crt_union`` 完全同构的凭证。
    """
    if not isinstance(data, dict) or 'p' not in data or 'constraints' not in data:
        raise InputError('综合入口请求须包含 p 与 constraints')
    arguments = {key: value for key, value in data.items() if key != 'p'}
    return run_operation({'p': data['p'], 'operation': 'crt_union', 'arguments': arguments})


GET = {'/anvil/v1/samples':samples}
POST = {'/anvil/v1/run':run_operation, '/anvil/v1/verify':verify,
        '/anvil/v1/compare':compare_requests, '/anvil/v1/union':union_entry,
        # 综合入口的路径别名，均指向同一独立实现与凭证格式。
        '/anvil/v1/crt_union':union_entry, '/anvil/v1/general_crt':union_entry}
