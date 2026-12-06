"""齐次线性递推关系恢复（有限域序列）。

索引约定与工程内系数数组一致（低次到高次）：阶数 ``k`` 的齐次递推写作

    a_{i+k} = c_0 a_i + c_1 a_{i+1} + ... + c_{k-1} a_{i+k-1}   (i >= 0)

其中 ``c = (c_0, ..., c_{k-1})`` 是待恢复的递推系数。对应的首一关系多项式为

    R_c(x) = x^k - c_{k-1} x^{k-1} - ... - c_0，

其低次到高次系数数组为 ``(-c_0, -c_1, ..., -c_{k-1}, 1)``。远期位置的预测通过
``x^T mod R_c(x)`` 的余式幂完成，直接复用 :mod:`polyanvil.algebra.power` 的二进制
前缀余式过程（“原余式幂仍照常使用”）。

训练前缀只决定“在该阶下存在哪些与前缀相容的系数空间”；随后的留出段把每条留出样本
变成一条精确线性约束，对最低阶候选空间做整体筛选。所有判定都先由高斯消元给出精确
解空间（秩、特解、零空间基、候选总数 ``p^dim``），逐个物化具体关系受
``budget`` 约束；预算不足时给出明确的 ``undetermined`` 状态，而不是假装穷举。
"""
from itertools import product

from .quotient import QuotientRing
from .power import modular_power

MAX_ORDER = 128
MAX_SEQUENCE_LENGTH = 1024
DEFAULT_BUDGET = 64
MAX_BUDGET = 4096
MAX_TARGET = 2 ** 53 - 1
DIRECT_CROSSCHECK_LIMIT = 512
MAX_WITNESSES = 4

STATUS_NO_RELATION = 'no_relation'
STATUS_UNIQUE = 'unique'
STATUS_MULTIPLE = 'multiple'
ANALYSIS_COMPLETE = 'complete'
ANALYSIS_UNDETERMINED = 'undetermined'


def gaussian_solve(field, matrix, rhs, variables):
    """在 F_p 上用高斯-若尔当消元解 ``matrix @ c = rhs``。

    返回解空间的精确刻画：``consistent``、秩、主元列、一个特解 ``particular``
    以及零空间基 ``basis``（每个基向量长度为 ``variables``）。不相容时
    ``contradiction`` 是形如 ``(0,...,0,value)`` 的矛盾行。
    """
    k = variables
    rows = [list(matrix[i]) + [rhs[i]] for i in range(len(matrix))]
    pivot_columns = []
    row = 0
    for col in range(k):
        pivot = None
        for candidate in range(row, len(rows)):
            if rows[candidate][col] % field.p:
                pivot = candidate
                break
        if pivot is None:
            continue
        rows[row], rows[pivot] = rows[pivot], rows[row]
        inverse = field.inverse(rows[row][col])
        rows[row] = [(value * inverse) % field.p for value in rows[row]]
        for other in range(len(rows)):
            if other != row and rows[other][col]:
                factor = rows[other][col]
                rows[other] = [(rows[other][j] - factor * rows[row][j]) % field.p
                               for j in range(k + 1)]
        pivot_columns.append(col)
        row += 1
        if row == len(rows):
            break

    contradiction = None
    for candidate_row in rows:
        if all(candidate_row[j] == 0 for j in range(k)) and candidate_row[k] != 0:
            contradiction = tuple(candidate_row)
            break

    rank = len(pivot_columns)
    particular = [0] * k
    for index, col in enumerate(pivot_columns):
        particular[col] = rows[index][k]

    free_columns = [col for col in range(k) if col not in pivot_columns]
    basis = []
    for free_col in free_columns:
        vector = [0] * k
        vector[free_col] = 1
        for index, col in enumerate(pivot_columns):
            vector[col] = (-rows[index][free_col]) % field.p
        basis.append(tuple(vector))

    return {
        'consistent': contradiction is None,
        'rank': rank,
        'pivot_columns': tuple(pivot_columns),
        'particular': tuple(particular),
        'basis': tuple(basis),
        'contradiction': contradiction,
    }


