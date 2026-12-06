"""递推恢复任务的示例验证（直接调用代数内核，不经过 HTTP）。

运行方式（在 /workspace 下）：

    python3 -m examples.recurrence_demo

覆盖题目要求的三类示例与两个边界机制：

1. 低特征（F_2）下同一最低阶存在多组候选，留出样本逐一检验并排除部分候选；
2. 全零前缀：多组同阶候选但远期预测同值；
3. 留出后仍有多组相容候选，用户指定的较远位置预测存在不同值，
   用两组具体关系与余式幂证据证明可观测差异；
4. 候选系数空间过大时的预算台账与 undetermined 状态；
5. 界内不存在关系、唯一关系、留出排除全部最低阶候选后的升阶。

每个小例都用独立的全系数枚举预言机复核相容候选集合。
"""
from itertools import product

from polyanvil.algebra.field import Field
from polyanvil.algebra.recurrence import analyze_recurrence


def brute_force(p, train, holdout, order):
    observed = list(train) + list(holdout)
    n = len(train)
    survivors = []
    for coeffs in product(range(p), repeat=order):
        if any(sum(coeffs[j] * train[i + j] for j in range(order)) % p
               != train[i + order] for i in range(n - order)):
            continue
        ok = True
        for j, value in enumerate(holdout):
            base = n + j - order
            if sum(coeffs[l] * observed[base + l] for l in range(order)) % p != value:
                ok = False
                break
        if ok:
            survivors.append(coeffs)
    return survivors


def line(title):
    print('\n' + '=' * 78)
    print(title)
    print('=' * 78)


def check_oracle(p, train, holdout, result):
    if result['status'] == 'no_relation' or result['min_order'] is None:
        return
    order = result['min_order']
    if p ** order <= 20000:
        oracle = sorted(brute_force(p, train, holdout, order))
        actual = sorted(tuple(c['coeffs']) for c in result['candidates'])
        assert actual == oracle, (p, train, holdout, order, actual, oracle)
        print(f'  [预言机] 全枚举 F_{p}^{order}={p ** order} 组系数，相容集合一致：{actual}')


