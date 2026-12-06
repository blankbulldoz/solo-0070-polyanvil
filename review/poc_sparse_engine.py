"""概念验证：把幂流程的内部表示换成稀疏 dict，公共输出与凭证保持字节级一致。

做法：用 review/instrument.py 的稀疏原语实现一个稀疏 QuotientRing 与稀疏 modular_power，
其每一步余式在密封前转回 tuple；与 service.engine.run 的真实结果做
  1) 逐比特余式与步骤字段相等；
  2) receipt_id / input_id 完全相等（同一规范请求、同一规范结果）；
  3) verify 仍可完整复算。
不修改 polyanvil 包内任何文件。
"""
import copy
import json
import sys

sys.path.insert(0, '/workspace')
sys.path.insert(0, '/workspace/review')

from polyanvil.algebra.field import Field
from polyanvil.algebra.poly import trim, parse
from polyanvil.service.engine import run
from polyanvil.proof.receipt import seal
from polyanvil.proof.verify import verify
from polyanvil.proof.identity import canonical
from cases import build
from instrument import to_sparse, to_dense, sparse_multiply_count, sparse_divide_count


class SparseQuotientRing:
    """内部全程 dict；仅在对外取结果时转回 tuple。"""

    def __init__(self, field, modulus_tuple):
        self.field = field
        self.modulus, _, _ = to_sparse(modulus_tuple)

    def reduce(self, value_tuple):
        value, _, _ = to_sparse(value_tuple)
        _, r, _, _ = sparse_divide_count(self.field, value, self.modulus)
        out, _, _ = to_dense(r)
        return out

    def multiply_tuple(self, left_tuple, right_tuple):
        left, _, _ = to_sparse(left_tuple)
        right, _, _ = to_sparse(right_tuple)
        product, _ = sparse_multiply_count(self.field, left, right)
        _, r, _, _ = sparse_divide_count(self.field, product, self.modulus)
        out, _, _ = to_dense(r)
        return out


def sparse_modular_power(field, base, modulus, exponent):
    ring = SparseQuotientRing(field, modulus)
    result = ring.reduce((1,))
    base_red = ring.reduce(base)
    steps = []
    for bit in bin(exponent)[2:] if exponent else '':
        result = ring.multiply_tuple(result, result)
        if bit == '1':
            result = ring.multiply_tuple(result, base_red)
        steps.append({'bit': int(bit), 'residue': result})
    return result, steps


def main():
    summary = []
    for name, case in build().items():
        if case['operation'] != 'power':
            continue
        field = Field(case['p'])
        args = case['arguments']
        base = parse(field, args['base'])
        modulus = parse(field, args['modulus'])
        exponent = args['exponent']

        official = run({'p': case['p'], 'operation': 'power', 'arguments': args})
        sparse_res, sparse_steps = sparse_modular_power(field, base, modulus, exponent)

        # 用与 operations/residue_power.py 完全相同的入参形状重新密封
        norm_args = {'base': base, 'modulus': modulus, 'exponent': exponent}
        sparse_receipt = seal(field, 'power', norm_args,
                              {'residue': sparse_res, 'steps': sparse_steps})
        assert sparse_receipt['receipt_id'] == official['receipt_id'], name
        assert sparse_receipt['input_id'] == official['input_id'], name
        assert canonical(sparse_receipt['result']) == canonical(official['result']), name
        verify(json.loads(json.dumps(sparse_receipt)))  # 稀疏引擎产物仍可复算
        summary.append({'case': name,
                        'receipt_id_match': True,
                        'result_equal': canonical(sparse_receipt['result']) == canonical(official['result']),
                        'reverify_ok': True,
                        'residue_len': len(sparse_res),
                        'residue_nnz': sum(map(bool, sparse_res))})
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