def train_constraints(train, order):
    """训练前缀在阶 ``order`` 下的线性方程组 ``A c = b``。

    方程数为 ``N-order``；``order == N`` 时没有训练方程（零约束）。
    """
    n = len(train)
    matrix = []
    rhs = []
    for i in range(n - order):
        matrix.append(tuple(train[i + j] for j in range(order)))
        rhs.append(train[i + order])
    return matrix, rhs


def holdout_constraints(train, holdout, order):
    """留出段逐条样本对应的约束记录。

    第 ``j`` 条留出样本位于全局下标 ``N+j``，前向递推的基下标为
    ``i = N+j-order``，系数窗口为已观测的真实前驱（教师强制），因此每条
    留出样本都是候选系数上的一个精确线性方程。调用方保证 ``order <= N``。
    """
    observed = tuple(train) + tuple(holdout)
    n = len(train)
    records = []
    for j, value in enumerate(holdout):
        global_index = n + j
        base_index = global_index - order
        window = tuple(observed[base_index + offset] for offset in range(order))
        records.append({
            'holdout_index': j,
            'global_index': global_index,
            'base_index': base_index,
            'window': window,
            'rhs': value,
        })
    return records


def solve_combined(field, train, holdout, order):
    """训练方程与留出方程合并求解，返回（留出记录, 解空间刻画）。"""
    matrix, rhs = train_constraints(train, order)
    records = holdout_constraints(train, holdout, order)
    for record in records:
        matrix.append(record['window'])
        rhs.append(record['rhs'])
    solution = gaussian_solve(field, matrix, rhs, order)
    return records, solution


def space_block(p, order, solution):
    """把解空间刻画整理成可序列化的候选空间说明。"""
    dimension = order - solution['rank']
    return {
        'order': order,
        'rank': solution['rank'],
        'dimension': dimension,
        'size': p ** dimension,
        'particular': list(solution['particular']),
        'basis': [list(vector) for vector in solution['basis']],
    }


def enumerate_space(p, particular, basis, budget):
    """按仿射参数化 ``c = particular + Σ t_i basis_i`` 确定性物化候选。

    参数字典按 ``itertools.product`` 的混合进位顺序遍历；最多物化 ``budget``
    组。返回 ``(候选元组列表, 是否全部穷尽)``。
    """
    dimension = len(basis)
    total = p ** dimension
    candidates = []
    for parameters in product(range(p), repeat=dimension):
        coefficients = list(particular)
        for parameter, vector in zip(parameters, basis):
            if parameter:
                for j in range(len(coefficients)):
                    coefficients[j] = (coefficients[j] + parameter * vector[j]) % p
        candidates.append(tuple(coefficients))
        if len(candidates) >= budget:
            break
    return tuple(candidates), len(candidates) == total


def relation_polynomial(p, coefficients):
    """递推系数 -> 首一关系多项式的低次到高次系数数组。"""
    order = len(coefficients)
    return tuple((-coefficients[j]) % p for j in range(order)) + (1,)


def holdout_residuals(field, coefficients, records):
    """逐留出方程计算残差 ``dot(c, window) - rhs``（模 p）。"""
    p = field.p
    residuals = []
    for record in records:
        prediction = sum(coefficients[j] * record['window'][j]
                        for j in range(len(coefficients))) % p
        residuals.append((prediction - record['rhs']) % p)
    return residuals


def predict_via_residue_power(field, initial, coefficients, target):
    """用余式幂计算远期项：``x^target mod R_c`` 后与初始窗口做点积。

    复用 :class:`polyanvil.algebra.quotient.QuotientRing` 与
    :func:`polyanvil.algebra.power.modular_power`，返回预测值、最终余式、
    二进制前缀余式证据和关系多项式。
    """
    order = len(coefficients)
    modulus = relation_polynomial(field.p, coefficients)
    ring = QuotientRing(field, modulus)
    remainder, steps = modular_power(ring, (0, 1), target)
    padded = list(remainder) + [0] * (order - len(remainder))
    value = sum(padded[j] * initial[j] for j in range(order)) % field.p
    return value, list(remainder), steps, list(modulus)