def main():
    # 示例 1：低特征多同阶候选 + 留出排除部分候选 -----------------------------
    line('示例 1｜F_2 多组同阶候选，留出 [1] 排除 c=(0,0)，保留 c=(1,1)')
    r1 = analyze_recurrence(Field(2), (1, 1, 0), (1,), 2, target=5)
    print(r1['summary'])
    for verdict in r1['holdout_screen']['verdicts']:
        state = '通过' if verdict['passed'] else (
            f"排除（holdout[{verdict['first_failure']['holdout_index']}] "
            f"残差={verdict['first_failure']['residual']}）")
        print(f"  候选 c={verdict['coeffs']}  关系多项式 {verdict['polynomial']}  -> {state}")
    assert r1['status'] == 'unique'
    assert [v['coeffs'] for v in r1['holdout_screen']['verdicts'] if not v['passed']] == [[0, 0]]
    check_oracle(2, [1, 1, 0], [1], r1)

    # 示例 2：全零前缀 -------------------------------------------------------
    line('示例 2｜全零前缀：阶 1 有 c=0/1 两组候选，全零留出全通过，T=10 同值 0')
    r2 = analyze_recurrence(Field(2), (0, 0, 0, 0), (0, 0, 0), 2, target=10)
    print(r2['summary'])
    for c in r2['candidates']:
        print(f"  候选 c={c['coeffs']}  关系多项式 {c['polynomial']}  "
              f"T=10 余式 {c['remainder']}  预测 {c['target_value']}")
    assert r2['status'] == 'multiple' and r2['prediction']['distinct_values'] == [0]
    check_oracle(2, [0, 0, 0, 0], [0, 0, 0], r2)

    # 示例 3：多相容候选在远处给出不同值，具体关系证明 ------------------------
    line('示例 3｜留出后仍有两组阶 3 相容候选；T=8 预测 1 vs 0（可观测差异）')
    r3 = analyze_recurrence(Field(2), (0, 0, 1), (0, 1), 3, target=8)
    print(r3['summary'])
    print('  留出检验的候选空间：训练阶 3 共 8 组，两条留出约束（窗口与右端）：')
    for eq in r3['holdout_screen']['equations']:
        print(f"    holdout[{eq['holdout_index']}] 全局下标 {eq['global_index']}: "
              f"窗口 {eq['window']} = 右端 {eq['rhs']}")
    print('  8 组训练候选的留出筛查（含被排除者的失败位置与残差）：')
    for v in r3['holdout_screen']['verdicts']:
        mark = '保留' if v['passed'] else '排除'
        fail = '' if v['passed'] else f"，首个失败 holdout[{v['first_failure']['holdout_index']}] 残差 {v['first_failure']['residual']}"
        print(f"    c={v['coeffs']} -> {mark}{fail}")
    for w in r3['prediction']['witnesses']:
        steps = '；'.join(f"bit={s['bit']} 前缀余式={list(s['residue'])}"
                         for s in w['remainder_power_steps'])
        print(f"  差异见证：关系 c={w['coeffs']}，R(x)={w['polynomial']}，"
              f"x^8 mod R = {w['remainder']}，预测 s_8 = {w['value']}")
        print(f"    余式幂二进制前缀（原余式幂流程）：{steps}")
    values = {tuple(w['coeffs']): w['value'] for w in r3['prediction']['witnesses']}
    assert values == {(0, 1, 0): 1, (1, 1, 0): 0}
    assert r3['prediction']['determinate'] is False
    check_oracle(2, [0, 0, 1], [0, 1], r3)
    print('  结论：两组关系都满足全部训练与留出样本，但 s_8 分别为 1 与 0，差异可观测。')

    # 示例 4：预算与未判定 ---------------------------------------------------
    line('示例 4｜F_1009 大候选空间 + budget=8：明确预算台账与 undetermined 状态')
    r4 = analyze_recurrence(Field(1009), (0, 0, 0, 0), (0,), 1, target=7, budget=8)
    print(r4['summary'])
    print('  预算台账：', r4['candidate_budget'])
    assert r4['analysis_state'] == 'undetermined'
    assert r4['candidate_budget']['compatible_space_size'] == 1009
    assert r4['candidate_budget']['compatible_materialized'] == 8

    # 示例 5：不存在关系 -----------------------------------------------------
    line('示例 5｜max_order=1 与 [1,1,0] 冲突：界内不存在齐次线性递推')
    r5 = analyze_recurrence(Field(2), (1, 1, 0), (1,), 1)
    print(r5['summary'])
    assert r5['status'] == 'no_relation'

    # 示例 6：唯一关系（F_5 Fibonacci） -------------------------------------
    line('示例 6｜F_5 唯一阶 2 关系 s_{n+2}=s_n+s_{n+1}，T=10 预测 4')
    r6 = analyze_recurrence(Field(5), (1, 1, 2, 3), (0, 3, 3), 4, target=10)
    print(r6['summary'])
    assert r6['status'] == 'unique' and r6['prediction']['distinct_values'] == [4]
    check_oracle(5, [1, 1, 2, 3], [0, 3, 3], r6)

    # 示例 7：留出排除全部最低阶候选 -> 升阶 --------------------------------
    line('示例 7｜留出 [1,0] 排除阶 2 全部两组候选（消元证明），升阶到 3 仍有歧义')
    r7 = analyze_recurrence(Field(2), (1, 1, 0), (1, 0), 3, target=8)
    print(r7['summary'])
    for v in r7['holdout_screen']['verdicts']:
        print(f"  阶2候选 c={v['coeffs']} passed={v['passed']} residuals={v['holdout_residuals']}")
    for c in r7['candidates']:
        print(f"  阶3相容候选 c={c['coeffs']} T=8 预测 {c['target_value']}")
    assert r7['escalation']['resolved_order'] == 3
    assert r7['prediction']['distinct_values'] == [0, 1]
    check_oracle(2, [1, 1, 0], [1, 0], r7)

    print('\n全部示例验证通过：分类（不存在/唯一/多组）、留出全候选筛选、'
          '远预测同异值及具体关系证据、预算未判定状态均符合预期；余式幂流程照常复用。')


if __name__ == '__main__':
    main()
