"""三类目标缺陷的变异负控夹具。

每个夹具都从**真实服务对某个确定输入产出的正确结果**出发，只篡改一个代数
层面（或构造一个自洽的错误分解），然后交给与正式矩阵完全相同的
:func:`verification.checks.validate_*` 判定。套件要求：

1. 未篡改的源结果必须全部通过（阳性对照，由 runner 执行）；
2. 每个变异必须被至少一个**指定约束编号**捕获，且证据能定位到具体下标/次数；
3. 对 M1 额外要求 ``DIV_IDENTITY`` 仍为通过——证明“恒等式成立”本身不足以
   发现余式次数错误；对 M2 额外记录整除约束通过而最大性约束失败；
   对 M3 额外保留顶层终值正确，证明前缀链/末链接是必要判据。

这些变异同时是验证器自身的变异测试：若将来判据被削弱，``mutations`` lane
会失败并给出未检出的变异编号。
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Callable

from . import indalgebra as ia

Mutator = Callable[[int, dict[str, Any], dict[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class MutationSpec:
    mid: str
    bug_class: str
    title: str
    p: int
    operation: str
    arguments: dict[str, Any]
    expected_codes: tuple[str, ...]
    mutate: Mutator
    description: str
    maximality: str = "enum"
    direct_prefix: bool = False
    require_code_ok: tuple[str, ...] = ()  # 这些约束必须仍通过（区分度证据）


# ---------------------------------------------------------------------------
# 变异构造器
# ---------------------------------------------------------------------------

def _m1_oversized(p: int, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """构造“恒等式仍成立但余式次数错误”的分解：
    r' = r + b·x^deg b，q' = q − x^deg b，则 b q' + r' = a 不变，
    而 deg r' = 2 deg b ≥ deg b，严格界被破坏。"""
    out = copy.deepcopy(result)
    b = ia.as_poly(p, args["b"])
    q = ia.as_poly(p, out["quotient"])
    r = ia.as_poly(p, out["remainder"])
    h = ia.monomial(p, 1, ia.degree(b))
    q2 = ia.sub(p, q, h)
    r2 = ia.add(p, r, ia.mul(p, b, h))
    out["quotient"] = list(q2)
    out["remainder"] = list(r2)
    return out