def simulate_forward(field, initial, coefficients, target):
    """直接按递推式逐项仿真到 ``target``（仅用于短目标的独立交叉核对）。"""
    order = len(coefficients)
    sequence = list(initial)
    for index in range(order, target + 1):
        value = sum(coefficients[j] * sequence[index - order + j]
                    for j in range(order)) % field.p
        sequence.append(value)
    return sequence[target]


def _screen_train_candidates(field, train_min_order, train_solution, holdout_records, budget):
    """对训练最低阶的整个候选空间做留出筛选的物化台账。

    精确的“交集是否为空/相容空间维数”由合并高斯消元给出；这里逐个物化
    （预算内）训练候选并记录每条留出残差，提供可复核的通过/排除证据。
    """
    p = field.p
    space = space_block(p, train_min_order, train_solution)
    candidates, exhaustive = enumerate_space(
        p, train_solution['particular'], train_solution['basis'], budget)
    verdicts = []
    for index, coefficients in enumerate(candidates):
        residuals = holdout_residuals(field, coefficients, holdout_records)
        first_failure = None
        for j, residual in enumerate(residuals):
            if residual != 0:
                record = holdout_records[j]
                first_failure = {
                    'holdout_index': record['holdout_index'],
                    'global_index': record['global_index'],
                    'residual': residual,
                    'window': list(record['window']),
                    'rhs': record['rhs'],
                }
                break
        verdicts.append({
            'index': index,
            'coeffs': list(coefficients),
            'polynomial': list(relation_polynomial(p, coefficients)),
            'holdout_residuals': residuals,
            'passed': first_failure is None,
            'first_failure': first_failure,
        })
    return {
        'order': train_min_order,
        'purpose': ('留出样本被转成阶数 %d 下的 %d 条线性约束（窗口取已观测真实前驱），'
                    '用于筛选训练前缀在该最低阶下的全部候选系数；并非只检验任意一组关系。'
                    % (train_min_order, len(holdout_records))),
        'equations': [
            {'holdout_index': r['holdout_index'], 'global_index': r['global_index'],
             'base_index': r['base_index'], 'window': list(r['window']), 'rhs': r['rhs']}
            for r in holdout_records
        ],
        'train_candidate_space': space,
        'budget': budget,
        'materialized': len(candidates),
        'exhaustive': exhaustive,
        'passed_materialized': sum(1 for v in verdicts if v['passed']),
        'rejected_materialized': sum(1 for v in verdicts if not v['passed']),
        'verdicts': verdicts,
    }


def _prediction_block(field, train, effective_order, compatible_solution,
                      candidates, power_evidence, target, budget, exhaustive):
    """汇总指定远期位置的预测一致性，并挑选具体关系见证。"""
    p = field.p
    values = [item['target_value'] for item in candidates]
    distinct = sorted(set(values))
    zero_initial = all(value == 0 for value in train[:effective_order])

    if exhaustive:
        state = 'exhaustive'
        determinate = len(distinct) == 1
    elif len(distinct) > 1:
        # 预算内已找到值不同的相容候选，差异被具体关系直接证明。
        state = 'sampled_divergent'
        determinate = False
    elif zero_initial:
        # 初始窗口全零：齐次递推从全零状态出发永远为零，与系数无关。
        state = 'zero_initial_invariant'
        determinate = True
    else:
        state = ANALYSIS_UNDETERMINED + '_budget'
        determinate = None

    witnesses = []
    seen_values = set()
    for item, evidence in zip(candidates, power_evidence):
        value = item['target_value']
        if value in seen_values:
            continue
        seen_values.add(value)
        remainder, steps, modulus = evidence
        witnesses.append({
            'value': value,
            'coeffs': item['coeffs'],
            'polynomial': item['polynomial'],
            'remainder': remainder,
            'remainder_power_steps': steps,
            'modulus': modulus,
            'direct_check': item.get('direct_check'),
        })
        if len(witnesses) >= MAX_WITNESSES:
            break

    return {
        'target': target,
        'method': '以关系多项式 R_c 为模，对底数 x=(0,1) 做二进制余式幂 '
                  'x^target mod R_c（polyanvil.algebra.power.modular_power），'
                  '再与前 %d 个训练样本做点积' % effective_order,
        'state': state,
        'determinate': determinate,
        'distinct_values': distinct,
        'materialized_candidates': len(candidates),
        'space_size': compatible_solution and p ** (effective_order - compatible_solution['rank']),
        'exhaustive': exhaustive,
        'witnesses': witnesses,
        'witnesses_truncated': len(distinct) > len(witnesses),
    }


