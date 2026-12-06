"""递推恢复功能的独立测试。

运行：``python3 -m unittest discover -s tests -v``

除了核对题目要求的三个示例（低特征多同阶候选、全零前缀、留出排除部分候选）
与预算未判定状态外，还用独立的全系数枚举作为预言机，在大量小规模随机序列上
交叉验证高斯消元解空间、候选集合与远期预测；并经真实服务引擎验证凭证与
原余式幂工作流未受影响。
"""
import json
import random
import unittest
from itertools import product

from polyanvil.algebra.field import Field
from polyanvil.algebra.errors import InputError
from polyanvil.algebra.recurrence import (
    analyze_recurrence,
    predict_via_residue_power,
    simulate_forward,
    relation_polynomial,
)
from polyanvil.service.engine import run
from polyanvil.proof.verify import verify


def brute_force_compatible(p, train, holdout, order):
    """独立预言机：枚举 F_p^order 全部系数，返回满足训练+留出方程的候选。"""
    n = len(train)
    observed = list(train) + list(holdout)
    survivors = []
    for coeffs in product(range(p), repeat=order):
        ok = True
        for i in range(n - order):
            if sum(coeffs[j] * train[i + j] for j in range(order)) % p != train[i + order]:
                ok = False
                break
        if not ok:
            continue
        for j, value in enumerate(holdout):
            base = n + j - order
            if sum(coeffs[l] * observed[base + l] for l in range(order)) % p != value:
                ok = False
                break
        if ok:
            survivors.append(tuple(coeffs))
    return survivors


def engine_request(p, operation, arguments):
    return run({'p': p, 'operation': operation, 'arguments': arguments})


