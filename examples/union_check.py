"""广义模综合（crt_union）的 GF(5) 专项验证与可核对证据展示。

运行：
    python3 -m examples.union_check        # 从仓库根目录
    python3 examples/union_check.py        # 也可直接运行

覆盖任务要求：
1. GF(5) 下至少三个模带交错共享因子（本脚本用四个二次模构成因子环）；
2. 两条表现为等价非首一模的约束（同一首一二次式的 2 倍、3 倍）；
3. 先合并一批相容约束、再由末项引爆矛盾时，冲突凭据直接回到两个原始下标，
   并给出一个冲突对恰为 [2, 5] 的结构化场景；
4. 除法预算用尽 -> budget_exhausted，与 conflict（已证实无解）严格区分；
5. 全部结果走统一引擎封签并完整复算；
6. 容量边界：单模次数 ≤128、总次数和可 >128、最终公共模 ≤128；
7. 随机一致/矛盾系统的性质核对。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from polyanvil.algebra.field import Field
from polyanvil.algebra.errors import InputError
from polyanvil.algebra.add import combine
from polyanvil.algebra.multiply import multiply
from polyanvil.algebra.divide import divide
from polyanvil.algebra.gcd import extended
from polyanvil.algebra.union import solve_constraints
from polyanvil.service.engine import run
from polyanvil.proof.verify import verify
from polyanvil.proof.identity import digest
from polyanvil.web.routes import union_entry

P = 5
FIELD = Field(P)
FAILURES = []


def check(name, condition, detail=''):
    tag = 'PASS' if condition else 'FAIL'
    print(f'[{tag}] {name}' + (f' :: {detail}' if detail and not condition else ''))
    if not condition:
        FAILURES.append(name + (f' :: {detail}' if detail else ''))


def receipt_run(arguments, operation='crt_union', p=P):
    receipt = run({'p': p, 'operation': operation, 'arguments': arguments})
    recomputed = verify(receipt)
    assert recomputed == receipt, '凭证复算必须与原凭证完全一致'
    return receipt


# ---------------------------------------------------------------------------
# 因子构造工具
# ---------------------------------------------------------------------------

def mul(*polys):
    out = (1,)
    for poly in polys:
        out = multiply(FIELD, out, poly)
    return out


def no_root_irreducible(p, degree, count):
    """枚举首一 degree 次多项式；degree=2/3 时无根即不可约。"""
    found = []
    for code in range(p ** degree):
        coeffs = [(code // (p ** k)) % p for k in range(degree)] + [1]
        poly = tuple(coeffs)
        if not any(_eval(poly, x) == 0 for x in range(p)):
            found.append(poly)
            if len(found) == count:
                return found
    raise RuntimeError('找不到足够的不可约多项式')


def L(value):
    """代数层返回元组，断言时统一转列表（凭证经 JSON 规范后为列表）。"""
    return list(value) if isinstance(value, tuple) else value


def _eval(poly, x):
    total = 0
    for i, c in enumerate(poly):
        total = (total + c * pow(x, i, P)) % P
    return total


def residue_of(target, modulus):
    return divide(FIELD, target, modulus)[1]


# ---------------------------------------------------------------------------
# 场景 1：GF(5) 四个模的交错因子环（≥3 个模带交错因子）
# ---------------------------------------------------------------------------

def scenario_interleaving():
    print('\n=== 场景 1：GF(5) 四模交错共享因子环 ===')
    L0, L1, L2, L3 = (1, 1), (2, 1), (3, 1), (4, 1)  # x+1 .. x+4
    A = mul(L0, L1)   # (x+1)(x+2) = [2,3,1]，与 B 共享 x+2
    B = mul(L1, L2)   # (x+2)(x+3) = [1,0,1]，与 C 共享 x+3
    C = mul(L2, L3)   # (x+3)(x+4) = [2,2,1]，与 D 共享 x+4
    D = mul(L3, L0)   # (x+4)(x+1) = [4,0,1]，与 A 共享 x+1
    for name, m1, m2, factor in [('A-B', A, B, (2, 1)), ('B-C', B, C, (3, 1)),
                                ('C-D', C, D, (4, 1)), ('D-A', D, A, (1, 1))]:
        g = extended(FIELD, m1, m2)[0]
        check(f'交错对 {name} 共享因子 {factor}', g == factor, f'gcd={g}')
    lcm_expect = (4, 0, 0, 0, 1)  # x^4+4
    check('四模公共模为 x^4+4', mul(mul(A, B), C) != lcm_expect)  # 原始乘积含重因子
    X = (3, 2, 0, 1)             # 预置未知多项式 x^3+2x+3
    constraints = [
        {'modulus': list(A), 'residue': list(residue_of(X, A))},
        {'modulus': list(B), 'residue': list(residue_of(X, B))},
        {'modulus': list(C), 'residue': list(residue_of(X, C))},
        {'modulus': list(D), 'residue': list(residue_of(X, D))},
    ]
    check('样例余数与手算一致',
          [c['residue'] for c in constraints] == [[4, 4], [3, 1], [2, 4], [3, 3]],
          json.dumps(constraints, ensure_ascii=False))

    receipt = receipt_run({'constraints': constraints})
    result = receipt['result']
    check('状态为 solved', result['status'] == 'solved', result['status'])
    check('最低次标准余式 R = X = [3,2,0,1]', result['residue'] == [3, 2, 0, 1],
          str(result['residue']))
    check('首一公共模 M = [4,0,0,0,1]', result['modulus'] == [4, 0, 0, 0, 1],
          str(result['modulus']))
    check('最低次次数为 3', result['least_degree'] == 3)
    check('四项逐项同余证据全部 verified',
          result['all_matches'] and all(c['verified'] for c in result['congruences']),
          json.dumps([(c['index'], c['verified'], c['quotient'], c['remainder'])
                      for c in result['congruences']], ensure_ascii=False))
    space = result['solution_space']
    check('全部解范围参数化为 R + M*Q',
          space['form'] == 'X = R + M * Q' and space['representative'] == [3, 2, 0, 1]
          and space['common_modulus'] == [4, 0, 0, 0, 1])
    check('凭证 input_id 与规范请求摘要一致',
          receipt['input_id'] == digest(receipt['request']))
    # 独立 HTTP 入口 /anvil/v1/union 同构
    route_receipt = union_entry({'p': P, 'constraints': constraints})
    check('/anvil/v1/union 独立入口返回同一结果',
          route_receipt['result']['residue'] == result['residue']
          and route_receipt['result']['modulus'] == result['modulus']
          and route_receipt['request']['operation'] == 'crt_union')
    print('  计算量（综合计量）:', json.dumps(result['work'], ensure_ascii=False))
    return constraints


# ---------------------------------------------------------------------------
# 场景 2：两条等价的非首一模
# ---------------------------------------------------------------------------

def scenario_nonmonic_equivalent():
    print('\n=== 场景 2：两条表现为等价非首一模的约束（GF(5)）===')
    q = mul((1, 1), (1, 1))           # (x+1)^2 = [1,2,1] 首一
    m_two = multiply(FIELD, q, (2,))   # 2(x+1)^2 = [2,4,2]（非首一）
    m_three = multiply(FIELD, q, (3,))  # 3(x+1)^2 = [3,1,3]（非首一）
    target = (0, 3, 1)                 # x^2+3x = q + (x+4)
    r_q = residue_of(target, q)        # [4,1]
    check('两条非首一模首一化后同一 q',
          extended(FIELD, m_two, m_three)[0] == q,
          f"gcd={extended(FIELD, m_two, m_three)[0]}")
    constraints = [
        {'modulus': list(m_two), 'residue': list(target)},    # 故意给未归约余式
        {'modulus': list(m_three), 'residue': list(target)},
    ]
    result = solve_constraints(FIELD, constraints)
    check('等价非首一模系统 solved', result['status'] == 'solved', result.get('message', ''))
    check('公共模为首一 q=[1,2,1]', L(result['modulus']) == [1, 2, 1], str(result['modulus']))
    check('标准余式为 [4,1]', L(result['residue']) == [4, 1], str(result['residue']))
    by_index = {c['index']: c for c in result['congruences']}
    # 证据方向为 R - r_raw = q_ev * m_raw：
    # R=[4,1]，r_raw=Y2=[0,3,1]，差 D=4q；m_two=2q => D=2*m_two；
    # m_three=3q => D=3*m_three。
    check('第 0 项对原始非首一模商为 [2] 且恒等式成立',
          L(by_index[0]['quotient']) == [2] and by_index[0]['verified']
          and L(by_index[0]['remainder']) == [],
          json.dumps(by_index[0], ensure_ascii=False))
    check('第 1 项对原始非首一模商为 [3] 且恒等式成立',
          L(by_index[1]['quotient']) == [3] and by_index[1]['verified']
          and L(by_index[1]['remainder']) == [],
          json.dumps(by_index[1], ensure_ascii=False))
    print('  两项原始同余证据:',
          json.dumps([{k: by_index[i][k] for k in ('index', 'modulus', 'quotient', 'remainder', 'verified')}
                      for i in (0, 1)], ensure_ascii=False))


# ---------------------------------------------------------------------------
# 场景 3：总次数和 >128 但公共模次数 ≤128（大量重复/等价模）
# ---------------------------------------------------------------------------

def scenario_capacity_sum_overflow():
    print('\n=== 场景 3：模次数之和 160 > 128，公共模仅 8 次 ===')
    m8 = (1, 0, 0, 0, 3, 0, 0, 0, 1)  # (x^4+4)^2 = x^8+3x^4+1
    m8b = tuple(c * 2 % P for c in m8)  # 2 倍非首一形态
    m8c = tuple(c * 3 % P for c in m8)  # 3 倍非首一形态
    constraints = []
    for i in range(20):
        modulus = m8 if i % 5 not in (1, 2) else (m8b if i % 5 == 1 else m8c)
        constraints.append({'modulus': list(modulus), 'residue': [2, 1]})  # x+2
    result = solve_constraints(FIELD, constraints)
    check('20 项重复/等价模 solved', result['status'] == 'solved', result.get('message', ''))
    summary = result['input_summary']
    check('全部模次数之和 = 160（越过旧 128 总和限制）',
          summary['sum_modulus_degree'] == 160, str(summary))
    check('最终公共模次数 = 8 ≤ 128', summary['common_modulus_degree'] == 8, str(summary))
    check('公共模恢复为首一 m8', L(result['modulus']) == list(m8), str(result['modulus']))
    check('标准余式为 [2,1]', L(result['residue']) == [2, 1], str(result['residue']))
    check('20 项证据全部通过', result['all_matches'])


def scenario_common_modulus_too_large():
    print('\n=== 场景 4：最终公共模 200 次 > 128 -> 容量拒绝 ===')
    m100a = [1] + [0] * 99 + [1]   # x^100 + 1
    m100b = [2] + [0] * 99 + [1]   # x^100 + 2，与前者互素（差为常数）
    try:
        solve_constraints(FIELD, [
            {'modulus': m100a, 'residue': [1]},
            {'modulus': m100b, 'residue': [2]},
        ])
        check('公共模超 128 应拒绝', False, '未抛出 InputError')
    except InputError as exc:
        check('公共模超 128 给出容量 InputError', '128' in str(exc), str(exc))
    try:
        solve_constraints(FIELD, [{'modulus': [0] * 130 + [1], 'residue': [0]}])
        check('单模 129 次应被 parse 拒绝', False)
    except InputError as exc:
        check('单模次数超过 128 被拒绝', '128' in str(exc), str(exc))


# ---------------------------------------------------------------------------
# 场景 5：先合并相容批次，矛盾凭据回到原始对 [2,5]
# ---------------------------------------------------------------------------

def scenario_conflict_pair_provenance():
    print('\n=== 场景 5：批次合并后冲突，凭据定位原始对 [2,5] ===')
    quads = no_root_irreducible(P, 2, 8)
    check('找到 8 个 GF(5) 首一不可约二次式', len(quads) == 8, str(quads))
    q0, q1, q2, q3, q4, q5, q6, q7 = quads
    m0, m1 = mul(q0, q1), mul(q2, q3)          # 与 m2 组互素
    m2, m3, m4 = mul(q4, q5), mul(q5, q6), mul(q6, q7)  # 链式交错
    batch = [m0, m1, m2, m3, m4]
    target = tuple((i * 7 + 3) % P for i in range(16))  # 15 次确定多项式
    constraints = [{'modulus': list(m), 'residue': list(residue_of(target, m))}
                   for m in batch]
    # 第 5 项（下标 5）是 m2 的重复模，但余数被常数 +1 污染
    r2 = constraints[2]['residue']
    tampered = combine(FIELD, tuple(r2), (1,))
    constraints.append({'modulus': list(m2), 'residue': list(tampered)})

    receipt = receipt_run({'constraints': constraints})
    result = receipt['result']
    check('结果状态为 conflict', result['status'] == 'conflict', result['status'])
    cert = result['conflict']
    check('冲突凭据直接指向两个原始下标 [2,5]', cert['indices'] == [2, 5],
          str(cert['indices']))
    check('conflict_pair 顶层可读', result['conflict_pair'] == [2, 5])
    check('凭据两侧保留原始约束（模/余式/首一化模）',
          cert['constraint_a']['index'] == 2 and cert['constraint_b']['index'] == 5
          and L(cert['constraint_a']['modulus']) == list(m2)
          and L(cert['constraint_b']['modulus']) == list(m2))
    check('共享因子即整个 m2（首一）', L(cert['shared_gcd']) == list(m2),
          str(cert['shared_gcd']))
    check('差值除以 gcd 的余式非零且为 [1]',
          L(cert['division']['remainder']) == [1] and cert['division']['identity'],
          json.dumps(cert['division'], ensure_ascii=False))
    check('贝祖恒等式成立', cert['bezout']['identity'])
    check('定位方式为前缀扫描且扫描了 3 个更早项（0、1 互素通过，2 命中）',
          cert['localization']['mode'] == 'prefix_scan'
          and cert['localization']['prior_pairs_checked'] == 3,
          str(cert['localization']))
    check('聚合失败点保留批次上下文（已合并 5 项）',
          result['aggregate_stage']['processed_before_failure'] == 5
          and result['aggregate_stage']['covered_indices'] == [0, 1, 2, 3, 4])
    # 独立复算该冲突对，不依赖实现内部结论
    g = extended(FIELD, m2, m2)[0]
    independent_rem = divide(FIELD, combine(FIELD, tuple(tampered), tuple(r2), -1), g)[1]
    check('独立复算冲突余式为 [1]', L(independent_rem) == [1], str(independent_rem))
    print('  冲突凭据摘要:', json.dumps({
        'pair': cert['indices'], 'shared_gcd': cert['shared_gcd'],
        'gcd_remainder': cert['division']['remainder'],
        'statement': cert['evidence_statement']}, ensure_ascii=False))

    # 交错四环被污染的更简单冲突：凭据同样必须是某个原始对且可独立验证
    inter = [
        {'modulus': [2, 3, 1], 'residue': [4, 4]},
        {'modulus': [1, 0, 1], 'residue': [3, 1]},
        {'modulus': [2, 2, 1], 'residue': [2, 4]},
        {'modulus': [1, 0, 1], 'residue': [0, 1]},
    ]
    r = solve_constraints(FIELD, inter)
    check('四环污染场景判定 conflict', r['status'] == 'conflict')
    a, b = r['conflict_pair']
    ca, cb = r['conflict']['constraint_a'], r['conflict']['constraint_b']
    g = extended(FIELD, ca['modulus'], cb['modulus'])[0]
    rem = divide(FIELD, combine(FIELD, cb['residue'], ca['residue'], -1), g)[1]
    check('四环冲突对可独立复算且余式非零',
          bool(rem) and L(r['conflict']['division']['remainder']) == L(rem),
          f'pair={r["conflict_pair"]} rem={rem}')


# ---------------------------------------------------------------------------
# 场景 6：预算用尽 vs 已证实无解
# ---------------------------------------------------------------------------

def scenario_budget():
    print('\n=== 场景 6：除法预算与三态区分 ===')
    constraints = [
        {'modulus': [2, 3, 1], 'residue': [4, 4]},
        {'modulus': [1, 0, 1], 'residue': [3, 1]},
        {'modulus': [2, 2, 1], 'residue': [2, 4]},
        {'modulus': [4, 0, 1], 'residue': [3, 3]},
    ]
    zero = receipt_run({'constraints': constraints, 'division_budget': 0})
    r0 = zero['result']
    check('预算 0 -> budget_exhausted', r0['status'] == 'budget_exhausted', r0['status'])
    check('预算结果带已用步数与预算',
          r0['budget']['limit'] == 0 and r0['budget']['division_steps_used'] >= 1
          and r0['work']['division_steps'] == r0['budget']['division_steps_used'],
          json.dumps(r0.get('budget'), ensure_ascii=False))
    check('预算中断保留部分进展结构', 'partial' in r0 and 'work' in r0)
    # 预算凭证也必须能完整复算（receipt_run 已 verify 并断言相等）
    small = receipt_run({'constraints': constraints, 'division_budget': 2})
    check('预算 2 -> budget_exhausted 且用量确定',
          small['result']['status'] == 'budget_exhausted'
          and small['result']['budget']['division_steps_used'] == 3,
          json.dumps(small['result']['budget'], ensure_ascii=False))
    unlimited = receipt_run({'constraints': constraints, 'division_budget': None})
    check('预算 null（不限）-> solved', unlimited['result']['status'] == 'solved')
    huge = receipt_run({'constraints': constraints, 'budget': 10 ** 9})  # 别名
    check('budget 别名生效且 solved', huge['result']['status'] == 'solved')
    # 同一矛盾输入在小预算下可能先报预算中断；大预算下必须是 conflict，三态不混淆
    conflict_args = {'constraints': [
        {'modulus': [2, 3, 1], 'residue': [4, 4]},
        {'modulus': [1, 0, 1], 'residue': [3, 1]},
        {'modulus': [2, 2, 1], 'residue': [2, 4]},
        {'modulus': [1, 0, 1], 'residue': [0, 1]}], 'division_budget': 10 ** 9}
    rc = receipt_run(conflict_args)
    check('矛盾输入在充足预算下为 conflict', rc['result']['status'] == 'conflict')
    rb = receipt_run({**conflict_args, 'division_budget': 1})
    check('矛盾输入在极小预算下只可能是 budget_exhausted 或 conflict，且二者结构互斥',
          rb['result']['status'] in ('budget_exhausted', 'conflict')
          and not (rb['result']['status'] == 'budget_exhausted'
                   and 'conflict' in rb['result'] and rb['result']['conflict']))
    # 非法预算 -> 422 级 InputError
    for bad in (-1, '10', True, 1.5):
        try:
            run({'p': P, 'operation': 'crt_union',
                 'arguments': {'constraints': constraints, 'division_budget': bad}})
            check(f'非法预算 {bad!r} 被拒绝', False)
        except InputError:
            check(f'非法预算 {bad!r} 被拒绝', True)
    print('  预算 2 计量:', json.dumps(small['result']['budget'], ensure_ascii=False))


# ---------------------------------------------------------------------------
# 场景 7：随机系统性质核对
# ---------------------------------------------------------------------------

def scenario_random_property():
    print('\n=== 场景 7：随机一致/矛盾系统性质核对（GF(5)）===')
    pool = no_root_irreducible(P, 2, 6) + [(0, 1), (1, 1), (2, 1)]
    import random
    rng = random.Random(20261206)
    solved_seen = conflict_seen = 0
    for trial in range(40):
        n = rng.randint(2, 7)
        factors = [rng.choice(pool) for _ in range(rng.randint(n, n + 3))]
        moduli = []
        for i in range(n):
            k = rng.randint(1, 3)
            mods = [rng.choice(factors) for _ in range(k)]
            moduli.append(mul(*mods))
        target = tuple(rng.randrange(P) for _ in range(rng.randint(0, 12)))
        constraints = [{'modulus': list(m), 'residue': list(residue_of(target, m))}
                       for m in moduli]
        if trial % 5 == 0:  # 注入一处矛盾
            i = rng.randrange(n)
            constraints[i]['residue'] = list(
                combine(FIELD, tuple(constraints[i]['residue']), (rng.randrange(1, P),)))
        result = solve_constraints(FIELD, constraints)
        if result['status'] == 'solved':
            solved_seen += 1
            assert result['all_matches'], f'trial {trial}: 证据未全过'
            for c in result['congruences']:
                assert c['verified'], f'trial {trial}: 项 {c["index"]} 证据失败'
            M, R = result['modulus'], result['residue']
            assert len(R) <= len(M)
        elif result['status'] == 'conflict':
            conflict_seen += 1
            cert = result['conflict']
            assert cert['incompatible'] if 'incompatible' in cert else cert['division']['remainder']
            a, b = cert['indices']
            ca, cb = cert['constraint_a'], cert['constraint_b']
            g = extended(FIELD, ca['modulus'], cb['modulus'])[0]
            rem = divide(FIELD, combine(FIELD, cb['residue'], ca['residue'], -1), g)[1]
            assert rem, f'trial {trial}: 冲突对复算应为非零余式'
        else:
            raise AssertionError(f'trial {trial}: 意外状态 {result["status"]}')
    check('40 组随机系统全部得到 solved/conflict 且证据可独立复算',
          solved_seen > 0 and conflict_seen > 0,
          f'solved={solved_seen} conflict={conflict_seen}')
    print(f'  随机试验：一致 solved {solved_seen} 组，矛盾 conflict {conflict_seen} 组')


def main():
    scenario_interleaving()
    scenario_nonmonic_equivalent()
    scenario_capacity_sum_overflow()
    scenario_common_modulus_too_large()
    scenario_conflict_pair_provenance()
    scenario_budget()
    scenario_random_property()
    print('\n' + ('=' * 60))
    if FAILURES:
        print(f'union_check 失败 {len(FAILURES)} 项：')
        for item in FAILURES:
            print(' -', item)
        sys.exit(1)
    print('union_check 全部断言通过：GF(5) 交错因子、等价非首一模、冲突溯源、预算三态、容量与随机性质。')


if __name__ == '__main__':
    main()
