"""含错点值插值的四类输入验证与预算取舍演示。

运行：

    python3 -m examples.robust_cases

也可直接：

    python3 examples/robust_cases.py

脚本通过与 HTTP 完全相同的服务入口 ``polyanvil.service.engine.run`` 执行
``interpolate`` 操作，并对每张凭证做完整复算比对。覆盖任务要求的两种
验证情况（GF(7) 点数不足致多解；比通常插值多几个点且含错值致唯一），
以及两类预算取舍输入（低错误预算+多样本；少样本+高错误预算），另含
无解判定与预算耗尽保有候选的场景。
"""
import json
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from polyanvil.service.engine import run  # noqa: E402
from polyanvil.proof.verify import verify  # noqa: E402
from polyanvil.service.samples import SAMPLES  # noqa: E402

# 展示顺序即任务叙述顺序。
ROBUST_KEYS = [
    'interpolate_ambiguous',        # GF(7) 点数不足以证明唯一 -> multiple
    'interpolate_noisy_gf7',        # GF(7) 七点含一个错值 -> unique
    'interpolate_noisy',             # GF(11) 八点、度数界 2、两个错值 -> unique
    'interpolate_many_low_errors',   # 低错误预算、样本较多 -> 极小搜索空间
    'interpolate_few_many_errors',   # 样本很少、允许较多错误 -> 多解
    'interpolate_none',              # 无满足限制的多项式 -> none + 覆盖依据
    'interpolate_budget',            # 大组合空间 + 小预算 -> budget_limited 保候选
]

EXPECT = {
    'interpolate_ambiguous': {
        'status': 'multiple', 'min_candidates': 2,
        'title': '情况一 · GF(7) 点数不足，不能证明唯一',
    },
    'interpolate_noisy_gf7': {
        'status': 'unique', 'poly': [2, 1, 3], 'error_indices': [4],
        'title': '情况二a · GF(7) 七个点（二次插值通常只需三点）含一个错值',
    },
    'interpolate_noisy': {
        'status': 'unique', 'poly': [1, 2, 3], 'error_indices': [2, 5],
        'title': '情况二b · GF(11) 八个点（二次多项式只需三点）含两个错值',
    },
    'interpolate_many_low_errors': {
        'status': 'unique', 'poly': [2, 0, 1, 0, 3], 'error_indices': [17],
        'title': '预算取舍 A · 24 个样本、错误预算 1：错误子集枚举仅 25 个假设',
    },
    'interpolate_few_many_errors': {
        'status': 'multiple', 'min_candidates': 2, 'candidate_count': 37,
        'title': '预算取舍 B · 4 个样本、允许 2 个错误：弱约束仿射枚举得 37 个候选',
    },
    'interpolate_none': {
        'status': 'none', 'proof_kind': 'exhaustive_coverage',
        'title': '无解判定 · 一次次数界 1 且要求全对的四点锯齿',
    },
    'interpolate_budget': {
        'status': 'budget_limited', 'min_candidates': 1,
        'candidate_poly': [1, 0, 2, 0, 0, 0, 3], 'error_count': 8,
        'title': '预算安全阀 · C(20,7)=77520 锚点空间，4000 tick 内只覆盖少许假设',
    },
}


def build_request(key):
    p, arguments = SAMPLES[key]
    return {'p': p, 'operation': 'interpolate', 'arguments': dict(arguments)}


def run_key(key):
    receipt = run(build_request(key))
    # 凭证复算：verify 内部从规范请求重执行并完整比对凭证。
    recomputed = verify(receipt)
    assert recomputed['receipt_id'] == receipt['receipt_id'], f'{key} 凭证复算不一致'
    return receipt


