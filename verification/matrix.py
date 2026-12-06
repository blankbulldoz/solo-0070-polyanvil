"""覆盖矩阵与验证预算（构造依据全部可由本文件复核）。

覆盖边界一句话
--------------
* **证明级完整域**：GF(2) 次数 ≤ 5（64 个规范多项式）与 GF(3) 次数 ≤ 3
  （81 个）的全部多项式，以及 GF(3) 次数 ≤ 4（243 个）的全部多项式对，
  按操作组成完整笛卡尔矩阵逐格经真实服务入口执行并做关系判定；gcd 的最大性
  在小域层再用“全部首一公因式枚举”给出无遗漏证明；power 的小指数集对每条
  二进制前缀做重复乘直算。
* **边界变形覆盖**：GF(5) 上次数逼近服务输入硬上限 128 的受控构造案例 +
  固定种子伪随机案例。空间大小 5^129 ≈ 1.46e90，不可穷举；这些格子仍由
  同一套证明级关系判据逐产物判定，最大性另有独立递归欧几里得第二意见，但
  它们只覆盖“边界构造/变形关系”，不构成 GF(5) 全空间证明。
* **传输层**：真实 HTTP 服务上的分层抽样，验证路由/JSON/凭证端点携带同一
  判定；全量矩阵走的是 HTTP 路由共用的 ``polyanvil.service.engine.run``。

预算是**声明上限 + 实测记账**：runner 记录每 lane 实际耗时与用例数，报告中
对照 :data:`BUDGET`。矩阵规模由下面的公式直接算出，任何读者都可复算。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from . import indalgebra as ia

# 小域 power 层使用的指数集：覆盖 e=0 单位元、单前导 1、零位长串（2/8/16）、
# 全 1 位串（3/7/15/31）与小连续值；最大前缀 31，使重复乘直算成本可忽略。
E_CORE: tuple[int, ...] = (0, 1, 2, 3, 4, 7, 8, 15, 16, 31)
# --quick 冒烟档使用的指数子集
E_QUICK: tuple[int, ...] = (0, 1, 2, 3, 7, 8)

# 服务规格中的输入硬边界（polyanvil/algebra/poly.py: MAX_DEGREE=128，
# 系数数组长度至多 129）与指数上界（2**53-1）。
SERVICE_MAX_DEGREE = 128
SERVICE_MAX_EXPONENT = 2**53 - 1

BUDGET: dict[str, Any] = {
    "declared_total_seconds": 420,
    "declared_lane_seconds": {
        "exhaustive": 300,
        "boundary": 120,
        "mutations": 60,
        "http": 30,
    },
    # 全量档穷举格数由 exhaustive_lanes().case_count() 求和=229150（见 matrix 子命令）；
    # 上限取 260000，为同一矩阵的计数公式留出可复核余量。
    "max_exhaustive_cases": 260_000,
    "max_boundary_cases": 40,
    "max_http_calls": 60,
    "construction_basis": [
        "规范多项式与 F_p^(D+1) 系数向量双射，故 p^(D+1) 个多项式无遗漏",
        "首一多项式数量 sum_{k=0}^D p^k；公因式枚举覆盖全部首一相伴类",
        "GF(5) 边界案例次数按 因子次数和 构造，输入次数 <= 128，指数 <= 2^53-1",
        "随机案例使用固定 LCG 种子（见 boundary_cases），不依赖系统随机源",
    ],
}


@dataclass(frozen=True)
class ExhaustiveLane:
    lane_id: str
    p: int
    degree: int
    operation: str
    exponents: tuple[int, ...] | None = None
    maximality: str = "enum"
    direct_prefix: bool = False
    note: str = ""

    @property
    def poly_count(self) -> int:
        return self.p ** (self.degree + 1)

    def case_count(self) -> int:
        n = self.poly_count
        if self.operation in ("divide", "gcd"):
            return n * n
        if self.operation == "power":
            modulus_count = n - self.p  # 去掉零多项式与 p-1 个常数（deg<1）
            return n * modulus_count * len(self.exponents or ())
        raise KeyError(self.operation)


def exhaustive_lanes(quick: bool = False) -> list[ExhaustiveLane]:
    e = E_QUICK if quick else E_CORE
    if quick:
        return [
            ExhaustiveLane("gf2-d4-divide", 2, 4, "divide", note="quick 档完整对空间 16²"),
            ExhaustiveLane("gf2-d4-gcd", 2, 4, "gcd", maximality="enum", note="quick 档枚举最大性"),
            ExhaustiveLane("gf2-d4-power", 2, 4, "power", exponents=e, direct_prefix=True),
            ExhaustiveLane("gf3-d2-divide", 3, 2, "divide", note="quick 档完整对空间 27²"),
            ExhaustiveLane("gf3-d2-gcd", 3, 2, "gcd", maximality="enum"),
            ExhaustiveLane("gf3-d2-power", 3, 2, "power", exponents=e, direct_prefix=True),
        ]
    return [
        # GF(2) deg<=5：64 个多项式；非首一除式在 F2 不存在（首系数只能是 1），
        # 故非首一组合由 GF(3) 层与 GF(5) 边界层承担。
        ExhaustiveLane("gf2-d5-divide", 2, 5, "divide",
                       note="GF(2) 次数<=5 全多项式对（含 b=0 拒绝格）"),
        ExhaustiveLane("gf2-d5-gcd", 2, 5, "gcd", maximality="enum",
                       note="GF(2) 全对 + 首一公因式穷举最大性"),
        ExhaustiveLane("gf2-d5-power", 2, 5, "power", exponents=E_CORE, direct_prefix=True,
                       note="GF(2) (base,正次数模) 全对 × 10 个代表指数，逐前缀直算"),
        # GF(3) deg<=4：243 个多项式；首系数可取 2，非首一除式/模大面积出现。
        ExhaustiveLane("gf3-d4-divide", 3, 4, "divide",
                       note="GF(3) 次数<=4 全多项式对（含非首一 b 与 b=0 拒绝格）"),
        ExhaustiveLane("gf3-d4-gcd", 3, 4, "gcd", maximality="enum",
                       note="GF(3) 全对 + 121 个首一候选内穷举最大性"),
        # power 的多项式对空间在 GF(3) 取 deg<=3（81 个），把三重笛卡尔矩阵
        # 控制在预算内；deg<=4 的 pair 操作已由上面两条 lane 完整覆盖。
        ExhaustiveLane("gf3-d3-power", 3, 3, "power", exponents=E_CORE, direct_prefix=True,
                       note="GF(3) 次数<=3 的 (base,模) 全对 × 10 指数，含非首一模/可约模/零底"),
    ]


def total_exhaustive_cases(quick: bool = False) -> int:
    return sum(lane.case_count() for lane in exhaustive_lanes(quick))


# ---------------------------------------------------------------------------
# 组合类别标注（证明零输入 / 非首一除式 / 可约模确实进入矩阵并被判定）
# ---------------------------------------------------------------------------

def classify_divide(p: int, a: ia.Poly, b: ia.Poly) -> dict[str, bool]:
    return {
        "zero_input": not a or not b,
        "zero_divisor_rejected": not b,
        "nonmonic_divisor": bool(b) and b[-1] != 1,
        "reducible_divisor": bool(b) and ia.degree(b) >= 2 and is_reducible(p, b),
    }


def classify_gcd(p: int, a: ia.Poly, b: ia.Poly) -> dict[str, bool]:
    return {
        "zero_input": not a or not b,
        "both_zero": not a and not b,
        "nonmonic_operand": bool(a and a[-1] != 1) or bool(b and b[-1] != 1),
        "reducible_operand": (bool(a) and ia.degree(a) >= 2 and is_reducible(p, a))
        or (bool(b) and ia.degree(b) >= 2 and is_reducible(p, b)),
    }


def classify_power(p: int, base: ia.Poly, m: ia.Poly) -> dict[str, bool]:
    return {
        "zero_base": not base,
        "nonmonic_modulus": bool(m) and m[-1] != 1,
        "reducible_modulus": ia.degree(m) >= 2 and is_reducible(p, m),
        "base_shares_modulus_factor": bool(base) and ia.gcd_monic(p, base, m) != (1,),
    }


@lru_cache(maxsize=None)
def is_reducible(p: int, poly: ia.Poly) -> bool:
    """小次数域的可约性判定：存在次数更低的非平凡首一因子。

    结果按 ``(p, 规范多项式)`` 缓存：全矩阵中同一个多项式会作为不同
    输入对的分量被反复分类。
    """
    if ia.degree(poly) < 2:
        return False
    mp = ia.monic(p, poly)
    for d in ia.all_monic(p, ia.degree(mp) - 1):
        if ia.degree(d) < 1:
            continue  # 跳过首一常数 1
        if ia.divides(p, d, mp):
            return True
    return False


# ---------------------------------------------------------------------------
# GF(5) 近边界案例
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BoundaryCase:
    case_id: str
    operation: str
    p: int
    arguments: dict[str, Any]
    maximality: str = "oracle"
    direct_prefix: bool = False
    tags: tuple[str, ...] = ()
    construction: str = ""
    # 可选的构造期预期（仅作构造依据复核，不替代关系判据）
    expected_gcd: list[int] | None = None
    expected_quotient: list[int] | None = None
    expected_remainder: list[int] | None = None


def product_of_known_factors(p: int, target_degree: int, *,
                             linear_degree: int | None = None
                             ) -> tuple[ia.Poly, list[ia.Poly]]:
    """构造次数恰为 ``target_degree`` 的首一可约多项式及其因子表。

    默认全部用循环取根的线性因子（每个因子次数 1）；若指定
    ``linear_degree``（偶数），则该次数由线性因子贡献，其余次数用
    ``x^2 - r`` 二次因子（每个贡献 2 次）凑齐，要求余量为偶数。
    因子表随返回值落进案例 construction 证据，可逐因子复核乘积。
    """
    if linear_degree is None:
        linear_degree = target_degree
    if not 0 <= linear_degree <= target_degree or (target_degree - linear_degree) % 2:
        raise ValueError("线性部分次数必须在 [0,target] 且剩余次数为偶数")
    roots = [0, 1, 2, 3, 4]
    factors: list[ia.Poly] = []
    for i in range(linear_degree):
        factors.append(ia.sub(p, ia.monomial(p, 1, 1), (roots[i % len(roots)],)))
    quad_needed = (target_degree - linear_degree) // 2
    quad_roots = [1, 2, 3, 4]
    for i in range(quad_needed):
        r = quad_roots[i % len(quad_roots)]
        factors.append(ia.sub(p, ia.monomial(p, 1, 2), (r,)))
    poly = ia.product(p, factors)
    if ia.degree(poly) != target_degree:
        raise RuntimeError(f"因子积次数 {ia.degree(poly)} != 目标 {target_degree}")
    return poly, factors


def _gf5_shared_gcd_case(case_id: str, *, g_degree: int, a_degree: int,
                          b_degree: int, seed_a: int, seed_b: int,
                          lead_a: int = 1, lead_b: int = 1,
                          g_factors: list[ia.Poly] | None = None,
                          construction: str = "") -> BoundaryCase:
    p = 5
    if g_factors is None:
        # 由已知线性因子分组相乘构造 G，保证“可约且结构已知”，次数恰为 g_degree
        roots = [1, 2, 3, 4]
        factors: list[ia.Poly] = []
        remaining = g_degree
        group = 0
        while remaining > 0:
            f = ia.sub(p, ia.monomial(p, 1, 1), (roots[group % len(roots)],))
            take = min(remaining, 4)  # 每组 4 个相同线性因子（贡献 4 次）
            factors.extend([f] * take)
            remaining -= take
            group += 1
        g = ia.product(p, factors)
    else:
        g = ia.product(p, g_factors)
    # 用固定种子搜索与彼此互素的 A,B，并用独立欧几里得认证构造意图
    a = ia.lcg_poly(p, a_degree, seed_a, leading=lead_a)
    b = ia.lcg_poly(p, b_degree, seed_b, leading=lead_b)
    tries = 0
    while ia.gcd_monic(p, a, b) != (1,) and tries < 32:
        tries += 1
        a = ia.lcg_poly(p, a_degree, seed_a + tries * 7919, leading=lead_a)
        b = ia.lcg_poly(p, b_degree, seed_b + tries * 104729, leading=lead_b)
    aa = ia.mul(p, g, a)
    bb = ia.mul(p, g, b)
    tags = ["gf5", "degree-boundary", "constructed-shared-gcd"]
    if ia.degree(g) >= 2:
        tags.append("reducible-gcd")
    if lead_a != 1 or lead_b != 1:
        tags.append("nonmonic-input")
    return BoundaryCase(
        case_id=case_id, operation="gcd", p=p,
        arguments={"a": list(aa), "b": list(bb)},
        tags=tuple(tags),
        construction=construction or (
            f"G=已知因子乘积 deg={ia.degree(g)}；A deg={a_degree}(seed={seed_a})、"
            f"B deg={b_degree}(seed={seed_b}) 经独立 gcd 认证互素（确定性搜索 {tries} 次）；"
            f"a=G·A deg={ia.degree(aa)}<=128，b=G·B deg={ia.degree(bb)}<=128；"
            f"故 gcd(a,b)=首一 G"
        ),
        expected_gcd=list(g),
    )


def boundary_cases(quick: bool = False) -> list[BoundaryCase]:
    p = 5
    cases: list[BoundaryCase] = []

    # ---- divide：近 128 次边界 ----
    # D-B1 精确整除 + 非首一除式：b deg64 首系数 2，q deg64 首一，a=bq deg128
    b1 = ia.scale(p, ia.lcg_poly(p, 64, 101, leading=1), 2)  # 首系数 2 的非首一 b
    q1 = ia.lcg_poly(p, 64, 202, leading=1)
    a1 = ia.mul(p, b1, q1)
    cases.append(BoundaryCase(
        "GF5-DIV-exact-nonmonic-d128", "divide", p,
        {"a": list(a1), "b": list(b1)},
        tags=("gf5", "degree-boundary", "exact-division", "nonmonic-divisor"),
        construction=f"b=2·B0 deg={ia.degree(b1)}（B0 为 seed=101 固定多项式），"
                     f"q=Q(seed=202) deg={ia.degree(q1)}；a=b·q deg={ia.degree(a1)}=128；"
                     f"服务商必须等于构造 q、余式为零",
        expected_quotient=list(q1), expected_remainder=[],
    ))

    # D-B2 两个 128 次多项式、除式非首一：商为常数，余式 <=127
    a2 = ia.lcg_poly(p, 128, 303, leading=4)
    b2 = ia.lcg_poly(p, 128, 404, leading=2)
    cases.append(BoundaryCase(
        "GF5-DIV-pair-d128-nonmonic", "divide", p,
        {"a": list(a2), "b": list(b2)},
        tags=("gf5", "degree-boundary", "nonmonic-divisor", "random-seeded"),
        construction="a=LCG(seed=303, lead=4) deg128；b=LCG(seed=404, lead=2) deg128；"
                     "等次数相除商为单个域元素，余式次数 <=127",
    ))

    # D-B3 零被除数 + 128 次非首一除式
    b3 = ia.lcg_poly(p, 128, 505, leading=3)
    cases.append(BoundaryCase(
        "GF5-DIV-zero-a-d128-b", "divide", p,
        {"a": [], "b": list(b3)},
        tags=("gf5", "degree-boundary", "zero-input", "nonmonic-divisor"),
        construction="a=零多项式；b=LCG(seed=505, lead=3) deg128；契约要求 q=r=()",
        expected_quotient=[], expected_remainder=[],
    ))

    # D-B4 低次被除数 vs 128 次除式：余式就是 a 本身
    a4 = ia.lcg_poly(p, 3, 606, leading=1)
    b4 = ia.lcg_poly(p, 128, 707, leading=4)
    cases.append(BoundaryCase(
        "GF5-DIV-small-a-large-b", "divide", p,
        {"a": list(a4), "b": list(b4)},
        tags=("gf5", "degree-boundary", "degree-gap"),
        construction="a deg3（seed=606），b deg128（seed=707, lead=4）；deg a<deg b，q=()、r=a",
        expected_quotient=[], expected_remainder=list(a4),
    ))

    # D-B5 可约（已知因子乘积）非首一 128 次除式
    f5 = ia.linear_factors(p, [0, 1, 2, 3, 4], multiplicity=25)  # 5*25=125 次
    g5 = ia.product(p, f5)
    b5 = ia.scale(p, g5, 2)  # 非首一
    a5 = ia.lcg_poly(p, 128, 808, leading=1)
    cases.append(BoundaryCase(
        "GF5-DIV-reducible-nonmonic-b", "divide", p,
        {"a": list(a5), "b": list(b5)},
        tags=("gf5", "degree-boundary", "reducible-divisor", "nonmonic-divisor"),
        construction="b=2·∏_{r∈{0..4}}(x-r)^25，deg=125→规范后 deg125（长度126）；"
                     "另取 a=LCG(seed=808) deg128",
    ))

    # ---- gcd：近边界共享因子结构 ----
    cases.append(_gf5_shared_gcd_case(
        "GF5-GCD-shared-G-d64", g_degree=64, a_degree=64, b_degree=63,
        seed_a=11, seed_b=22,
        construction="主边界格：G 为 16 个已知线性因子乘积 deg64（可约、含重根结构）",
    ))
    cases.append(_gf5_shared_gcd_case(
        "GF5-GCD-nonmonic-inputs", g_degree=48, a_degree=70, b_degree=80,
        seed_a=33, seed_b=44, lead_a=2, lead_b=3,
        construction="输入 a,b 最高系数分别为 2,3（非首一），共享首一 G deg48；"
                     "服务必须先首一化并返回 G",
    ))
    cases.append(BoundaryCase(
        "GF5-GCD-zero-b-d128", "gcd", p,
        {"a": [], "b": list(ia.lcg_poly(p, 128, 909, leading=1))},
        tags=("gf5", "degree-boundary", "zero-input"),
        construction="a=0，b=LCG(seed=909) 首一 deg128（可约性不影响契约）；gcd(0,b)=monic(b)",
        expected_gcd=list(ia.lcg_poly(p, 128, 909, leading=1)),
    ))
    cases.append(BoundaryCase(
        "GF5-GCD-both-zero", "gcd", p, {"a": [], "b": []},
        maximality="none", tags=("gf5", "zero-input", "both-zero"),
        construction="两零输入契约格（GF2/GF3 穷举层已全覆盖，GF5 再钉一次）",
    ))
    cases.append(_gf5_shared_gcd_case(
        "GF5-GCD-random-d128-pair", g_degree=1, a_degree=127, b_degree=127,
        seed_a=55, seed_b=66, g_factors=[(1,)],
        construction="近满次数随机对：G=(1) 常数（构造器以首一常数为共享因子），"
                     "A/B 各 deg127 且经认证互素，a,b 均 deg127",
    ))

    # ---- power：近边界模次数与 53 位指数 ----
    # P-B1 最大指数 2^53-1（53 个 1）+ 128 次可约模
    m1, m1_factors = product_of_known_factors(p, 128, linear_degree=64)
    base1 = ia.lcg_poly(p, 120, 111, leading=1)
    e_max = SERVICE_MAX_EXPONENT
    cases.append(BoundaryCase(
        "GF5-POW-max-exp-reducible-m128", "power", p,
        {"base": list(base1), "modulus": list(m1), "exponent": e_max},
        tags=("gf5", "degree-boundary", "max-exponent", "reducible-modulus", "53-bits"),
        construction=f"m=64 个已知线性因子 + 32 个已知二次因子的乘积，deg=128"
                     f"（因子表由 product_of_known_factors 固定生成，可逐因子复核）；"
                     f"base=LCG(seed=111) deg120；e=2^53-1={e_max}（53 个二进制 1）；链长 53",
    ))

    # P-B2 e=2^52（1 后 52 个 0）+ 128 次非首一可约模
    m2 = ia.scale(p, m1, 2)  # 非首一，结构相同
    cases.append(BoundaryCase(
        "GF5-POW-powerof2-exp-nonmonic-m", "power", p,
        {"base": list(ia.lcg_poly(p, 96, 222, leading=1)), "modulus": list(m2),
         "exponent": 1 << 52},
        tags=("gf5", "degree-boundary", "power-of-two-exponent", "nonmonic-modulus",
              "reducible-modulus", "53-bits"),
        construction="m=2·M（M 同 P-B1 的 128 次已知因子积）首系数 2；e=2^52，"
                     "二进制为 1 后接 52 个 0，证据链含 52 次纯平方步",
    ))

    # P-B3 零底 + 大模 + e=0：单位元定义
    cases.append(BoundaryCase(
        "GF5-POW-zero-base-exp0-m128", "power", p,
        {"base": [], "modulus": list(m1), "exponent": 0},
        tags=("gf5", "degree-boundary", "zero-input", "zero-exponent", "reducible-modulus"),
        construction="base=0，e=0：规格规定指数零返回单位元余式 (1,)，轨迹为空",
    ))

    # P-B4 底与可约模共享因子（不要求互素）
    shared_f = ia.sub(p, ia.monomial(p, 1, 1), (1,))  # x-1
    m4 = ia.product(p, [shared_f] * 32 + ia.linear_factors(p, [2, 3, 4], multiplicity=32))
    # 32 + 96 = 128
    assert ia.degree(m4) == 128, ia.degree(m4)
    base4 = ia.product(p, [shared_f] * 3 + [ia.lcg_poly(p, 100, 333, leading=1)])
    cases.append(BoundaryCase(
        "GF5-POW-shared-factor-base", "power", p,
        {"base": list(base4), "modulus": list(m4), "exponent": 9876543210123},
        tags=("gf5", "degree-boundary", "reducible-modulus", "shared-factor", "large-exponent"),
        construction="m=(x-1)^32·∏_{r=2,3,4}(x-r)^32 deg128；base 含 (x-1)^3 与固定随机因子，"
                     "与模共享因子；e=9876543210123（<2^53-1，约 44 位）；"
                     "模幂不要求互素，同余链仍必须成立",
    ))

    # P-B5 官方样例同构格（小但作为 HTTP/服务锚点）
    cases.append(BoundaryCase(
        "GF5-POW-sample-anchor", "power", p,
        {"base": [0, 1], "modulus": [2, 0, 1], "exponent": 17},
        tags=("gf5", "sample-anchor", "irreducible-modulus"),
        construction="与 polyanvil/service/samples.py 的 power 样例一致：x^17 mod (x²+2)",
        expected_remainder=[0, 1],
    ))

    # P-B6 固定种子随机大次数模 + 随机指数
    m6 = ia.lcg_poly(p, 128, 444, leading=1)
    cases.append(BoundaryCase(
        "GF5-POW-random-m128-seeded", "power", p,
        {"base": list(ia.lcg_poly(p, 127, 555, leading=2)), "modulus": list(m6),
         "exponent": 412345678901234},
        tags=("gf5", "degree-boundary", "random-seeded", "large-exponent"),
        construction="m=LCG(seed=444) deg128 首一；base=LCG(seed=555, lead=2) deg127 非首一；"
                     "e=412345678901234（50 位）；固定种子可复现",
    ))

    if quick:
        keep = {"GF5-DIV-pair-d128-nonmonic", "GF5-GCD-shared-G-d64",
                "GF5-POW-sample-anchor", "GF5-POW-zero-base-exp0-m128"}
        cases = [c for c in cases if c.case_id in keep]
    return cases


def http_smoke_requests() -> list[dict[str, Any]]:
    """HTTP 传输层抽样：跨三个操作、跨域、含特殊输入。"""
    return [
        {"p": 2, "operation": "divide", "arguments": {"a": [1, 1, 1, 1], "b": [1, 1]}},
        {"p": 3, "operation": "divide", "arguments": {"a": [2, 0, 1, 1], "b": [1, 2]}},
        {"p": 5, "operation": "divide", "arguments": {"a": [1, 0, 3, 1], "b": [2, 2]}},
        {"p": 2, "operation": "gcd", "arguments": {"a": [], "b": []}},
        {"p": 3, "operation": "gcd", "arguments": {"a": [0, 1, 0, 1], "b": [1, 1, 0, 1, 1]}},
        {"p": 5, "operation": "gcd", "arguments": {"a": [2, 3, 1], "b": [3, 4, 1]}},
        {"p": 2, "operation": "power", "arguments": {"base": [], "modulus": [1, 1], "exponent": 0}},
        {"p": 3, "operation": "power", "arguments": {"base": [1, 1], "modulus": [2, 1], "exponent": 7}},
        {"p": 5, "operation": "power", "arguments": {"base": [0, 1], "modulus": [2, 0, 1], "exponent": 17}},
        {"p": 5, "operation": "divide", "arguments": {"a": [], "b": [2, 0, 1, 0, 1]}},
        {"p": 5, "operation": "gcd", "arguments": {"a": [1, 1], "b": [1, 2]}},
        {"p": 2, "operation": "power", "arguments": {"base": [1, 1, 1], "modulus": [1, 0, 1], "exponent": 15}},
    ]