def _m1_boundary_equal(p: int, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """最小越界：精确整除格（r=0）上令 r'=b（deg 恰等于 deg b）、q'=q−1，
    恒等式保持，余式次数恰好顶到边界。"""
    out = copy.deepcopy(result)
    b = ia.as_poly(p, args["b"])
    q = ia.as_poly(p, out["quotient"])
    q2 = ia.sub(p, q, (1,))
    out["quotient"] = list(q2)
    out["remainder"] = list(b)
    return out


def _m2_lazy_constant(p: int, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """把声明 gcd 降级为常数 1（任何多项式的公因式，但远非最大）。"""
    out = copy.deepcopy(result)
    out["gcd"] = [1]
    return out


def _m2_proper_factor(p: int, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """把声明 gcd 换成已知真 gcd 的一个真因子 f1（仍整除 a,b，但不是最大）。"""
    out = copy.deepcopy(result)
    out["gcd"] = [1, 1]  # x+1（构造中 G=(x+1)(x+2)，它是真因子）
    return out


def _m2_oracle_proper_factor(p: int, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(result)
    out["gcd"] = [1, 1]  # GF(5) 构造中 G=(x+1)(x+2)，x+1 是真公因式
    return out


def _m3_mid_prefix(p: int, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """篡改中间第 2 条前缀余式的一个系数；顶层终值与末前缀不动。"""
    out = copy.deepcopy(result)
    r = list(out["steps"][2]["residue"])
    r[0] = (r[0] + 1) % p
    if all(c == 0 for c in r):
        r = [1]
    out["steps"][2]["residue"] = r
    return out


def _m3_last_prefix_wrong(p: int, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """只改错最后一条前缀余式，顶层 result.residue 保持正确——
    即“幂前缀错误而最后结果碰巧正确”的标准形态。"""
    out = copy.deepcopy(result)
    true_last = list(out["steps"][-1]["residue"])
    fake = [1] if true_last != [1] else [2]
    out["steps"][-1]["residue"] = fake
    return out


def _m3_shortcut(p: int, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """模拟“每条前缀都记录最终结果”的缺陷：把第 1 条前缀替换为正确终值。"""
    out = copy.deepcopy(result)
    out["steps"][1]["residue"] = copy.deepcopy(out["residue"])
    return out


def _m3_bit_flip(p: int, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(result)
    k = 2
    out["steps"][k]["bit"] = 1 - int(out["steps"][k]["bit"])
    return out


def _m3_final_wrong(p: int, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """终值本身被改（对照用：独立终值预言机必须捕获）。"""
    out = copy.deepcopy(result)
    r = list(out["residue"])
    r[0] = (r[0] + 1) % p
    if all(c == 0 for c in r):
        r = [1]
    out["residue"] = r
    return out


# ---------------------------------------------------------------------------
# 夹具清单（输入本身都取自矩阵覆盖域内的确定构造）
# ---------------------------------------------------------------------------

def build_mutation_specs() -> list[MutationSpec]:
    # M1 源 1：GF(3) 非首一除式、一般次数结构
    m1_args_gf3 = {"a": [2, 0, 1, 1], "b": [1, 2]}  # b = 1 + 2x（非首一，deg1）

    # M1 源 2：GF(2) 精确除法 a=(x+1)(x²+1)=1+x+x²+x³
    m1_args_exact = {"a": [1, 1, 1, 1], "b": [1, 1]}

    # M2 源：GF(3)，G=(x+1)(x+2)=x²+2=[2,0,1]（首一 deg2），A=x，B=x+1
    p3 = 3
    G3 = ia.product(p3, [[1, 1], [2, 1]])
    assert G3 == (2, 0, 1), G3
    a3 = ia.mul(p3, G3, (0, 1))
    b3 = ia.mul(p3, G3, (1, 1))
    m2_args_gf3 = {"a": list(a3), "b": list(b3)}
    # 构造自检：真实 gcd 必须是 G3（若构造写错，mutation lane 源阳性对照会报）
    assert ia.gcd_monic(p3, a3, b3) == G3, (G3, ia.gcd_monic(p3, a3, b3))

    # M2 源（GF5 oracle 层）：G5=(x+1)(x+2)=x²+3x+2=[2,3,1]，A=x²，B=x+1
    p5 = 5
    G5 = ia.product(p5, [[1, 1], [2, 1]])
    a5 = ia.mul(p5, G5, (0, 0, 1))
    b5 = ia.mul(p5, G5, (1, 1))
    assert ia.gcd_monic(p5, a5, b5) == G5

    # M3 源：GF(5) 官方样例 power，e=17='10001'，5 条前缀
    m3_args = {"base": [0, 1], "modulus": [2, 0, 1], "exponent": 17}

    return [
        MutationSpec(
            mid="M1-DIV-identity-ok-bad-degree-oversized",
            bug_class="identity_holds_but_remainder_degree_wrong",
            title="恒等式成立但余式次数越界（加 b·x^deg b 的自洽错误分解）",
            p=3, operation="divide", arguments=m1_args_gf3,
            expected_codes=("DIV_REMAINDER_BOUND",),
            require_code_ok=("DIV_IDENTITY",),
            mutate=_m1_oversized,
            description="q'=q−x^deg b, r'=r+b·x^deg b：系数恒等式原样成立，"
                        "但 deg r'=2deg b，DIV_IDENTITY 通过而 DIV_REMAINDER_BOUND 必须失败。",
        ),
        MutationSpec(
            mid="M1-DIV-identity-ok-bad-degree-boundary",
            bug_class="identity_holds_but_remainder_degree_wrong",
            title="恒等式成立但余式次数恰好等于除式次数（精确除法格的最小越界）",
            p=2, operation="divide", arguments=m1_args_exact,
            expected_codes=("DIV_REMAINDER_BOUND",),
            require_code_ok=("DIV_IDENTITY",),
            mutate=_m1_boundary_equal,
            description="真解 r=0；变异令 r'=b、q'=q−1，a=bq'+r' 仍成立，"
                        "deg r'=deg b 违反严格小于。",
        ),
        MutationSpec(
            mid="M2-GCD-divides-but-not-maximal-constant",
            bug_class="common_divisor_but_not_maximal",
            title="声明 gcd 降级为常数 1：整除成立但最大性失败（穷举枚举定位真 G）",
            p=3, operation="gcd", arguments=m2_args_gf3,
            expected_codes=("G_MAXIMAL_ENUM",),
            require_code_ok=("G_DIVIDES_A", "G_DIVIDES_B", "G_MONIC"),
            mutate=_m2_lazy_constant, maximality="enum",
            description="(a,b)=(G·x, G·(x+1))，真 gcd=G=[2,0,1]；声称 g=1 仍整除两者，"
                        "枚举全部首一公因式后 G_MAXIMAL_ENUM 必须给出 best=G 的次数证据。",
        ),
        MutationSpec(
            mid="M2-GCD-divides-but-not-maximal-proper-factor",
            bug_class="common_divisor_but_not_maximal",
            title="声明 gcd 换成真 gcd 的真因子 x+1",
            p=3, operation="gcd", arguments=m2_args_gf3,
            expected_codes=("G_MAXIMAL_ENUM", "G_BEZOUT"),
            require_code_ok=("G_DIVIDES_A", "G_DIVIDES_B", "G_MONIC"),
            mutate=_m2_proper_factor, maximality="enum",
            description="g'=x+1 是 a,b 的真公因式但 deg1 < 真 gcd deg2；"
                        "最大性枚举与贝祖核验同时定位问题。",
        ),
        MutationSpec(
            mid="M2-GCD-gf5-oracle-not-maximal",
            bug_class="common_divisor_but_not_maximal",
            title="GF(5) 大次数判据层：真因子冒充 gcd，独立递归欧几里得否决",
            p=5, operation="gcd", arguments={"a": list(a5), "b": list(b5)},
            expected_codes=("G_MAXIMAL_ORACLE",),
            require_code_ok=("G_DIVIDES_A", "G_DIVIDES_B", "G_MONIC"),
            mutate=_m2_oracle_proper_factor, maximality="oracle",
            description="GF(5) 无法穷举；独立递归欧几里得得到 G5=[2,3,1]，"
                        "与声称的 [1,1] 不同，G_MAXIMAL_ORACLE 给出系数级差异。",
        ),
        MutationSpec(
            mid="M3-POW-mid-prefix-corrupt-final-correct",
            bug_class="prefix_wrong_but_final_correct",
            title="中间前缀系数被篡改，顶层终值与末前缀保持正确",
            p=5, operation="power", arguments=m3_args,
            expected_codes=("P_PREFIX_CHAIN",),
            require_code_ok=("P_FINAL_LINK", "P_ORACLE_FINAL", "P_BITS"),
            mutate=_m3_mid_prefix, direct_prefix=False,
            description="篡改 steps[2]；P_PREFIX_CHAIN 在 step=2 报告转移断裂，"
                        "而终值链接、独立终值、位序列均仍通过——证明只有前缀链能抓此缺陷。",
        ),
        MutationSpec(
            mid="M3-POW-last-prefix-wrong-final-correct",
            bug_class="prefix_wrong_but_final_correct",
            title="最后前缀错误而 result.residue 正确（题述标准形态）",
            p=5, operation="power", arguments=m3_args,
            expected_codes=("P_FINAL_LINK", "P_PREFIX_CHAIN"),
            mutate=_m3_last_prefix_wrong,
            description="steps[-1] 被替换而顶层 residue 未动；P_FINAL_LINK 直接定位 "
                        "result.residue 与 steps[-1].residue 的不一致。",
        ),
        MutationSpec(
            mid="M3-POW-prefix-shortcut-to-final",
            bug_class="prefix_wrong_but_final_correct",
            title="早期前缀被写成正确终值（前缀短路缺陷）",
            p=5, operation="power", arguments=m3_args,
            expected_codes=("P_PREFIX_CHAIN",),
            mutate=_m3_shortcut,
            description="steps[1].residue=正确终值；局部同余链在 step=1 断裂并给出期望归约值。",
        ),
        MutationSpec(
            mid="M3-POW-bit-flip",
            bug_class="prefix_wrong_but_final_correct",
            title="前缀位标记翻转（证据位序列与指数脱节）",
            p=5, operation="power", arguments=m3_args,
            expected_codes=("P_BITS",),
            mutate=_m3_bit_flip,
            description="steps[2].bit 翻转；P_BITS 报告第一处位不一致下标，链核验同步失败。",
        ),
        MutationSpec(
            mid="M3-POW-final-corrupt-oracle-catches",
            bug_class="final_wrong_negative_control",
            title="对照：终值被篡改时独立 LSB 模幂必须捕获",
            p=5, operation="power", arguments=m3_args,
            expected_codes=("P_ORACLE_FINAL", "P_FINAL_LINK"),
            mutate=_m3_final_wrong,
            description="确保终值判据本身灵敏（不属于三类目标缺陷，但防止判据空转）。",
        ),
    ]


BUG_CLASSES: dict[str, str] = {
    "identity_holds_but_remainder_degree_wrong": "恒等式成立但余式次数错误",
    "common_divisor_but_not_maximal": "公因式能整除但并非最大",
    "prefix_wrong_but_final_correct": "幂前缀错误而最后结果碰巧正确",
    "final_wrong_negative_control": "终值错误（额外对照）",
}
