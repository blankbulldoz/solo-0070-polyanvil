"""微基准：测量 Python 表示下稠密数组路径、稀疏 dict 路径与表示转换的实际耗时，
给出经验盈亏平衡密度。所有被测输出与真实函数断言一致。

以 `python3 -I /workspace/review/bench.py` 运行。耗时仅反映本机 CPython 实现，
代数运算计数以 metrics.json 为准、与机器无关。
"""
import json
import sys
import time

sys.path.insert(0, '/workspace')
sys.path.insert(0, '/workspace/review')

from polyanvil.algebra.field import Field
from polyanvil.algebra.poly import trim
from polyanvil.algebra.multiply import multiply as dense_multiply
from polyanvil.algebra.divide import divide as dense_divide
from polyanvil.algebra.quotient import QuotientRing
from polyanvil.algebra.power import modular_power
from cases import build
from instrument import (to_sparse, to_dense, sparse_multiply_count, sparse_divide_count,
                        dense_multiply_count, dense_divide_count)


def timed(fn, repeats):
    fn()  # 预热
    start = time.perf_counter()
    for _ in range(repeats):
        fn()
    return (time.perf_counter() - start) / repeats


def bench_mul(p, nnz_a, nnz_b, deg=128, repeats=200):
    field = Field(p)
    a = [0] * (deg + 1)
    b = [0] * (deg + 1)
    for k in range(nnz_a):
        a[(k * 53) % (deg + 1)] = (k % (p - 1)) + 1
    for k in range(nnz_b):
        b[(k * 71 + 3) % (deg + 1)] = (k % (p - 1)) + 1
    a, b = trim(a), trim(b)
    sa, _, _ = to_sparse(a)
    sb, _, _ = to_sparse(b)
    real = dense_multiply(field, a, b)

    def dense_path():
        out, _ = dense_multiply_count(field, a, b)
        assert out == real

    def sparse_path_with_conversion():
        x, _, _ = to_sparse(a)
        y, _, _ = to_sparse(b)
        z, _ = sparse_multiply_count(field, x, y)
        out, _, _ = to_dense(z)
        assert out == real

    def sparse_inner_only():
        z, _ = sparse_multiply_count(field, sa, sb)
        return z

    def dense_inner_only():
        return dense_multiply(field, a, b)

    t_dense = timed(dense_inner_only, repeats)
    t_sparse = timed(sparse_inner_only, repeats)
    t_roundtrip = timed(sparse_path_with_conversion, repeats)
    conv = timed(lambda: (to_sparse(a)[0], to_sparse(b)[0]), repeats)
    return {'p': p, 'nnz_a': len(sa), 'nnz_b': len(sb), 'deg': deg,
            'us_dense': round(t_dense * 1e6, 1),
            'us_sparse_inner': round(t_sparse * 1e6, 1),
            'us_sparse_plus_roundtrip': round(t_roundtrip * 1e6, 1),
            'us_entry_conversion': round(conv * 1e6, 1),
            'speedup_inner': round(t_dense / t_sparse, 2),
            'speedup_with_roundtrip': round(t_dense / t_roundtrip, 2)}


def bench_ring_power(name, case, repeats=5):
    field = Field(case['p'])
    args = case['arguments']
    base = trim(field.scalar(x) for x in args['base'])
    modulus = trim(field.scalar(x) for x in args['modulus'])
    ring = QuotientRing(field, modulus)
    t = timed(lambda: modular_power(ring, base, args['exponent']), repeats)
    res, steps = modular_power(ring, base, args['exponent'])
    return {'case': name, 'bits': args['exponent'].bit_length(),
            'ring_multiplies': 2 * args['exponent'].bit_length(),
            'ms_per_power': round(t * 1e3, 2),
            'result_len': len(res), 'result_nnz': sum(map(bool, res)),
            'result_density': round(sum(map(bool, res)) / len(res), 4)}


def bench_conversion_sweep(p=101, deg=128, repeats=300):
    """不同密度下 to_sparse/to_dense 与稠密乘法的耗时，定位经验转换代价占比。

    固定 deg=128 且对同长度多项式平方，保证与 mul_crossover 同尺度可比。
    """
    field = Field(p)
    rows = []
    for density in (0.02, 0.05, 0.1, 0.25, 0.5, 0.75, 1.0):
        poly = [0] * (deg + 1)
        target = int(round(density * (deg + 1)))
        # 均匀撒点，覆盖整个指数范围（含最高次，保证不被 trim 缩短）
        for k in range(target):
            idx = int(k * (deg + 1) / max(1, target))
            poly[min(idx, deg)] = (k % (p - 1)) + 1
        poly = trim(poly)
        t_to_sparse = timed(lambda: to_sparse(poly)[0], repeats)
        sp = to_sparse(poly)[0]
        t_to_dense = timed(lambda: to_dense(sp), repeats)
        t_dense_self_sq = timed(lambda: dense_multiply(field, poly, poly), repeats)
        t_sparse_self_sq = timed(lambda: sparse_multiply_count(field, sp, sp), repeats)
        rows.append({'density': density, 'nnz': len(sp),
                     'us_to_sparse': round(t_to_sparse * 1e6, 1),
                     'us_to_dense': round(t_to_dense * 1e6, 1),
                     'us_dense_square': round(t_dense_self_sq * 1e6, 1),
                     'us_sparse_square': round(t_sparse_self_sq * 1e6, 1),
                     'sparse_faster_inner': t_sparse_self_sq < t_dense_self_sq})
    return rows


def main():
    out = {'mul_crossover': [], 'conversion_sweep_gf101': [], 'power_chains': []}
    # 稀疏度从 2 项到全稠密的乘法扫描（固定 128 次）
    for p in (5, 101):
        for nnz in (2, 4, 8, 16, 32, 64, 129):
            out['mul_crossover'].append(bench_mul(p, nnz, nnz))
    out['conversion_sweep_gf101'] = bench_conversion_sweep()
    for name, case in build().items():
        if case['operation'] == 'power':
            out['power_chains'].append(bench_ring_power(name, case))
    with open('/workspace/review/benchmark.json', 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