def _summary(field, *, status, effective_order, train_min, screen,
             escalation, space, budget_block, prediction, budget):
    p = field.p
    parts = ['域 F_%d：训练前缀 %d 项、留出段 %d 项、最大阶数 %d（实际扫描至 %d）。'
             % (p, screen['_train_length'], screen['_holdout_length'],
                screen['_max_order'], screen['_scanned_max'])]
    if status == STATUS_NO_RELATION:
        if escalation is not None and escalation.get('resolved_order') is None:
            parts.append('训练前缀的最低可行阶 %d 的整个候选空间被留出段不相容地排除；'
                         '继续升到最大允许阶仍无同时满足训练与留出的关系，结论：界内不存在齐次线性递推。'
                         % train_min)
        else:
            parts.append('在允许的阶数 1..%d 内，训练前缀本身不存在相容的齐次线性递推，结论：不存在关系。'
                         % screen['_scanned_max'])
        return ''.join(parts)

    if escalation is not None:
        parts.append('训练最低阶 %d 的全部候选均未通过留出约束（合并方程组不相容，已由消元证明而非抽查），'
                     '升阶至 %d 后找到同时解释训练与留出的最低阶关系。'
                     % (escalation['rejected_order'], effective_order))
    else:
        parts.append('训练前缀在阶 %d 首次存在递推；该阶训练候选共 %d 组。'
                     % (train_min, screen['train_candidate_space']['size']))

    if screen['exhaustive']:
        parts.append('留出段 %d 条约束对全部 %d 组训练候选逐一检验：%d 组通过、%d 组被排除。'
                     % (len(screen['equations']), screen['materialized'],
                        screen['passed_materialized'], screen['rejected_materialized']))
    else:
        parts.append('留出段 %d 条约束经合并消元精确刻画相容空间；预算 %d 内物化检验了 %d 组训练候选。'
                     % (len(screen['equations']), budget, screen['materialized']))

    if status == STATUS_UNIQUE:
        only = space['particular']
        parts.append('留出筛选后最低阶 %d 关系唯一：s_{n+%d} = %s。'
                     % (effective_order, effective_order,
                        ' + '.join('(%d)·s_{n+%d}' % (c, j) if j else '(%d)·s_n' % c
                                   for j, c in enumerate(only) if c != 0) or '0'))
    else:
        parts.append('同一最低阶 %d 仍有 %d 组相容关系（解空间维数 %d）。'
                     % (effective_order, space['size'], space['dimension']))

    if prediction is not None:
        if prediction['determinate'] is True:
            parts.append('对指定远处位置 T=%d，全部相容候选给出同值 %s。'
                         % (prediction['target'], prediction['distinct_values'][0]))
        elif prediction['determinate'] is False:
            witness_text = '；'.join('关系 c=%s 在 T=%d 给出 %d'
                                    % (w['coeffs'], prediction['target'], w['value'])
                                    for w in prediction['witnesses'][:2])
            parts.append('对 T=%d 各相容候选给出不同值 %s，可观测差异由具体关系证明：%s。'
                         % (prediction['target'], prediction['distinct_values'], witness_text))
        else:
            parts.append('对 T=%d 的预测一致性受候选预算限制未判定：已物化 %d/%d 组，'
                         '样本内取值 %s，不能排除未物化候选给出不同值；可提高 budget 后重算。'
                         % (prediction['target'], prediction['materialized_candidates'],
                            prediction['space_size'], prediction['distinct_values']))

    if budget_block['state'] == ANALYSIS_UNDETERMINED:
        parts.append('候选分析预算 %d 小于相容空间总数 %d，未逐个穷举，候选台账状态为 undetermined；'
                     '解空间结构与分类由精确消元给出。'
                     % (budget_block['limit'], budget_block['compatible_space_size']))
    return ''.join(parts)