class CanonicalExamples(unittest.TestCase):
    def test_multiple_candidates_holdout_excludes_one(self):
        # 题目示例一：F_2 下 [1,1,0] 在阶 2 有 (0,0)/(1,1) 两组同阶候选；
        # 留出 [1] 逐一检验后排除 (0,0)，保留唯一 Fibonacci 型关系。
        result = analyze_recurrence(Field(2), (1, 1, 0), (1,), 2, target=5)
        self.assertEqual(result['status'], 'unique')
        self.assertEqual(result['min_order'], 2)
        scan = {row['order']: row for row in result['train_scan']}
        self.assertFalse(scan[1]['consistent'])
        self.assertEqual(scan[2]['candidate_count'], 2)
        verdicts = {tuple(v['coeffs']): v for v in result['holdout_screen']['verdicts']}
        self.assertEqual(set(verdicts), {(0, 0), (1, 1)})
        self.assertFalse(verdicts[(0, 0)]['passed'])
        self.assertEqual(verdicts[(0, 0)]['first_failure']['residual'], 1)
        self.assertTrue(verdicts[(1, 1)]['passed'])
        self.assertEqual(result['candidates'][0]['coeffs'], [1, 1])
        self.assertEqual(result['prediction']['distinct_values'], [0])
        self.assertTrue(all(c['direct_check'] for c in result['candidates']))

    def test_all_zero_prefix_gives_same_far_value(self):
        # 题目示例二：全零前缀在最低阶 1 有 c=0/1 两组关系，全零留出全部通过；
        # 零初始状态下两组候选在任意远位置都预测 0（多关系但预测同值）。
        result = analyze_recurrence(Field(2), (0, 0, 0, 0), (0, 0, 0), 2, target=10)
        self.assertEqual(result['status'], 'multiple')
        self.assertEqual(result['min_order'], 1)
        self.assertEqual(result['candidate_count'], 2)
        self.assertEqual([c['coeffs'] for c in result['candidates']], [[0], [1]])
        self.assertTrue(all(v['passed'] for v in result['holdout_screen']['verdicts']))
        self.assertTrue(result['prediction']['determinate'])
        self.assertEqual(result['prediction']['distinct_values'], [0])

    def test_persistent_ambiguity_has_observable_difference(self):
        # 题目核心：留出后仍有两组最低阶候选，指定远处 T=8 时给出不同值，
        # 且两组具体关系都通过全部约束，余式幂证据与直接仿真一致。
        result = analyze_recurrence(Field(2), (0, 0, 1), (0, 1), 3, target=8)
        self.assertEqual(result['status'], 'multiple')
        self.assertEqual(result['min_order'], 3)
        self.assertEqual([c['coeffs'] for c in result['candidates']], [[0, 1, 0], [1, 1, 0]])
        prediction = result['prediction']
        self.assertFalse(prediction['determinate'])
        self.assertEqual(prediction['distinct_values'], [0, 1])
        witnesses = {tuple(w['coeffs']): w for w in prediction['witnesses']}
        self.assertEqual(witnesses[(0, 1, 0)]['value'], 1)
        self.assertEqual(witnesses[(1, 1, 0)]['value'], 0)
        for coeffs, expected in [((0, 1, 0), 1), ((1, 1, 0), 0)]:
            value, remainder, steps, modulus = predict_via_residue_power(
                Field(2), (0, 0, 1), coeffs, 8)
            self.assertEqual(value, expected)
            self.assertEqual(modulus, list(relation_polynomial(2, coeffs)))
            self.assertEqual(value, simulate_forward(Field(2), (0, 0, 1), coeffs, 8))
            self.assertTrue(steps)
        # 独立枚举预言机确认相容集合恰好这两组
        self.assertEqual(
            sorted(brute_force_compatible(2, [0, 0, 1], [0, 1], 3)),
            [(0, 1, 0), (1, 1, 0)])

    def test_budget_returns_undetermined_state(self):
        # 系数空间大到无法逐个穷举时：精确分类仍给出 1009 组，预算 8 物化 8 组，
        # 候选台账明确标记 undetermined，而不是声称已穷尽。
        result = analyze_recurrence(Field(1009), (0, 0, 0, 0), (0,), 1,
                                    target=7, budget=8)
        self.assertEqual(result['status'], 'multiple')
        self.assertEqual(result['candidate_count'], 1009)
        self.assertEqual(result['analysis_state'], 'undetermined')
        self.assertFalse(result['candidate_budget']['compatible_exhaustive'])
        self.assertEqual(result['candidate_budget']['compatible_materialized'], 8)
        self.assertFalse(result['holdout_screen']['exhaustive'])
        # 提高预算到可穷尽后状态转为 complete，候选全部物化。
        full = analyze_recurrence(Field(1009), (0, 0, 0, 0), (0,), 1,
                                  target=7, budget=1009)
        self.assertEqual(full['analysis_state'], 'complete')
        self.assertEqual(len(full['candidates']), 1009)

    def test_no_relation_within_bound(self):
        result = analyze_recurrence(Field(2), (1, 1, 0), (1,), 1)
        self.assertEqual(result['status'], 'no_relation')
        self.assertIsNone(result['min_order'])
        self.assertEqual(result['train_scan'][0]['contradiction'], [0, 1])

    def test_unique_fibonacci_mod5_and_residue_power(self):
        result = analyze_recurrence(Field(5), (1, 1, 2, 3), (0, 3, 3), 4, target=10)
        self.assertEqual(result['status'], 'unique')
        self.assertEqual(result['min_order'], 2)
        self.assertEqual(result['candidates'][0]['coeffs'], [1, 1])
        self.assertEqual(result['prediction']['distinct_values'], [4])
        self.assertEqual(result['prediction']['witnesses'][0]['remainder'], [4])

    def test_all_min_candidates_rejected_then_escalate(self):
        # 留出 [1,0] 分别在两条样本上排除阶 2 的全部两组候选（消元证明交集为空，
        # 而非抽查一组）；升阶到 3 后找到两组相容关系且 T=8 预测不同。
        result = analyze_recurrence(Field(2), (1, 1, 0), (1, 0), 3, target=8)
        self.assertEqual(result['status'], 'multiple')
        self.assertEqual(result['train_min_order'], 2)
        self.assertEqual(result['min_order'], 3)
        self.assertEqual(result['holdout_screen']['passed_materialized'], 0)
        self.assertEqual(result['holdout_screen']['rejected_materialized'], 2)
        self.assertEqual(result['escalation']['resolved_order'], 3)
        self.assertEqual([c['coeffs'] for c in result['candidates']], [[0, 1, 0], [1, 0, 1]])
        self.assertEqual(result['prediction']['distinct_values'], [0, 1])


