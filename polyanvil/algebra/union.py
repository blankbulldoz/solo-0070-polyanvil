"""共享因子模约束的独立综合入口（广义中国剩余定理）。

与 ``polyanvil.algebra.crt.merge`` 的互素合并不同，这里允许各模多项式
共享非平凡因子。算法按输入顺序做增量广义合并，维护：

- ``M``：已合并模的最小公倍式（首一）；
- ``R``：当前同余类中次数严格小于 ``deg M`` 的唯一标准余式；
- ``covered``：``M``/``R`` 所覆盖的原始约束下标。

每加入一条约束 ``(m, r)``，令 ``d = gcd(M, m)``。广义合并可解的充要条件是
``d | (r - R)``；若不成立，矛盾一定能落到某一对原始约束上
（广义 CRT 的两两兼容性判据），本模块在此时逐条回查此前的原始约束，
产出直接携带两个原始下标的冲突凭据，而不是只报告合并批次。

预算 ``division_budget`` 限制带余除法消项步数；预算越过即返回
``budget_exhausted``，与 ``conflict``（已证实无解）严格区分。
"""

from .add import combine, scale
from .multiply import multiply
from .divide import divide
from .gcd import extended
from .poly import parse, MAX_DEGREE
from .errors import InputError
from .budget import DivisionMeter, BudgetExhaustedError

MAX_CONSTRAINTS = 1024

SOLVED = 'solved'
CONFLICT = 'conflict'
BUDGET_EXHAUSTED = 'budget_exhausted'

_BUDGET_MESSAGE = (
    '除法消项步数预算已用尽，综合结果尚未判明；这是资源中断，'
    '不是已证实的矛盾（无解）。可提高预算或缩小输入后重试。'
)


def parse_constraint(field, entry, index):
    """把一条原始约束规范为域内系数数组（保留原始模的非首一形态）。"""
    if not isinstance(entry, dict) or set(entry) != {'modulus', 'residue'}:
        raise InputError(f'第 {index + 1} 项约束必须且只能包含 modulus 与 residue 字段')
    modulus = parse(field, entry['modulus'])
    residue = parse(field, entry['residue'])
    if not modulus:
        raise InputError(f'第 {index + 1} 项约束的模多项式不能为零')
    if len(modulus) < 2:
        raise InputError(f'第 {index + 1} 项约束的模次数必须为正，常数模不构成余式环约束')
    return {'index': index, 'modulus': modulus, 'residue': residue}


def reduce_record(field, record, meter=None):
    """首一化模并把余式归约到首一模之下（保留原始形态于 record）。"""
    modulus = record['modulus']
    monic = scale(field, modulus, field.inverse(modulus[-1]))
    reduced = divide(field, record['residue'], monic, meter)[1]
    record['monic_modulus'] = monic
    record['reduced'] = reduced
    return record


def budget_outcome(meter, partial=None, message=_BUDGET_MESSAGE):
    return {
        'status': BUDGET_EXHAUSTED,
        'reason': 'division_budget_exhausted',
        'message': message,
        'budget': {
            'limit': meter.limit,
            'division_steps_used': meter.steps,
            'division_calls': meter.calls,
            'gcd_calls': meter.gcd_calls,
            'stage': meter.stage,
        },
        'partial': partial or {'processed': 0},
        'work': meter.snapshot(),
    }


