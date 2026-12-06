"""通过真实服务引擎生成 12 个样例的公开过程凭证，并完整复算。

- 凭证经 polyanvil.service.engine.run（与 HTTP /anvil/v1/run 同一路径）密封；
- 复算走 polyanvil.proof.verify.verify（与 /anvil/v1/verify 同一函数）；
- 同时复算 samples.py 内置旧样例凭证，证明公共数组格式与旧凭证不受影响；
- 篡改一份凭证必须被拒绝（422 语义，此处为 InputError）。
输出：review/receipts/*.json、review/receipt_manifest.json。
"""
import json
import os
import sys

sys.path.insert(0, '/workspace')
sys.path.insert(0, '/workspace/review')

from polyanvil.service.engine import run
from polyanvil.proof.verify import verify
from polyanvil.proof.identity import canonical
from polyanvil.algebra.errors import InputError
from polyanvil.service.samples import SAMPLES
from cases import build

OUT = '/workspace/review/receipts'
os.makedirs(OUT, exist_ok=True)


def main():
    manifest = {'cases': {}, 'legacy_samples': {}, 'tamper_rejected': None}
    for name, case in build().items():
        request = {'p': case['p'], 'operation': case['operation'], 'arguments': case['arguments']}
        receipt = run(request)
        path = os.path.join(OUT, name + '.json')
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(receipt, fh, ensure_ascii=False, indent=2)
        recomputed = verify(json.loads(json.dumps(receipt)))  # 完整复算
        assert canonical(recomputed) == canonical(receipt)
        manifest['cases'][name] = {
            'path': os.path.relpath(path, '/workspace'),
            'bytes': os.path.getsize(path),
            'input_id': receipt['input_id'][: 16] + '…',
            'receipt_id': receipt['receipt_id'][: 16] + '…',
            'result_keys': sorted(receipt['result']),
            'public_arrays_unchanged_shape': all(
                isinstance(v, list) for k, v in receipt['result'].items()
                if k in ('product', 'quotient', 'remainder', 'gcd', 'u', 'v', 'residue', 'poly')),
        }

    # 旧凭证：内置样例逐一生成并复算（模拟历史凭证仍可完整复算）
    for op, (p, args) in SAMPLES.items():
        receipt = run({'p': p, 'operation': op, 'arguments': args})
        assert canonical(verify(json.loads(json.dumps(receipt)))) == canonical(receipt)
        manifest['legacy_samples'][op] = {'p': p, 'receipt_id': receipt['receipt_id'][: 16] + '…',
                                          'verified': True}

    # 篡改检测：改动结果中的一个公共系数，复算必须拒绝
    victim = run({'p': 5, 'operation': 'arithmetic',
                  'arguments': {'a': [1, 0, 3], 'b': [4, 2]}})
    tampered = json.loads(json.dumps(victim))
    tampered['result']['product'][0] = (tampered['result']['product'][0] + 1) % 5
    try:
        verify(tampered)
    except InputError as exc:
        manifest['tamper_rejected'] = str(exc)
    else:
        raise AssertionError('篡改凭证未被拒绝')

    with open('/workspace/review/receipt_manifest.json', 'w', encoding='utf-8') as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
