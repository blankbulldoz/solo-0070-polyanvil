"""含错点值的有界候选多项式搜索。

给定归约后互异的坐标对 ``(x_i, y_i)``，在有限域 ``F_p`` 上寻找满足

    deg f <= max_degree  且  #{i : f(x_i) != y_i} <= max_errors

的全部候选多项式（形式系数数组，低次到高次、尾部零已删）。

搜索是确定性的：坐标已排序，子集与系数枚举均按固定顺序进行，工作量由
``tick_limit`` 限定（一次 Horner 系数步或等价代数循环记一个 tick）。
若枚举在预算内走完覆盖空间，则结论是完备的：

* 恰有一个不同候选 -> ``unique``；
* 至少两个不同候选 -> ``multiple``（结果中保留前若干组）；
* 零个候选 -> ``none``，并给出覆盖性判定依据。

若预算先耗尽，则状态为 ``budget_limited``，已找到并逐项核对的候选全部
保留，绝不把未完成的搜索说成唯一或无解。

另有一个不依赖枚举完备性的唯一性判据：若
``n >= max_degree + 2*max_errors + 1``，任意两个合格多项式的一致点交集
至少有 ``n - 2*max_errors >= max_degree + 1`` 个互异坐标，而次数不超过
``max_degree`` 的非零多项式至多有 ``max_degree`` 个根，故合格候选至多
一个；一旦找到一个经核对的候选即可定论。
"""

from itertools import combinations, product
from math import comb

from .evaluate import evaluate as independent_evaluate
from .poly import trim

DEFAULT_TICK_LIMIT = 2_000_000
MIN_TICK_LIMIT = 256
MAX_TICK_LIMIT = 20_000_000

# 结果中保留的候选记录上限；候选总数仍由 candidate_count 精确给出（完备时）。
CANDIDATE_RECORD_CAP = 8


class _BudgetStop(Exception):
    """内部信号：tick 预算耗尽，搜索在当前假设处停下。"""


class Budget:
    __slots__ = ('limit', 'used', 'exhausted')

    def __init__(self, limit):
        self.limit = limit
        self.used = 0
        self.exhausted = False

    def charge(self, units=1):
        self.used += units
        if self.used > self.limit:
            self.exhausted = True
            raise _BudgetStop


def _horner(field, poly, x, budget):
    value = 0
    for coefficient in reversed(poly):
        budget.charge()
        value = (value * x + coefficient) % field.p
    return value


def _add_scaled(field, a, b, scale_b, budget):
    size = max(len(a), len(b))
    out = []
    for i in range(size):
        budget.charge()
        ai = a[i] if i < len(a) else 0
        bi = b[i] if i < len(b) else 0
        out.append((ai + scale_b * bi) % field.p)
    return trim(out)


def _mul_linear(field, poly, constant, budget):
    """乘以一次因子 (z + constant)。"""
    out = [0] * (len(poly) + 1)
    for i, coefficient in enumerate(poly):
        budget.charge(2)
        out[i] = (out[i] + coefficient * constant) % field.p
        out[i + 1] = (out[i + 1] + coefficient) % field.p
    return trim(out)


def _multiply(field, a, b, budget):
    if not a or not b:
        return ()
    out = [0] * (len(a) + len(b) - 1)
    for i, ai in enumerate(a):
        for j, bj in enumerate(b):
            budget.charge(2)
            out[i + j] = (out[i + j] + ai * bj) % field.p
    return trim(out)


def _linear_product(field, xs, budget):
    """返回首一乘积 ∏(z - x)。"""
    poly = (1,)
    for x in xs:
        poly = _mul_linear(field, poly, (-x) % field.p, budget)
    return poly


def _newton_poly(field, pairs, budget):
    """对互异坐标对做 Newton 插值，返回次数严格小于点数的规范多项式。

    与 ``algebra.interpolate.interpolate`` 同一递推，但不带过程证据并把
    热循环计入预算。调用方保证横坐标互异。
    """
    result = ()
    basis = (1,)
    p = field.p
    for x, y in pairs:
        discrepancy = (y - _horner(field, result, x, budget)) % p
        denominator = _horner(field, basis, x, budget)
        # 逆元为 O(log p) 的模幂；p <= 1009，记固定开销。
        budget.charge(16)
        correction = discrepancy * pow(denominator, -1, p) % p
        result = _add_scaled(field, result, basis, correction, budget)
        basis = _mul_linear(field, basis, (-x) % p, budget)
    return result