def _pair_certificate(field, left, right, meter):
    """计算两项*原始*约束在共享因子上的兼容性，返回可核对冲突凭据。

    ``left``/``right`` 均为含原始 ``modulus``/``residue`` 的记录；
    公因式直接对原始模求扩展欧几里得（返回首一 gcd，非首一模只是乘了
    非零域常数，理想不变）。
    """
    ma, ra = left['modulus'], left['residue']
    mb, rb = right['modulus'], right['residue']
    meter.note_gcd()
    g, u, v, gcd_history = extended(field, ma, mb, meter)
    difference = combine(field, rb, ra, -1)  # residue_b - residue_a
    quotient, remainder, steps = divide(field, difference, g, meter)
    combination = combine(field, multiply(field, g, quotient), remainder)
    bezout_identity = combine(
        field, multiply(field, ma, u), multiply(field, mb, v)) == g
    return {
        'indices': [left['index'], right['index']],
        'constraint_a': {
            'index': left['index'],
            'modulus': ma,
            'residue': ra,
            'monic_modulus': left.get('monic_modulus'),
        },
        'constraint_b': {
            'index': right['index'],
            'modulus': mb,
            'residue': rb,
            'monic_modulus': right.get('monic_modulus'),
        },
        'shared_gcd': g,
        'shared_gcd_degree': len(g) - 1,
        'bezout': {
            'u': u, 'v': v, 'history': gcd_history,
            'identity': bezout_identity,
        },
        'difference': difference,
        'division': {
            'quotient': quotient,
            'remainder': remainder,
            'steps': steps,
            'identity': combination == difference,
        },
        'incompatible': bool(remainder),
        'evidence_statement': (
            f'两项原始约束（下标 {left["index"]} 与 {right["index"]}）的模共享首一因子 '
            f'{g}；其余式之差除以该因子的余式为 {remainder}（非零），'
            '故不存在能同时满足这两项约束的未知多项式。'
        ),
    }


def localize_conflict(field, records, new_record, meter, aggregate=None):
    """把聚合合并发现的矛盾回查为一对原始约束。

    优先按输入顺序回查新约束与此前每条原始约束；若理论上的两两判据未命中
    （防御性分支），再对全部记录做穷举配对。
    """
    prior = [rec for rec in records if rec['index'] < new_record['index']]
    checked = 0
    for earlier in prior:
        checked += 1
        certificate = _pair_certificate(field, earlier, new_record, meter)
        if certificate['incompatible']:
            certificate['localization'] = {
                'mode': 'prefix_scan',
                'prior_pairs_checked': checked,
                'aggregate': aggregate,
            }
            return certificate
    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            if records[i] is new_record or records[j] is new_record:
                continue
            certificate = _pair_certificate(field, records[i], records[j], meter)
            if certificate['incompatible']:
                certificate['localization'] = {
                    'mode': 'exhaustive_fallback',
                    'prior_pairs_checked': checked,
                    'aggregate': aggregate,
                }
                return certificate
    # 广义 CRT 定理保证不可达：聚合失败必对应某对原始约束不兼容。
    raise InputError('冲突定位失败：聚合判定矛盾但未找到不兼容的原始约束对')


def _congruence_evidence(field, record, answer):
    """对单条*原始*约束做 R - r = q * m 的直接恒等式核对（不耗预算计量）。"""
    modulus, residue = record['modulus'], record['residue']
    difference = combine(field, answer, residue, -1)
    quotient, remainder, steps = divide(field, difference, modulus)
    identity = combine(field, multiply(field, modulus, quotient), remainder) == difference
    verified = identity and not remainder
    return {
        'index': record['index'],
        'modulus': modulus,
        'residue': residue,
        'monic_modulus': record['monic_modulus'],
        'reduced_residue': record['reduced'],
        'difference': difference,
        'quotient': quotient,
        'remainder': remainder,
        'division_steps': len(steps),
        'identity': identity,
        'verified': verified,
    }


def _summary(records, modulus):
    degrees = [len(rec['modulus']) - 1 for rec in records]
    return {
        'constraint_count': len(records),
        'sum_modulus_degree': sum(degrees),
        'max_modulus_degree': max(degrees),
        'common_modulus_degree': len(modulus) - 1,
        'per_modulus_degree_limit': MAX_DEGREE,
        'common_modulus_degree_limit': MAX_DEGREE,
        'old_coprime_sum_limit': MAX_DEGREE,
        'sum_within_old_limit': sum(degrees) <= MAX_DEGREE,
        'common_within_limit': len(modulus) - 1 <= MAX_DEGREE,
    }


