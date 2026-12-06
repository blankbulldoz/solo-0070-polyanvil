"""两类输入的实际计算量对比：重复约束很多 vs 多数模互素（GF(5)）。

运行：
    python3 -m examples.union_bench
    python3 examples/union_bench.py

通过新的综合入口 ``solve_constraints`` 测量确定性计量（带余除法调用数、
消项步数、扩展欧几里得次数）与墙钟时间（多次取中位数），并额外测量
朴素两两 gcd 预检的工作量作为对照。两类输入都断言求解正确。
"""
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from polyanvil.algebra.field import Field
from polyanvil.algebra.add import combine
from polyanvil.algebra.multiply import multiply
from polyanvil.algebra.divide import divide
from polyanvil.algebra.gcd import extended
from polyanvil.algebra.union import solve_constraints
from polyanvil.algebra.budget import DivisionMeter
from polyanvil.service.engine import run
from polyanvil.proof.verify import verify

P = 5
FIELD = Field(P)
REPEATS = 7


def eval_poly(poly, x):
    return sum(c * pow(x, i, P) for i, c in enumerate(poly)) % P


def irreducible(p, degree, count):
    """首一 degree 次且无根 => degree 2/3 不可约。"""
    found = []
    for code in range(p ** degree):
        poly = tuple((code // (p ** k)) % p for k in range(degree)) + (1,)
        if not any(eval_poly(poly, x) == 0 for x in range(p)):
            found.append(poly)
            if len(found) == count:
                return found
    raise RuntimeError('不可约多项式不足')


def mul_all(polys):
    out = (1,)
    for poly in polys:
        out = multiply(FIELD, out, poly)
    return out


def time_median(fn, repeats=REPEATS):
    samples = []
    last = None
    for _ in range(repeats):
        start = time.perf_counter()
        last = fn()
        samples.append((time.perf_counter() - start) * 1000)
    return statistics.median(samples), last


def pairwise_pass(constraints):
    """朴素两两兼容性预检：对每对原始约束求 gcd 并核对余数差。"""
    meter = DivisionMeter(None)
    pairs = 0
    start = time.perf_counter()
    bad = None
    for i in range(len(constraints)):
        mi, ri = constraints[i]['modulus'], constraints[i]['residue']
        for j in range(i + 1, len(constraints)):
            mj, rj = constraints[j]['modulus'], constraints[j]['residue']
            pairs += 1
            g = extended(FIELD, tuple(mi), tuple(mj), meter)[0]
            diff = combine(FIELD, tuple(rj), tuple(ri), -1)
            rem = divide(FIELD, diff, g, meter)[1]
            if rem and bad is None:
                bad = (i, j)
    elapsed = (time.perf_counter() - start) * 1000
    return {'pairs': pairs, 'gcd_calls': pairs, 'division_calls': meter.calls,
            'division_steps': meter.steps, 'elapsed_ms': elapsed, 'first_bad': bad}


def build_duplicates():
    """120 条约束：同一 10 次首一模的重复，部分以 2 倍/3 倍非首一形态出现。

    全部模次数之和 = 120*10 = 1200（>128），公共模次数仅 10。
    """
    m10 = (2, 0, 0, 0, 0, 3, 0, 0, 0, 0, 1)  # x^10 + 3x^5 + 2（首一，10 次）
    m2 = tuple(c * 2 % P for c in m10)
    m3 = tuple(c * 3 % P for c in m10)
    constraints = []
    for i in range(120):
        modulus = m10 if i % 7 not in (0, 3) else (m2 if i % 7 == 0 else m3)
        constraints.append({'modulus': list(modulus), 'residue': [2, 1]})  # x+2
    return constraints, {'name': '重复约束很多', 'n': 120, 'sum_degree': 1200,
                          'common_degree': 10, 'expect_R': [2, 1], 'expect_M': list(m10)}


def build_coprime():
    """24 条多数互素约束：24 个两两互素的 GF(5) 首一不可约三次式。

    模次数之和 = 24*3 = 72；公共模（乘积）次数 72 ≤128。
    """
    cubics = irreducible(P, 3, 24)
    target = tuple((i * 13 + 2) % P for i in range(31))  # 30 次确定多项式
    constraints = []
    for m in cubics:
        r = divide(FIELD, target, m)[1]
        constraints.append({'modulus': list(m), 'residue': list(r)})
    return constraints, {'name': '多数模互素', 'n': 24, 'sum_degree': 72,
                          'common_degree': 72, 'expect_R': list(target),
                          'expect_M': list(mul_all(cubics))}


def run_class(spec):
    constraints, meta = spec
    median_ms, result = time_median(lambda: solve_constraints(FIELD, constraints))
    assert result['status'] == 'solved', (meta['name'], result.get('status'), result.get('message'))
    assert result['all_matches'], meta['name']
    assert list(result['residue']) == meta['expect_R'], meta['name'] + ' 余式不符'
    assert list(result['modulus']) == meta['expect_M'], meta['name'] + ' 公共模不符'
    # 服务入口 + 凭证复算同样正确
    receipt = run({'p': P, 'operation': 'crt_union', 'arguments': {'constraints': constraints}})
    verified = verify(receipt)
    assert verified == receipt
    pw = pairwise_pass(constraints)
    w = result['work']
    return {
        **meta,
        'median_ms': median_ms,
        'status': result['status'],
        'gcd_calls': w['gcd_calls'],
        'synth_calls': w['division_calls'],
        'synth_steps': w['division_steps'],
        'evidence_calls': w['evidence_division_calls'],
        'evidence_steps': w['evidence_division_steps'],
        'total_steps': w['division_steps'] + w['evidence_division_steps'],
        'receipt_id': receipt['receipt_id'][:12],
        'pairwise': pw,
    }


def print_table(rows):
    headers = ['输入类别', '约束数', '模次数和', '公共模次数', '综合gcd次数',
               '综合除法调用', '综合消项步', '证据消项步', '总消项步',
               '中位数ms(7次)']
    keys = ['name', 'n', 'sum_degree', 'common_degree', 'gcd_calls',
            'synth_calls', 'synth_steps', 'evidence_steps', 'total_steps', 'median_ms']
    table = []
    for row in rows:
        table.append([row['name'], row['n'], row['sum_degree'], row['common_degree'],
                      row['gcd_calls'], row['synth_calls'], row['synth_steps'],
                      row['evidence_steps'], row['total_steps'], f"{row['median_ms']:.3f}"])
    widths = [max(len(str(h)), *(len(str(r[i])) for r in table)) for i, h in enumerate(headers)]
    line = '  '.join(h.ljust(widths[i]) for i, h in enumerate(headers))
    print('\n' + line)
    print('-' * len(line))
    for r in table:
        print('  '.join(str(v).ljust(widths[i]) for i, v in enumerate(r)))
    print('\n朴素两两 gcd 预检对照（不计合并，仅判兼容性）：')
    ph = ['输入类别', '配对数', 'gcd调用', '除法调用', '消项步', '墙钟ms', '首冲突对']
    pk = ['name']
    ptable = [[r['name'], r['pairwise']['pairs'], r['pairwise']['gcd_calls'],
               r['pairwise']['division_calls'], r['pairwise']['division_steps'],
               f"{r['pairwise']['elapsed_ms']:.3f}", r['pairwise']['first_bad']] for r in rows]
    widths = [max(len(str(h)), *(len(str(r[i])) for r in ptable)) for i, h in enumerate(ph)]
    print('  '.join(h.ljust(widths[i]) for i, h in enumerate(ph)))
    print('-' * 72)
    for r in ptable:
        print('  '.join(str(v).ljust(widths[i]) for i, v in enumerate(r)))


def main():
    print('GF(5) 广义模综合实际计算量对比（Python 标准库，无第三方依赖）')
    dup = run_class(build_duplicates())
    cop = run_class(build_coprime())
    print_table([dup, cop])

    print('\n解读：')
    d, c = dup, cop
    print(f"1. 重复类：{d['n']} 条约束但只有 {d['common_degree']} 次公共模，"
          f"增量合并仅 {d['gcd_calls']} 次 gcd、{d['synth_steps']} 个综合消项步，"
          f"中位 {d['median_ms']:.3f} ms；两两预检需要 {d['pairwise']['pairs']} 对 gcd、"
          f"{d['pairwise']['division_steps']} 个消项步、{d['pairwise']['elapsed_ms']:.3f} ms。")
    print(f"2. 互素类：{c['n']} 个三次不可约模两两互素，合并中公共模逐阶增长到 "
          f"{c['common_degree']} 次，欧几里得链更长，综合消项步 {c['synth_steps']}、"
          f"含逐项证据共 {c['total_steps']} 步，中位 {c['median_ms']:.3f} ms；"
          f"两两预检 {c['pairwise']['pairs']} 对、{c['pairwise']['division_steps']} 步、"
          f"{c['pairwise']['elapsed_ms']:.3f} ms。")
    print('3. 两类输入都经引擎封签并完整复算通过；计数为确定性指标，墙钟随机器负载波动。')
    # 硬性断言：增量路径的 gcd 次数等于 n-1，远少于两两配对数
    assert d['gcd_calls'] == d['n'] - 1 and c['gcd_calls'] == c['n'] - 1
    assert d['pairwise']['pairs'] == d['n'] * (d['n'] - 1) // 2
    assert c['pairwise']['pairs'] == c['n'] * (c['n'] - 1) // 2
    print('\nunion_bench 完成：两类输入求解正确，计算量计量与对照已输出。')


if __name__ == '__main__':
    main()