class RandomizedOracleCrossCheck(unittest.TestCase):
    def test_small_sequences_against_brute_force(self):
        rng = random.Random(20261206)
        checked = 0
        for p in (2, 3, 5):
            field = Field(p)
            for _ in range(120):
                n_train = rng.randint(3, 6)
                m_hold = rng.randint(1, 3)
                train = tuple(rng.randrange(p) for _ in range(n_train))
                holdout = tuple(rng.randrange(p) for _ in range(m_hold))
                max_order = rng.randint(1, min(4, n_train))
                target = n_train + m_hold + rng.randint(0, 6)
                result = analyze_recurrence(field, train, holdout, max_order,
                                             target=target, budget=4096)
                self.assertIn(result['status'], {'no_relation', 'unique', 'multiple'})
                # 结果必须可 JSON 序列化（凭证冻结依赖）。
                json.dumps(result, ensure_ascii=False)
                if result['status'] == 'no_relation':
                    continue
                order = result['min_order']
                oracle = brute_force_compatible(p, list(train), list(holdout), order)
                if p ** order <= 20000:
                    self.assertEqual(sorted(tuple(c['coeffs']) for c in result['candidates']),
                                     sorted(oracle),
                                     msg=(p, train, holdout, order, result['candidates']))
                    self.assertEqual(result['candidate_count'], len(oracle))
                    for candidate in result['candidates']:
                        c = tuple(candidate['coeffs'])
                        # 每个报告候选都必须满足全部已观测方程。
                        self.assertIn(c, oracle)
                        self.assertEqual(candidate['target_value'],
                                         simulate_forward(field, train[:order], c, target))
                        self.assertTrue(candidate['direct_check'])
                    checked += 1
        self.assertGreater(checked, 20)


class ServiceAndReceipt(unittest.TestCase):
    def test_http_engine_receipt_roundtrip_and_verify(self):
        receipt = engine_request(2, 'recurrence', {
            'train': [0, 0, 1], 'holdout': [0, 1], 'max_order': 3,
            'target': 8, 'budget': 64})
        self.assertEqual(receipt['request']['operation'], 'recurrence')
        self.assertEqual(receipt['result']['status'], 'multiple')
        recomputed = verify(receipt)
        self.assertEqual(recomputed, receipt)

    def test_verification_tamper_rejected(self):
        receipt = engine_request(2, 'recurrence', {
            'train': [1, 1, 0], 'holdout': [1], 'max_order': 2})
        receipt['result']['status'] = 'unique' if receipt['result']['status'] != 'unique' else 'multiple'
        with self.assertRaises(InputError):
            verify(receipt)

    def test_input_rejection_paths(self):
        bad_requests = [
            {'p': 2, 'operation': 'recurrence',
             'arguments': {'train': [1, 0], 'holdout': [], 'max_order': 1}},
            {'p': 2, 'operation': 'recurrence',
             'arguments': {'train': [1, 0], 'holdout': [1], 'max_order': 1, 'target': 1}},
            {'p': 9, 'operation': 'recurrence',
             'arguments': {'train': [1, 0], 'holdout': [1], 'max_order': 1}},
            {'p': 2, 'operation': 'recurrence',
             'arguments': {'train': [1, 0], 'holdout': [1], 'max_order': 129}},
            {'p': 2, 'operation': 'recurrence',
             'arguments': {'train': [1, 0], 'holdout': 'x', 'max_order': 1}},
            {'p': 2, 'operation': 'recurrence',
             'arguments': {'train': [1, 0], 'holdout': [1], 'max_order': 1, 'budget': 0}},
            {'p': 2, 'operation': 'recurrence',
             'arguments': {'train': [1, 0], 'holdout': [1], 'max_order': 1, 'bogus': 1}},
            {'p': 2, 'operation': 'bogus', 'arguments': {}},
        ]
        for request in bad_requests:
            with self.subTest(request=request):
                with self.assertRaises(InputError):
                    run(request)

    def test_original_residue_power_workflow_unchanged(self):
        # “原余式幂仍照常使用”：既有 power 操作的样例结果保持不变。
        receipt = engine_request(5, 'power', {
            'base': [0, 1], 'modulus': [2, 0, 1], 'exponent': 17})
        self.assertEqual(receipt['result']['residue'], [0, 1])
        self.assertEqual(len(receipt['result']['steps']), 5)


if __name__ == '__main__':
    unittest.main(verbosity=2)