def analyze_recurrence(field, train, holdout, max_order, target=None,
                       budget=DEFAULT_BUDGET):
    """执行完整的递推恢复分析，返回可直接序列化的结果字典。

    输入应为已按域归约的整数元组/列表；``max_order``、``target``、``budget``
    由操作层校验。直接调用本函数时请自行保证类型与范围。
    """
    p = field.p
    n_train = len(train)
    n_holdout = len(holdout)
    scanned_max = min(max_order, n_train)

    train_scan = []
    train_min_order = None
    train_min_solution = None
    for order in range(1, scanned_max + 1):
        matrix, rhs = train_constraints(train, order)
        solution = gaussian_solve(field, matrix, rhs, order)
        entry = {
            'order': order,
            'stage': 'train',
            'equations': len(matrix),
            'consistent': solution['consistent'],
            'rank': solution['rank'] if solution['consistent'] else None,
            'nullity': (order - solution['rank']) if solution['consistent'] else None,
            'candidate_count': (p ** (order - solution['rank'])) if solution['consistent'] else None,
        }
        if solution['contradiction'] is not None:
            entry['contradiction'] = list(solution['contradiction'])
        train_scan.append(entry)
        if train_min_order is None and solution['consistent']:
            train_min_order = order
            train_min_solution = solution

    base = {
        'schema': 'polyanvil.recurrence/v1',
        'p': p,
        'train_length': n_train,
        'holdout_length': n_holdout,
        'observed_length': n_train + n_holdout,
        'max_order': max_order,
        'scanned_max_order': scanned_max,
        'train_scan': train_scan,
    }

    if train_min_order is None:
        result = dict(base)
        result.update({
            'status': STATUS_NO_RELATION,
            'analysis_state': ANALYSIS_COMPLETE,
            'min_order': None,
            'train_min_order': None,
            'holdout_screen': None,
            'escalation': None,
            'candidate_space': None,
            'candidates': [],
            'candidate_count': 0,
            'candidate_budget': {
                'limit': budget, 'compatible_space_size': 0, 'materialized': 0,
                'exhaustive': True, 'state': ANALYSIS_COMPLETE,
            },
            'prediction': None,
            'summary': '',
        })
        result['summary'] = _summary(
            field, status=STATUS_NO_RELATION, effective_order=None, train_min=None,
            screen={'_train_length': n_train, '_holdout_length': n_holdout,
                     '_max_order': max_order, '_scanned_max': scanned_max},
            escalation=None, space=None, budget_block=result['candidate_budget'],
            prediction=None, budget=budget)
        return result

    # 阶段二：用留出约束筛选训练最低阶的整个候选空间。
    holdout_records0, combined0 = solve_combined(field, train, holdout, train_min_order)
    screen = _screen_train_candidates(
        field, train_min_order, train_min_solution, holdout_records0, budget)
    screen['_train_length'] = n_train
    screen['_holdout_length'] = n_holdout
    screen['_max_order'] = max_order
    screen['_scanned_max'] = scanned_max

    escalation = None
    effective_order = train_min_order
    effective_records = holdout_records0
    effective_solution = combined0

    if not combined0['consistent']:
        # 合并方程组不相容 == 训练最低阶的全部候选都被留出段排除（精确证明，
        # 不依赖任何一组抽查候选）。继续向更高阶寻找同时解释全部样本的最低阶。
        escalation = {
            'rejected_order': train_min_order,
            'reason': 'holdout_constraints_incompatible_with_entire_train_min_space',
            'contradiction': list(combined0['contradiction']) if combined0['contradiction'] else None,
            'scan': [],
            'resolved_order': None,
        }
        for order in range(train_min_order + 1, scanned_max + 1):
            records, solution = solve_combined(field, train, holdout, order)
            matrix, _ = train_constraints(train, order)
            entry = {
                'order': order,
                'stage': 'train_plus_holdout',
                'train_equations': len(matrix),
                'holdout_equations': len(records),
                'consistent': solution['consistent'],
                'rank': solution['rank'] if solution['consistent'] else None,
                'nullity': (order - solution['rank']) if solution['consistent'] else None,
                'candidate_count': (p ** (order - solution['rank'])) if solution['consistent'] else None,
            }
            if solution['contradiction'] is not None:
                entry['contradiction'] = list(solution['contradiction'])
            escalation['scan'].append(entry)
            if solution['consistent']:
                effective_order = order
                effective_records = records
                effective_solution = solution
                escalation['resolved_order'] = order
                break

        if escalation['resolved_order'] is None:
            budget_block = {
                'limit': budget,
                'train_min_space_size': screen['train_candidate_space']['size'],
                'compatible_space_size': 0,
                'materialized': screen['materialized'],
                'exhaustive': screen['exhaustive'],
                'state': ANALYSIS_COMPLETE,
            }
            result = dict(base)
            result.update({
                'status': STATUS_NO_RELATION,
                'analysis_state': ANALYSIS_COMPLETE,
                'min_order': None,
                'train_min_order': train_min_order,
                'holdout_screen': screen,
                'escalation': escalation,
                'candidate_space': None,
                'candidates': [],
                'candidate_count': 0,
                'candidate_budget': budget_block,
                'prediction': None,
                'summary': '',
            })
            result['summary'] = _summary(
                field, status=STATUS_NO_RELATION, effective_order=None,
                train_min=train_min_order, screen=screen,
                escalation=escalation, space=None, budget_block=budget_block,
                prediction=None, budget=budget)
            return result

    space = space_block(p, effective_order, effective_solution)
    compatible_candidates, compatible_exhaustive = enumerate_space(
        p, effective_solution['particular'], effective_solution['basis'], budget)

    candidates = []
    power_evidence = []
    for index, coefficients in enumerate(compatible_candidates):
        item = {
            'index': index,
            'coeffs': list(coefficients),
            'polynomial': list(relation_polynomial(p, coefficients)),
        }
        if target is not None:
            value, remainder, steps, modulus = predict_via_residue_power(
                field, train[:effective_order], coefficients, target)
            item['target_value'] = value
            item['remainder'] = remainder
            if target <= DIRECT_CROSSCHECK_LIMIT:
                direct = simulate_forward(field, train[:effective_order], coefficients, target)
                item['direct_check'] = (direct == value)
            else:
                item['direct_check'] = None
            power_evidence.append((remainder, steps, modulus))
        else:
            power_evidence.append(None)
        candidates.append(item)

    prediction = None
    if target is not None:
        prediction = _prediction_block(
            field, train, effective_order, effective_solution, candidates,
            power_evidence, target, budget, compatible_exhaustive)

    analysis_state = ANALYSIS_COMPLETE if compatible_exhaustive else ANALYSIS_UNDETERMINED
    budget_block = {
        'limit': budget,
        'state': analysis_state,
        'compatible_space_size': space['size'],
        'compatible_materialized': len(compatible_candidates),
        'compatible_exhaustive': compatible_exhaustive,
        'train_min_space_size': screen['train_candidate_space']['size'],
        'train_screen_materialized': screen['materialized'],
        'train_screen_exhaustive': screen['exhaustive'],
    }

    status = STATUS_UNIQUE if space['dimension'] == 0 else STATUS_MULTIPLE
    result = dict(base)
    result.update({
        'status': status,
        'analysis_state': analysis_state,
        'min_order': effective_order,
        'train_min_order': train_min_order,
        'holdout_screen': screen,
        'escalation': escalation,
        'candidate_space': space,
        'candidates': candidates,
        'candidate_count': space['size'],
        'candidate_budget': budget_block,
        'prediction': prediction,
        'summary': '',
    })
    result['summary'] = _summary(
        field, status=status, effective_order=effective_order,
        train_min=train_min_order, screen=screen,
        escalation=escalation, space=space, budget_block=budget_block,
        prediction=prediction, budget=budget)
    return result