class _Registry:
    """候选去重、逐项核对与记录保留。"""

    def __init__(self, field, points, error_bound, budget):
        self.field = field
        self.points = points
        self.error_bound = error_bound
        self.budget = budget
        self.seen_keys = set()
        self.records = []
        self.distinct_total = 0

    def consider(self, poly):
        poly = trim(tuple(poly))
        key = poly
        if key in self.seen_keys:
            return None
        self.seen_keys.add(key)
        mismatches = []
        for index, (x, observed) in enumerate(self.points):
            expected = _horner(self.field, poly, x, self.budget)
            if expected != observed:
                mismatches.append({
                    'index': index,
                    'x': x,
                    'observed_y': observed,
                    'expected_y': expected,
                })
        if len(mismatches) > self.error_bound:
            return None
        self.distinct_total += 1
        record = {
            'poly': list(poly),
            'degree': len(poly) - 1,
            'mismatch_count': len(mismatches),
            'match_count': len(self.points) - len(mismatches),
            'mismatch_points': mismatches,
            'verified': True,
        }
        if len(self.records) < CANDIDATE_RECORD_CAP:
            self.records.append(record)
        return record

    def cross_check(self):
        """用独立求值实现对保留记录再核对一遍，填写 cross_verified。"""
        for record in self.records:
            poly = tuple(record['poly'])
            actual = [(i, x, y) for i, (x, y) in enumerate(self.points)
                      if independent_evaluate(self.field, poly, x) != y]
            recorded = sorted(item['index'] for item in record['mismatch_points'])
            actual_indices = sorted(i for i, _, _ in actual)
            record['cross_verified'] = (actual_indices == recorded)
            record['cross_mismatch_indices'] = actual_indices
        return all(record.get('cross_verified') for record in self.records)


