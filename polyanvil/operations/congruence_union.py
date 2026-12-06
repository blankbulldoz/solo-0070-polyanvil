"""操作层：共享因子模约束综合（独立入口 crt_union）。

与 ``operations.congruence.congruence``（互素合并 ``crt``）并列：
旧入口继续拒绝共享因子并保持原凭证；本入口接受共享因子、非首一等价模，
返回 solved / conflict / budget_exhausted 三类确定结果及完整证据。
"""

from polyanvil.service.union import parse_union_request
from polyanvil.algebra.union import (
    parse_constraint, reduce_record, solve_records, budget_outcome,
)
from polyanvil.algebra.budget import DivisionMeter, BudgetExhaustedError


def congruence_union(field, raw):
    args, budget = parse_union_request(raw)
    meter = DivisionMeter(budget)

    # 第一阶段：全部约束解析为域内规范系数（不触发除法预算），
    # 并以此冻结凭证中的规范请求——即使预算随后用尽，请求仍完整可复算。
    parsed = [parse_constraint(field, entry, index)
              for index, entry in enumerate(args['constraints'])]
    canonical_args = {
        'constraints': [{'modulus': rec['modulus'], 'residue': rec['residue']}
                        for rec in parsed],
        'division_budget': budget,
    }

    records = []
    meter.set_stage('normalize')
    try:
        for record in parsed:
            records.append(reduce_record(field, record, meter))
        result = solve_records(field, records, meter)
    except BudgetExhaustedError as exc:
        meter.set_stage(exc.stage)
        result = budget_outcome(meter, partial={
            'stage': exc.stage,
            'reduced_constraints': len(records),
            'total_constraints': len(parsed),
        })
    return canonical_args, result