def solve_records(field, records, meter=None):
    """对已规范化记录执行广义综合，返回状态化结果字典。"""
    if meter is None:
        meter = DivisionMeter(None)
    if not records:
        raise InputError('须提供至少 1 项模约束')
    meter.set_stage('merge')

    first = records[0]
    modulus = first['monic_modulus']          # M：首一公共模（增量 lcm）
    answer = first['reduced']                  # R：最低次标准余式
    covered = [first['index']]
    merge_steps = []
    processed = 1

    def partial_state():
        return {
            'processed_constraints': processed,
            'covered_indices': list(covered),
            'aggregate_modulus': modulus,
            'aggregate_residue': answer,
            'merge_steps': merge_steps,
        }

    try:
        for record in records[1:]:
            meter.set_stage('merge')
            m = record['monic_modulus']
            r = record['reduced']

            meter.note_gcd()
            d, u, v, gcd_history = extended(field, modulus, m, meter)

            # 容量边界：最终公共模 = lcm(M, m)，次数 = deg M + deg m - deg d。
            common_degree = (len(modulus) - 1) + (len(m) - 1) - (len(d) - 1)
            if common_degree > MAX_DEGREE:
                raise InputError(
                    f'最终公共模次数为 {common_degree}，超过本入口 {MAX_DEGREE} 的容量上限；'
                    '可减少模的因子覆盖或改用更小的公共模')

            delta = combine(field, r, answer, -1)  # r_new - R
            if d == (1,):
                # 与 1 求余恒为零，精确商就是 delta，省去一次除常数 1。
                d_quotient, d_remainder, delta_steps = delta, (), []
            else:
                d_quotient, d_remainder, delta_steps = divide(field, delta, d, meter)
            compatible = not d_remainder

            merge_record = {
                'index': record['index'],
                'aggregate_modulus_before': modulus,
                'aggregate_residue_before': answer,
                'gcd': d,
                'gcd_degree': len(d) - 1,
                'bezout': {'u': u, 'v': v, 'history': gcd_history,
                           'identity': combine(
                               field, multiply(field, modulus, u),
                               multiply(field, m, v)) == d},
                'difference': delta,
                'quotient_by_gcd': d_quotient,
                'gcd_remainder': d_remainder,
                'gcd_division_steps': len(delta_steps),
                'compatible': compatible,
            }

            if not compatible:
                meter.set_stage('conflict_localization')
                aggregate = {
                    'processed_before_failure': processed,
                    'covered_indices': list(covered),
                    'aggregate_modulus': modulus,
                    'aggregate_residue': answer,
                    'gcd_with_new': d,
                    'difference': delta,
                    'gcd_remainder': d_remainder,
                }
                certificate = localize_conflict(
                    field, records, record, meter, aggregate=aggregate)
                merge_record['resolution'] = 'conflict_localized_to_original_pair'
                merge_steps.append(merge_record)
                work = meter.snapshot()
                return {
                    'status': CONFLICT,
                    'reason': 'constraints_incompatible',
                    'message': '模约束之间存在共享因子上的余数矛盾，方程组已证实无解。',
                    'conflict': certificate,
                    'conflict_pair': certificate['indices'],
                    'aggregate_stage': aggregate,
                    'merge_steps': merge_steps,
                    'processed': processed,
                    'total': len(records),
                    'input_summary': _summary(records, modulus),
                    'work': work,
                }

            # d | delta：delta = d * qd。合并式 R' = R + M*t，
            # t ≡ u*qd (mod m/d)，其中 u*M + v*m = d。
            if d == (1,):
                # 互素时 m/d = m，直接取原模，省去除常数 1 的逐系数消项。
                m_over_d, m_over_d_remainder, m_div_steps = m, (), []
            else:
                m_over_d, m_over_d_remainder, m_div_steps = divide(field, m, d, meter)
                if m_over_d_remainder:  # 数学上不可能：d 是 gcd
                    raise InputError('内部错误：公因式未整除模多项式')
            correction_numerator = multiply(field, u, d_quotient)
            if m_over_d == (1,):
                correction = ()
                correction_steps = []
            else:
                # t ≡ u*qd (mod m/d)：取带余除法的余式作为最小修正。
                _, correction, correction_steps = divide(
                    field, correction_numerator, m_over_d, meter)

            shifted = multiply(field, modulus, correction)
            merged_residue = combine(field, answer, shifted)
            merged_modulus = multiply(field, modulus, m_over_d)  # lcm(M, m)，首一
            # 归约取余式，得到 deg R' < deg M' 的标准代表。
            _, merged_residue, canonical_steps = divide(
                field, merged_residue, merged_modulus, meter)

            merge_record.update({
                'modulus_over_gcd': m_over_d,
                'correction': correction,
                'correction_division_steps': len(correction_steps),
                'canonical_division_steps': len(canonical_steps),
                'prefix_modulus': merged_modulus,
                'prefix_residue': merged_residue,
            })
            merge_steps.append(merge_record)

            modulus = merged_modulus
            answer = merged_residue
            covered.append(record['index'])
            processed += 1

        meter.set_stage('evidence')
        congruences = [_congruence_evidence(field, rec, answer) for rec in records]
        evidence_steps = sum(item['division_steps'] for item in congruences)
        all_verified = all(item['verified'] for item in congruences)
        work = meter.snapshot()
        work.update({
            'evidence_division_calls': len(congruences),
            'evidence_division_steps': evidence_steps,
            'all_congruences_verified': all_verified,
        })
        degree = len(answer) - 1
        return {
            'status': SOLVED,
            'reason': 'all_constraints_compatible',
            'message': '全部模约束在共享因子下兼容，已得到最低次标准余式与首一公共模。',
            'residue': answer,
            'remainder': answer,
            'least_residue': answer,
            'modulus': modulus,
            'common_modulus': modulus,
            'least_degree': degree,
            'solution_space': {
                'form': 'X = R + M * Q',
                'representative': answer,
                'common_modulus': modulus,
                'free_parameter': 'Q',
                'parameter_domain': f'GF({field.p}) 上的任意多项式',
                'canonical_class': 'deg R < deg M，R 是该解类中唯一的最低次多项式',
                'all_solutions': (
                    f'全部解恰为 {{ R + M·Q : Q ∈ GF({field.p})[x] }}；'
                    f'Q=0 给出最低次标准余式 R（次数 {degree}），'
                    'Q≠0 时解的次数至少为公共模次数 '
                    f'{len(modulus) - 1}。'
                ),
            },
            'congruences': congruences,
            'all_matches': all_verified,
            'merge_steps': merge_steps,
            'input_summary': _summary(records, modulus),
            'capacity': {
                'per_modulus_degree_limit': MAX_DEGREE,
                'common_modulus_degree_limit': MAX_DEGREE,
                'common_modulus_degree': len(modulus) - 1,
                'sum_modulus_degree': sum(len(rec['modulus']) - 1 for rec in records),
                'sum_may_exceed_limit': True,
            },
            'work': work,
        }
    except BudgetExhaustedError as exc:
        meter.set_stage(exc.stage)
        return budget_outcome(meter, partial=partial_state())


def solve_constraints(field, constraints, division_budget=None):
    """独立 Python 入口：直接给 ``[(modulus, residue), ...]`` 或约束字典列表。

    返回与 HTTP 操作一致的状态化结果字典（``solved`` / ``conflict`` /
    ``budget_exhausted``）。系数为低次到高次的整数序列，按域特征归约。
    """
    meter = DivisionMeter(division_budget)
    records = []
    try:
        for index, item in enumerate(constraints):
            if isinstance(item, dict):
                entry = item
            else:
                modulus, residue = item
                entry = {'modulus': list(modulus), 'residue': list(residue)}
            records.append(parse_constraint(field, entry, index))
        meter.set_stage('normalize')
        for record in records:
            reduce_record(field, record, meter)
        return solve_records(field, records, meter)
    except BudgetExhaustedError as exc:
        meter.set_stage(exc.stage)
        return budget_outcome(meter, partial={'processed_constraints': len(records)})


# 名称别名：便于从不同调用习惯导入同一综合入口。
solve_general_crt = solve_constraints
general_crt = solve_constraints