def assert_case(key, receipt):
    """对 /run 返回的凭证（或直接引擎结果）做语义断言。"""
    spec = EXPECT[key]
    result = receipt['result']
    args = receipt['request']['arguments']
    assert result['mode'] == 'bounded_interpolation', key
    assert result['status'] == spec['status'], (key, result['status'], result)

    # 所有保留候选都必须真实满足限制，且不一致点记录与独立核对一致。
    for cand in result['candidates']:
        assert cand['mismatch_count'] <= args['max_errors'], key
        assert cand['degree'] <= args['max_degree'], key
        assert cand['verified'] is True, key
        assert cand.get('cross_verified') is True, key
        assert [m['index'] for m in cand['mismatch_points']] == cand['cross_mismatch_indices'], key

    if spec['status'] == 'unique':
        assert result['poly'] == spec['poly'], (key, result['poly'])
        assert [m['index'] for m in result['mismatch_points']] == spec['error_indices'], key
        assert result['check']['ok'] is True and result['check']['within_error_bound']
        assert result['proven'] is True
        if spec.get('proof_kind'):
            assert result['proof']['kind'] == spec['proof_kind']
    elif spec['status'] == 'multiple':
        assert len(result['candidates']) >= spec['min_candidates'], key
        polys = [tuple(c['poly']) for c in result['candidates']]
        assert len(set(polys)) == len(polys), f'{key} 保留候选必须互不相同'
        assert result['proven'] is True and result['search_exhausted'] is True
        if 'candidate_count' in spec:
            assert result['candidate_count'] == spec['candidate_count'], key
    elif spec['status'] == 'none':
        assert result['candidates'] == [] and result['candidate_count'] == 0
        assert result['proof'] is not None and result['proof']['kind'] == spec['proof_kind']
        assert result['proven'] is True
    elif spec['status'] == 'budget_limited':
        assert result['proven'] is False and result['search_exhausted'] is False
        assert len(result['candidates']) >= spec['min_candidates']
        cand = result['candidates'][0]
        if 'candidate_poly' in spec:
            assert cand['poly'] == spec['candidate_poly'], key
        if 'error_count' in spec:
            assert cand['mismatch_count'] == spec['error_count'], key
    return result


def _poly_text(poly):
    if not poly:
        return '[]（零多项式）'
    return '[' + ', '.join(str(c) for c in poly) + ']'