def solve_bounded(field, points, max_degree, max_errors, tick_limit):
    """执行有界搜索，返回可直接进入凭证结果的 JSON 安全字典。

    ``points`` 为已归约、按横坐标排序且互异的 ``(x, y)`` 元组序列；
    ``max_degree`` 为非负整数次数上界；``max_errors`` 为 0..n 的错误点数
    上界；``tick_limit`` 为正整数 tick 预算。
    """
    n = len(points)
    d = max_degree
    e = max_errors
    budget = Budget(tick_limit)
    registry = _Registry(field, points, e, budget)

    hypotheses = 0
    strategy = None
    coverage = None
    root_bound = n >= d + 2 * e + 1
    early_unique = False

    def stop_after_candidate(record):
        # 根计数判据在任何合格候选存在时都给出唯一结论。
        return record is not None and root_bound

    try:
        k = d + 1
        guaranteed_matches = n - e  # 每个合格候选至少正确的点数

        if guaranteed_matches >= k:
            # 强约束区：任一候选至少有 k 个一致点，必被某个 k 点插值覆盖。
            anchor_total = comb(n, k)
            error_subset_total = sum(comb(n, size) for size in range(e + 1))

            if error_subset_total <= anchor_total:
                strategy = 'error_subset_enumeration'
                coverage = {
                    'generator': strategy,
                    'error_subset_sizes': [0, e],
                    'error_subsets_total': error_subset_total,
                    'anchor_points_per_hypothesis': k,
                    'coverage_argument': (
                        f'合格候选至多 {e} 个错误点，故其错误点集必是某个大小不超过 '
                        f'{e} 的枚举子集；对该子集取补集中前 {k} 个点插值即恢复候选，'
                        f'再对全部 {n} 点核对。'
                    ),
                }
                for size in range(e + 1):
                    for excluded in combinations(range(n), size):
                        hypotheses += 1
                        excluded_set = set(excluded)
                        anchors = [points[i] for i in range(n) if i not in excluded_set][:k]
                        poly = _newton_poly(field, anchors, budget)
                        record = registry.consider(poly)
                        if stop_after_candidate(record):
                            early_unique = True
                            break
                    if early_unique:
                        break
                coverage['hypotheses_checked'] = hypotheses
            else:
                strategy = 'anchor_subset_enumeration'
                coverage = {
                    'generator': strategy,
                    'subset_size': k,
                    'anchor_subsets_total': anchor_total,
                    'hypotheses_checked': 0,
                    'coverage_argument': (
                        f'合格候选至少有 {guaranteed_matches} 个一致点，不少于次数界所需的 '
                        f'{k} 个点；枚举全部 {k} 点子集并插值，每个候选必在其中某组锚点上'
                        f'被精确恢复，随后对全部 {n} 点核对错误数。'
                    ),
                }
                for indices in combinations(range(n), k):
                    hypotheses += 1
                    poly = _newton_poly(field, [points[i] for i in indices], budget)
                    record = registry.consider(poly)
                    coverage['hypotheses_checked'] = hypotheses
                    if stop_after_candidate(record):
                        early_unique = True
                        break
        else:
            # 弱约束区：合格候选可能只有 a = n-e 个一致点。枚举每个 a 点
            # 锚集 A；过 A 的次数 <= D 多项式构成仿射空间
            # q_A + L_A * t，deg t <= D-a，共 p^(D-a+1) 个，逐个枚举核对。
            a = guaranteed_matches
            free_coefficients = d - a + 1
            anchor_total = comb(n, a)
            completions = field.p ** free_coefficients
            strategy = 'affine_anchor_space_enumeration'
            coverage = {
                'generator': strategy,
                'anchor_size': a,
                'anchor_subsets_total': anchor_total,
                'free_coefficients_per_anchor': free_coefficients,
                'completions_per_anchor': completions,
                'generated_total_estimate': anchor_total * completions,
                'hypotheses_checked': 0,
                'coverage_argument': (
                    f'每个合格候选至少匹配 {a} 个点，故必包含某个枚举到的 {a} 点锚集；'
                    f'过该锚集且次数不超过 {d} 的多项式恰好是插值特解加上锚点乘积与 '
                    f'次数不超过 {d - a} 的乘数之积，全部系数组合均被枚举并核对。'
                ),
            }
            for anchor_indices in combinations(range(n), a):
                hypotheses += 1
                anchors = [points[i] for i in anchor_indices]
                particular = _newton_poly(field, anchors, budget) if anchors else ()
                product_poly = _linear_product(field, [x for x, _ in anchors], budget) if anchors else (1,)
                for coefficients in product(range(field.p), repeat=free_coefficients):
                    hypotheses += 1
                    multiplier = trim(coefficients)
                    shifted = _multiply(field, product_poly, multiplier, budget)
                    poly = _add_scaled(field, particular, shifted, 1, budget)
                    record = registry.consider(poly)
                    coverage['hypotheses_checked'] = hypotheses
                    if stop_after_candidate(record):
                        early_unique = True
                        break
                if early_unique:
                    break
    except _BudgetStop:
        budget.exhausted = True

    cross_ok = registry.cross_check()

    if early_unique:
        status = 'unique'
        proven = True
        search_exhausted = False
        proof = {
            'kind': 'root_count_bound',
            'holds': root_bound,
            'inequality': f'{n} >= {d} + 2*{e} + 1 = {d + 2 * e + 1}',
            'argument': (
                f'已找到一个满足次数 <= {d} 且不一致点 <= {e} 的候选并逐项核对；'
                f'根计数判据保证这样的候选至多一个，因此无需继续枚举。'
            ),
        }
    elif budget.exhausted:
        status = 'budget_limited'
        proven = False
        search_exhausted = False
        proof = None
    else:
        search_exhausted = True
        if registry.distinct_total == 1:
            status = 'unique'
            proven = True
        elif registry.distinct_total >= 2:
            status = 'multiple'
            proven = True
        else:
            status = 'none'
            proven = True
        proof = {
            'kind': 'exhaustive_coverage',
            'holds': True,
            **(coverage or {}),
            'distinct_candidates': registry.distinct_total,
            'argument': coverage['coverage_argument'] if coverage else '搜索空间已完整枚举。',
        }

    if status == 'unique' and registry.records:
        only = registry.records[0]
        convenience = {
            'poly': only['poly'],
            'degree': only['degree'],
            'mismatch_points': only['mismatch_points'],
            'check': {
                'ok': cross_ok and only['verified'],
                'points_checked': n,
                'match_count': only['match_count'],
                'mismatch_count': only['mismatch_count'],
                'within_error_bound': only['mismatch_count'] <= e,
                'cross_verified': only.get('cross_verified', False),
            },
        }
    else:
        convenience = {
            'poly': None,
            'degree': None,
            'mismatch_points': [],
            'check': None,
        }

    return {
        'mode': 'bounded_interpolation',
        'status': status,
        'proven': proven,
        'search_exhausted': search_exhausted,
        'strategy': strategy,
        'point_count': n,
        'constraints': {'max_degree': d, 'max_errors': e},
        'points': [[x, y] for x, y in points],
        'candidate_count': registry.distinct_total,
        'candidate_count_exact': search_exhausted or early_unique,
        'candidates': registry.records,
        'candidates_retained': len(registry.records),
        'candidate_record_cap': CANDIDATE_RECORD_CAP,
        'candidates_list_truncated': registry.distinct_total > len(registry.records),
        'proof': proof,
        'cross_check_ok': cross_ok,
        'budget': {
            'tick_limit': tick_limit,
            'ticks_used': budget.used,
            'ticks_over_limit': budget.used > tick_limit,
            'hypotheses_generated': hypotheses,
            'distinct_polynomials_seen': len(registry.seen_keys),
            'candidates_found': registry.distinct_total,
            'exhausted': budget.exhausted,
            'tick_unit': '一次 Horner 系数步或等价域内代数循环',
        },
        'conclusion': _conclusion_text(status, registry.distinct_total, budget.exhausted),
        **convenience,
    }


def _conclusion_text(status, total, exhausted):
    if status == 'unique':
        return f'搜索完备（或根计数判据）证明恰有 1 个满足限制的候选，已给出多项式、实际不一致点与核对结果。'
    if status == 'multiple':
        return f'枚举完备，共发现 {total} 个不同候选；结果给出其中前若干组互不相同的多项式及其不一致点。'
    if status == 'none':
        return '覆盖性枚举走完整个候选空间，没有任何多项式同时满足次数与错误点数限制；判定依据见 proof。'
    return (
        f' tick 预算耗尽，搜索未走完覆盖空间，不能据此断定唯一或无解；'
        f'已找到并逐项核对 {total} 个候选，全部保留在 candidates 中。'
    ).strip()