def print_report(receipts):
    print('=' * 78)
    print('系数砧 · 含错点值插值（有界候选搜索）验证报告')
    print('=' * 78)
    for key in ROBUST_KEYS:
        result = receipts[key]['result']
        spec = EXPECT[key]
        print('\n● ' + spec['title'])
        print(f"  请求 p={receipts[key]['request']['p']} 参数={json.dumps(receipts[key]['request']['arguments'], ensure_ascii=False)}")
        b = result['budget']
        print(f"  结论 status={result['status']} proven={result['proven']} "
              f"exhausted={result['search_exhausted']} 策略={result['strategy']}")
        print(f"  预算 tick 上限={b['tick_limit']} 实际用={b['ticks_used']} "
              f"生成假设={b['hypotheses_generated']} 去重多项式={b['distinct_polynomials_seen']} "
              f"找到候选={b['candidates_found']} 预算耗尽={b['exhausted']}")
        if result['proof']:
            p = result['proof']
            print(f"  判定依据[{p['kind']}]: {p.get('argument') or p.get('statement') or ''}")
            if p['kind'] == 'root_count_bound':
                print(f"    不等式 {p['inequality']} 成立={p['holds']}")
            elif 'completions_per_anchor' in p:
                print(f"    覆盖空间: 锚集 {p['anchor_subsets_total']} 组 × "
                      f"每组 {p['completions_per_anchor']} 个系数补全"
                      f"（估计 {p['generated_total_estimate']}），实查假设 "
                      f"{p.get('hypotheses_checked')}")
            elif 'anchor_subsets_total' in p:
                print(f"    覆盖空间: {p['generator']} 总子集 {p['anchor_subsets_total']}，"
                      f"实查 {p.get('hypotheses_checked')}")
            elif 'error_subsets_total' in p:
                print(f"    覆盖空间: {p['generator']} 错误子集总数 {p['error_subsets_total']}，"
                      f"实查 {p.get('hypotheses_checked')}")
        for i, cand in enumerate(result['candidates'][:4]):
            print(f"  候选 {i + 1}: poly={_poly_text(cand['poly'])} 次数={cand['degree']} "
                  f"一致={cand['match_count']} 不一致={cand['mismatch_count']} "
                  f"交叉核对={'通过' if cand.get('cross_verified') else '失败'}")
            for m in cand['mismatch_points']:
                print(f"      不一致点 #{m['index']}: x={m['x']} 观测 y={m['observed_y']} "
                      f"候选期望 y={m['expected_y']}")
        if result['status'] == 'multiple' and result['candidate_count'] is not None:
            print(f"  完备枚举共 {result['candidate_count']} 个不同候选，"
                  f"凭证保留前 {result['candidates_retained']} 组。")
        print(f"  结论说明: {result['conclusion']}")

    # 缺省预算下的大组合输入：同样必须诚实保留候选而非给确定结论。
    big_request = build_request('interpolate_budget')
    big_request['arguments'] = {k: v for k, v in big_request['arguments'].items()
                               if k != 'budget_ticks'}
    big_receipt = run(big_request)
    big_result = big_receipt['result']
    print('\n● 预算取舍对照 · 同一组 20 点/次数界 6/错误预算 8，不提交 budget_ticks（默认 2_000_000）')
    print(f"  status={big_result['status']} ticks={big_result['budget']['ticks_used']} "
          f"假设={big_result['budget']['hypotheses_generated']} "
          f"锚点空间总量=C(20,7)=77520；保留候选={big_result['candidates_retained']} "
          f"首个候选={_poly_text(big_result['candidates'][0]['poly'])}")
    print('  说明: 预算内只覆盖约 5 千余个锚点假设，搜索未走完，系统报 budget_limited；')
    print('        第一个锚点子集（前 7 个坐标全部来自真多项式）即恢复真候选并逐项核对，')
    print('        因此“已找到的候选”被明确保有，且不谎称唯一或无解。')

    print('\n' + '=' * 78)
    print('预算取舍结论:')
    print('  * 低错误预算+多样本：错误子集空间仅 ΣC(24,≤1)=25 个假设，')
    print('    且 n >= D+2E+1 的根计数判据即时保证唯一（本例首个假设即恢复真多项式，实查 1 个）；')
    print('    计算量随错误预算 E 的组合数增长，与次数的幂空间无关。')
    print('  * 少样本+高错误预算：保证正确的点数 n-E 可能小于 D+1，改用锚集仿射')
    print('    空间枚举；本例 6 组锚集 × 每组 7 个系数补全 = 42 个多项式即走完，')
    print('    得到 37 个候选的多解结论——搜索代价很小，但宽松限制使可行域很宽，')
    print('    系统据此给出两组（实际保留前 8 组）不同结果而非强行唯一。')
    print('  * 任何提交都有确定性 tick 上限；预算不足时状态为 budget_limited 并保留')
    print('    已核对候选，凭证复算可逐位重现同一结论与计数。')
    print('=' * 78)


def main():
    receipts = {}
    for key in ROBUST_KEYS:
        receipt = run_key(key)
        assert_case(key, receipt)
        receipts[key] = receipt

    # 经典插值语义不变：无限制参数时结果结构与旧实现一致。
    legacy = run({'p': 7, 'operation': 'interpolate',
                  'arguments': SAMPLES['interpolate'][1]})
    lr = legacy['result']
    assert lr['poly'] == [2, 1, 3] and lr['matches'] is True
    assert lr['degree_bound'] == 2 and len(lr['steps']) == 3
    assert 'mode' not in lr

    # 同一参数重复提交：凭证身份与结果完全确定。
    r1 = run_key('interpolate_noisy')
    r2 = run_key('interpolate_noisy')
    assert r1['receipt_id'] == r2['receipt_id']

    print_report(receipts)
    print('\n全部含错插值场景断言通过（含凭证复算、经典语义回归与确定性）。')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except AssertionError as exc:
        print('ROBUST_CASES_ASSERT_FAILED:', exc, file=sys.stderr)
        sys.exit(1)
