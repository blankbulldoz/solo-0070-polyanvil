"""三类产物的独立关系判据与失败定位。

每个约束有稳定编号（报告、变异预期、``locate`` 子命令都引用它）：

带余除法 ``divide``
-------------------
- ``DIV_SHAPE``            产物字段与系数数组形状
- ``DIV_CANONICAL``        商/余系数已归约、已删尾零
- ``DIV_IDENTITY``         逐系数核验 ``b*q + r == a``（声明的恒等式）
- ``DIV_REMAINDER_BOUND``  独立核验 ``deg r < deg b``（严格次数界）
- ``DIV_REPORTED_FLAGS``   服务自报 identity/remainder_bound 与独立判定一致
- ``DIV_TRACE_SIGNATURE``  步骤 (offset,factor) 与商的非零系数位置一一对应
- ``DIV_TRACE_DEGREE``     步骤 remaining_degree 与独立消项轨迹一致

扩展公因式 ``gcd``
-----------------
- ``G_SHAPE`` / ``G_CANONICAL``
- ``G_ZERO_PAIR_CONTRACT`` 两零输入必须返回零 g/u/v 与空轨迹
- ``G_MONIC``              非零 gcd 必须首一
- ``G_DIVIDES_A`` / ``G_DIVIDES_B``  关系化整除判定
- ``G_BEZOUT``             逐系数核验 ``u*a + v*b == g``
- ``G_REPORTED_FLAGS``     服务自报 combination/divides 与独立判定一致
- ``G_TRACE_CHAIN``        欧几里得历史每一步满足 ``left = q*right + r``
- ``G_TRACE_FINAL``        轨迹末端非零余式的首一化等于声明 gcd
- ``G_MAXIMAL_ENUM``       穷举全部首一公因式，声明 g 次数最大且覆盖全部公因式
- ``G_MAXIMAL_ORACLE``     GF(5) 大次数层：独立递归欧几里得第二意见

余式幂 ``power``
----------------
- ``P_SHAPE`` / ``P_CANONICAL``
- ``P_MODULUS_DEGREE``     模必须正次数
- ``P_RESIDUE_BOUND``      最终余式与每个前缀余式都满足次数 < 模次数
- ``P_BITS``               步骤位序列与指数二进制展开逐位一致
- ``P_PREFIX_CHAIN``       每个前缀满足局部同余
                           ``R_k ≡ R_{k-1}^2 · base^{bit_k} (mod m)``
- ``P_FINAL_LINK``         最终 residue 与最后一条前缀一致；e=0 时为空轨迹+单位元
- ``P_ORACLE_FINAL``       独立 LSB 模幂复算最终余式
- ``P_DIRECT_PREFIX``      小指数层：逐前缀用重复乘直接算 ``base^prefix mod m``

判据强度说明：``DIV_IDENTITY``+``DIV_REMAINDER_BOUND``、
``G_DIVIDES_*``+``G_MONIC``+``G_BEZOUT``、``P_PREFIX_CHAIN``+
``P_FINAL_LINK`` 都是对声明代数关系的直接核验，对任意次数域都构成
证明级判据；枚举类判据只在有限覆盖域内给出“无遗漏候选”的构造性证明。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from . import indalgebra as ia

# ---------------------------------------------------------------------------
# 约束目录：编号 -> (中文名, 代数含义, 失败时定位到哪里)
# ---------------------------------------------------------------------------

CONSTRAINT_CATALOG: dict[str, dict[str, str]] = {
    "DIV_SHAPE": {"title": "除法产物结构", "meaning": "quotient/remainder/steps 字段存在且类型正确", "locate": "result.quotient / result.remainder / result.steps"},
    "DIV_CANONICAL": {"title": "除法结果规范形", "meaning": "系数在 [0,p) 且最高非零项之后无尾部零", "locate": "result.quotient[], result.remainder[]"},
    "DIV_IDENTITY": {"title": "带余除法恒等式", "meaning": "逐系数成立 a = b·q + r（独立卷积核验，不重算除法）", "locate": "系数下标 i：(b·q+r)[i] 与 a[i] 的第一处不一致"},
    "DIV_REMAINDER_BOUND": {"title": "余式次数严格界", "meaning": "deg r < deg b；恒等式成立但余式未归约时在此暴露", "locate": "remainder_degree 与 divisor_degree"},
    "DIV_REPORTED_FLAGS": {"title": "服务自报布尔与独立判定一致", "meaning": "result.identity / result.remainder_bound 不得谎报", "locate": "result.identity / result.remainder_bound"},
    "DIV_TRACE_SIGNATURE": {"title": "除法步骤与商系数对应", "meaning": "每个消项步骤的 offset/factor 等于商在该位置的非零系数，顺序递减", "locate": "result.steps[k] vs result.quotient[offset]"},
    "DIV_TRACE_DEGREE": {"title": "除法步骤余次轨迹", "meaning": "每步 remaining_degree 与独立消项轨迹逐点一致且严格下降", "locate": "result.steps[k].remaining_degree"},
    "G_SHAPE": {"title": "公因式产物结构", "meaning": "gcd/u/v/steps 字段齐全", "locate": "result.gcd / result.u / result.v / result.steps"},
    "G_CANONICAL": {"title": "公因式结果规范形", "meaning": "g/u/v 系数归约且修剪", "locate": "result.gcd[] / result.u[] / result.v[]"},
    "G_ZERO_PAIR_CONTRACT": {"title": "两零输入契约", "meaning": "a=b=0 时 gcd/u/v 均为零、轨迹为空", "locate": "result.gcd / result.u / result.v"},
    "G_MONIC": {"title": "首一最大公因式", "meaning": "非零 gcd 最高系数必须为 1", "locate": "result.gcd[-1]"},
    "G_DIVIDES_A": {"title": "gcd 整除 a", "meaning": "a mod g = 0（自检除法余式为空）", "locate": "g 除 a 的关系核验"},
    "G_DIVIDES_B": {"title": "gcd 整除 b", "meaning": "b mod g = 0", "locate": "g 除 b 的关系核验"},
    "G_BEZOUT": {"title": "贝祖线性组合", "meaning": "逐系数成立 u·a + v·b = g；该恒等式本身即蕴含 g 是最大公因式", "locate": "系数下标 i：(u·a+v·b)[i] 与 g[i] 第一处不一致"},
    "G_REPORTED_FLAGS": {"title": "公因式自报布尔与独立判定一致", "meaning": "result.combination / result.divides 必须与独立关系判定一致（被篡改产物上这些标志不会自动更新）", "locate": "result.combination / result.divides"},
    "G_TRACE_CHAIN": {"title": "欧几里得轨迹链", "meaning": "历史第 k 条满足 left_k = q_k·right_k + r_k，且次数界成立", "locate": "result.steps[k] 对应的链上左右多项式"},
    "G_TRACE_FINAL": {"title": "欧几里得轨迹终点", "meaning": "链末端非零余式首一化后等于声明 gcd", "locate": "result.steps 最后一条的 remainder/quotient"},
    "G_MAXIMAL_ENUM": {"title": "穷举最大性", "meaning": "枚举域内全部首一公因式，声明 g 次数最大且每个公因式整除 g", "locate": "枚举找到的更高次公因式 best 及其次数"},
    "G_MAXIMAL_ORACLE": {"title": "独立欧几里得最大性", "meaning": "GF(5) 大次数层：递归独立欧几里得得到的首一 gcd 与声明一致", "locate": "oracle_gcd 与 result.gcd 的系数差异"},
    "P_SHAPE": {"title": "模幂产物结构", "meaning": "residue/steps 字段齐全且每条前缀含 bit/residue", "locate": "result.residue / result.steps[k]"},
    "P_CANONICAL": {"title": "模幂结果规范形", "meaning": "最终与每条前缀余式系数归约、修剪", "locate": "result.residue[] / result.steps[k].residue[]"},
    "P_MODULUS_DEGREE": {"title": "模正次数", "meaning": "模多项式次数至少 1（常数模在服务入口即拒绝）", "locate": "arguments.modulus"},
    "P_RESIDUE_BOUND": {"title": "余式环次数界", "meaning": "最终与每条前缀余式 deg < deg m", "locate": "越界的 steps[k].residue 或 result.residue"},
    "P_BITS": {"title": "前缀位序列对齐指数", "meaning": "steps[k].bit 与 exponent 二进制展开第 k 位逐位一致", "locate": "result.steps[k].bit 与 exponent 对应位"},
    "P_PREFIX_CHAIN": {"title": "二进制前缀同余链", "meaning": "R_k ≡ R_{k-1}²·base^{bit_k} (mod m)，R_{-1}=1；任一中间前缀被篡改即在此定位到首个断裂步", "locate": "step k 的转移：期望规范余式 vs 声明 residue"},
    "P_FINAL_LINK": {"title": "最终结果与末前缀链接", "meaning": "e>0 时 result.residue == steps[-1].residue；e=0 时 steps 为空且 residue=1", "locate": "result.residue 与 result.steps[-1].residue"},
    "P_ORACLE_FINAL": {"title": "独立模幂终值", "meaning": "独立 LSB 模幂对 base^e mod m 的复算与最终 residue 一致", "locate": "oracle_residue 与 result.residue"},
    "P_DIRECT_PREFIX": {"title": "逐前缀直接乘核验", "meaning": "小指数层用重复乘直接计算每个前缀幂，与 steps[k].residue 完全相等", "locate": "step k 前缀值 prefix 对应的直接计算余式"},
    "CONSTRUCT_EXPECTED_QUOTIENT": {"title": "构造依据：预期商", "meaning": "边界案例由已知 b·q=a 构造，服务商必须等于构造商（构造可复核性旁证）", "locate": "case.expected_quotient vs result.quotient"},
    "CONSTRUCT_EXPECTED_REMAINDER": {"title": "构造依据：预期余式", "meaning": "边界案例构造时已知余式（如精确整除的零余式），服务余式必须一致", "locate": "case.expected_remainder vs result.remainder"},
    "CONSTRUCT_EXPECTED_GCD": {"title": "构造依据：预期公因式", "meaning": "边界案例由 G·A、G·B 构造且 A,B 互素认证，服务 gcd 必须等于 G", "locate": "case.expected_gcd vs result.gcd"},
}


@dataclass
class Finding:
    code: str
    ok: bool
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "ok": self.ok, "message": self.message, "evidence": self.evidence}


@dataclass
class Report:
    operation: str
    p: int
    arguments: dict[str, Any]
    ok: bool = True
    findings: list[Finding] = field(default_factory=list)

    def add(self, code: str, ok: bool, message: str, **evidence: Any) -> Finding:
        f = Finding(code, ok, message, evidence)
        self.findings.append(f)
        if not ok:
            self.ok = False
        return f

    def failures(self) -> list[Finding]:
        return [f for f in self.findings if not f.ok]

    def codes(self, *, ok: bool | None = None) -> list[str]:
        return [f.code for f in self.findings if ok is None or f.ok == ok]

    def to_dict(self) -> dict[str, Any]:
        return {
            "operation": self.operation,
            "p": self.p,
            "arguments": self.arguments,
            "ok": self.ok,
            "failure_count": len(self.failures()),
            "findings": [f.to_dict() for f in self.findings],
        }


def _first_coeff_mismatch(p: int, expected: ia.Poly, actual: ia.Poly) -> dict[str, Any]:
    """返回第一处系数不一致的定位证据（含两侧完整规范数组便于证据落盘）。"""
    e, a = ia.as_poly(p, expected), ia.as_poly(p, actual)
    for i in range(max(len(e), len(a))):
        ev = e[i] if i < len(e) else 0
        av = a[i] if i < len(a) else 0
        if ev != av:
            return {"index": i, "expected_coeff": ev, "actual_coeff": av,
                    "expected": list(e), "actual": list(a)}
    return {"expected": list(e), "actual": list(a)}


# ---------------------------------------------------------------------------
# divide 判据
# ---------------------------------------------------------------------------

def validate_division(p: int, arguments: dict[str, Any], result: dict[str, Any],
                      *, replay_trace: bool = True) -> Report:
    rep = Report("divide", p, dict(arguments))
    required = ("quotient", "remainder", "steps")
    if not isinstance(result, dict) or any(k not in result for k in required):
        rep.add("DIV_SHAPE", False, "division 结果缺少 quotient/remainder/steps",
                got=sorted(result) if isinstance(result, dict) else type(result).__name__)
        return rep
    try:
        a = ia.as_poly(p, arguments.get("a"))
        b = ia.as_poly(p, arguments.get("b"))
        q = ia.as_poly(p, result["quotient"])
        r = ia.as_poly(p, result["remainder"])
    except (ValueError, TypeError) as exc:
        rep.add("DIV_SHAPE", False, f"系数数组无法规范化：{exc}")
        return rep

    rep.add("DIV_SHAPE", True, "产物字段齐全且系数可规范化")
    if not b:
        rep.add("DIV_REMAINDER_BOUND", False, "除式为零多项式：成功产物不应出现（服务应返回 422）")
        return rep

    # 规范形检查（服务输出本应已规范；这里独立复验）
    def canonical_ok(poly: ia.Poly, raw: Any) -> bool:
        return list(poly) == [int(c) % p for c in raw] and not (poly and poly[-1] == 0)

    q_raw, r_raw = result["quotient"], result["remainder"]
    if isinstance(q_raw, list) and isinstance(r_raw, list) and canonical_ok(q, q_raw) and canonical_ok(r, r_raw):
        rep.add("DIV_CANONICAL", True, "商与余式系数均在域内且无尾部零")
    else:
        rep.add("DIV_CANONICAL", False, "商/余式不是规范系数数组",
                quotient_raw=q_raw, remainder_raw=r_raw,
                quotient_canonical=list(q), remainder_canonical=list(r))

    # 1) 恒等式：直接核验声明关系，绝不从 a,b 重算 q
    bq = ia.mul(p, b, q)
    reconstructed = ia.add(p, bq, r)
    identity_holds = (reconstructed == a)
    mismatch = _first_coeff_mismatch(p, a, reconstructed)
    if identity_holds:
        rep.add("DIV_IDENTITY", True, "逐系数核验 a = b·q + r 成立",
                coefficient_count=max(len(a), len(reconstructed)))
    else:
        rep.add("DIV_IDENTITY", False, "恒等式不成立：b·q+r 与 a 在某系数处不一致", **mismatch)

    # 2) 次数界：专门捕获“恒等式成立但余式次数错误”
    db, dr = ia.degree(b), ia.degree(r)
    bound_holds = dr < db
    if bound_holds:
        rep.add("DIV_REMAINDER_BOUND", True, f"余式次数 {dr} < 除式次数 {db}（零余式记 -1）",
                remainder_degree=dr, divisor_degree=db)
    else:
        rep.add("DIV_REMAINDER_BOUND", False,
                f"余式次数错误：deg r={dr} 不小于 deg b={db}，余式未真正归约",
                remainder_degree=dr, divisor_degree=db, remainder=list(r), quotient=list(q))

    # 3) 服务自报标志必须与独立判定一致（变异/篡改产物上的旧标志会在这里露馅）
    flags_consistent = (result.get("identity") is identity_holds
                        and result.get("remainder_bound") is bound_holds)
    if flags_consistent:
        rep.add("DIV_REPORTED_FLAGS", True, "服务自报 identity/remainder_bound 与独立判定一致")
    else:
        rep.add("DIV_REPORTED_FLAGS", False, "服务自报布尔标志与独立关系判定不一致（标志可能来自旧结果或谎报）",
                reported_identity=result.get("identity"),
                reported_remainder_bound=result.get("remainder_bound"),
                independent_identity=identity_holds, independent_remainder_bound=bound_holds)

    # 4) 步骤证据与商系数签名对应
    steps = result.get("steps")
    if isinstance(steps, list) and all(isinstance(s, dict) for s in steps):
        sig = [(i, q[i]) for i in range(len(q) - 1, -1, -1) if q[i] != 0]
        claimed_sig = [(int(s["power_offset"]), int(s["factor"])) for s in steps]
        if sig == claimed_sig:
            rep.add("DIV_TRACE_SIGNATURE", True,
                    f"{len(steps)} 个消项步骤的 offset/factor 与商的非零系数降序位置完全对应",
                    step_count=len(steps))
        else:
            first = next((k for k in range(max(len(sig), len(claimed_sig)))
                          if (sig[k] if k < len(sig) else None) !=
                          (claimed_sig[k] if k < len(claimed_sig) else None)), None)
            rep.add("DIV_TRACE_SIGNATURE", False,
                    "步骤签名与商系数不对应（证据轨迹可能被篡改或与结果脱节）",
                    first_mismatch_step=first,
                    expected_signature=sig[:12], claimed_signature=claimed_sig[:12],
                    signature_lengths=[len(sig), len(claimed_sig)])
        # 5) 余次轨迹独立重放（证据谱系交叉检查；主判据仍是上面的关系核验）
        if replay_trace:
            try:
                _, _, oracle_steps = ia.divmod_checked(p, a, b, trace=True)
                oracle_deg = [s.remaining_degree for s in oracle_steps]
                claimed_deg = [int(s["remaining_degree"]) for s in steps]
                if oracle_deg == claimed_deg:
                    rep.add("DIV_TRACE_DEGREE", True,
                            "每步 remaining_degree 与独立消项轨迹逐点一致",
                            remaining_degrees=claimed_deg)
                else:
                    rep.add("DIV_TRACE_DEGREE", False,
                            "步骤剩余次数轨迹与独立消项不一致",
                            expected_remaining_degrees=oracle_deg,
                            claimed_remaining_degrees=claimed_deg)
            except ia.OracleInconsistency as exc:
                rep.add("DIV_TRACE_DEGREE", False, f"独立轨迹自检失败：{exc}")
    else:
        rep.add("DIV_TRACE_SIGNATURE", False, "steps 不是步骤对象数组", steps_type=type(steps).__name__)
    return rep


# ---------------------------------------------------------------------------
# gcd 判据
# ---------------------------------------------------------------------------

def validate_gcd(p: int, arguments: dict[str, Any], result: dict[str, Any],
                 *, maximality: str = "enum") -> Report:
    """``maximality``: ``"enum"`` 穷举首一公因式；``"oracle"`` 独立欧几里得；
    ``"none"`` 只做关系判据（贝祖恒等式本身已蕴含最大性）。"""
    rep = Report("gcd", p, dict(arguments))
    required = ("gcd", "u", "v", "steps")
    if not isinstance(result, dict) or any(k not in result for k in required):
        rep.add("G_SHAPE", False, "gcd 结果缺少 gcd/u/v/steps",
                got=sorted(result) if isinstance(result, dict) else type(result).__name__)
        return rep
    try:
        a = ia.as_poly(p, arguments.get("a"))
        b = ia.as_poly(p, arguments.get("b"))
        g = ia.as_poly(p, result["gcd"])
        u = ia.as_poly(p, result["u"])
        v = ia.as_poly(p, result["v"])
    except (ValueError, TypeError) as exc:
        rep.add("G_SHAPE", False, f"系数数组无法规范化：{exc}")
        return rep
    rep.add("G_SHAPE", True, "产物字段齐全且系数可规范化")

    raw_ok = all(isinstance(result[k], list) for k in ("gcd", "u", "v"))
    if raw_ok:
        canon = all(
            list(ia.as_poly(p, result[k])) == [int(c) % p for c in result[k]]
            and not ia.as_poly(p, result[k])[-1:] == (0,)
            for k in ("gcd", "u", "v")
        )
        rep.add("G_CANONICAL", canon,
                "g/u/v 系数规范" if canon else "g/u/v 存在未归约或尾部零",
                gcd=list(g), u=list(u), v=list(v))
    else:
        rep.add("G_CANONICAL", False, "g/u/v 不是系数数组")

    # 两零输入的契约
    if not a and not b:
        contract = (not g and not u and not v and result.get("steps") == [])
        rep.add("G_ZERO_PAIR_CONTRACT", contract,
                "两零输入返回零 gcd/u/v 且无轨迹" if contract
                else "两零输入契约被破坏（规格要求 gcd=u=v=0）",
                gcd=list(g), u=list(u), v=list(v), steps=result.get("steps"))
        # 仍做形状与轨迹检查的最小部分
        return rep

    # 非零 gcd 必须首一
    if not g:
        rep.add("G_MONIC", False, "存在非零输入但声明 gcd 为零多项式")
    elif g[-1] == 1:
        rep.add("G_MONIC", True, f"声明 gcd 首一（deg={ia.degree(g)}）", gcd=list(g), degree=ia.degree(g))
    else:
        rep.add("G_MONIC", False, f"声明 gcd 非首一：最高系数 {g[-1]}（应为 1）",
                gcd=list(g), leading=g[-1])

    # 整除性（关系化自检除法）
    divides_verdict = True
    for name, x, code in (("a", a, "G_DIVIDES_A"), ("b", b, "G_DIVIDES_B")):
        if not g:
            rep.add(code, False, f"声明 gcd 为零，无法判定整除 {name}")
            divides_verdict = False
            continue
        try:
            qx, rx = ia.divmod_checked(p, x, g)
            if not rx:
                rep.add(code, True, f"g | {name}（自检除法余式为零，商={list(qx)}）")
            else:
                divides_verdict = False
                rep.add(code, False, f"g 不能整除 {name}：余式 {list(rx)}",
                        remainder=list(rx), gcd=list(g), input=list(x))
        except ia.OracleInconsistency as exc:
            divides_verdict = False
            rep.add(code, False, f"整除判定预言机自检失败：{exc}")

    # 贝祖恒等式：独立逐系数核验
    lhs = ia.add(p, ia.mul(p, a, u), ia.mul(p, b, v))
    mm = _first_coeff_mismatch(p, g, lhs)
    if lhs == g:
        rep.add("G_BEZOUT", True, "逐系数核验 u·a + v·b == g 成立（该关系本身证明 g 是最大公因式）",
                coefficient_count=max(len(g), len(lhs)))
    else:
        rep.add("G_BEZOUT", False, "贝祖恒等式不成立：u·a+v·b 与声明 gcd 不一致", **mm)

    # 服务自报标志只作一致性旁证：变异产物上它们仍保留旧值，恰好说明不能信标志
    bezout_verdict = (lhs == g)
    flags_consistent = (
        result.get("combination") is bezout_verdict
        and result.get("divides") is divides_verdict
    )
    rep.add("G_REPORTED_FLAGS", flags_consistent,
            "服务自报 combination/divides 与独立关系判定一致" if flags_consistent
            else "服务自报 combination/divides 与独立判定不符（标志可能来自旧结果）",
            reported_combination=result.get("combination"),
            reported_divides=result.get("divides"),
            independent_bezout=bezout_verdict, independent_divides=divides_verdict)

    # 欧几里得轨迹链核验
    steps = result.get("steps")
    if isinstance(steps, list):
        cur_l, cur_r = a, b
        chain_ok = True
        chain_evidence: dict[str, Any] = {"entries": len(steps)}
        for k, entry in enumerate(steps):
            if not isinstance(entry, dict) or "quotient" not in entry or "remainder" not in entry:
                rep.add("G_TRACE_CHAIN", False, f"第 {k + 1} 条（下标 {k}）轨迹结构非法")
                chain_ok = False
                break
            try:
                qk = ia.as_poly(p, entry["quotient"])
                rk = ia.as_poly(p, entry["remainder"])
            except ValueError as exc:
                rep.add("G_TRACE_CHAIN", False, f"第 {k + 1} 条（下标 {k}）轨迹系数非法：{exc}")
                chain_ok = False
                break
            if not cur_r:
                rep.add("G_TRACE_CHAIN", False, f"第 {k + 1} 条（下标 {k}）轨迹的当前除式已为零，链顺序错误", step=k)
                chain_ok = False
                break
            rebuilt = ia.add(p, ia.mul(p, cur_r, qk), rk)
            if rebuilt != cur_l or ia.degree(rk) >= ia.degree(cur_r):
                mm2 = _first_coeff_mismatch(p, cur_l, rebuilt)
                rep.add("G_TRACE_CHAIN", False,
                        f"第 {k + 1} 条（下标 {k}）欧几里得关系不成立或余式越界：left != q·right+r",
                        step=k, left=list(cur_l), right=list(cur_r),
                        quotient=list(qk), remainder=list(rk), **mm2)
                chain_ok = False
                break
            # 内层消项步骤签名与该条商对应
            inner = entry.get("steps")
            if isinstance(inner, list):
                sig = [(i, qk[i]) for i in range(len(qk) - 1, -1, -1) if qk[i] != 0]
                csig = [(int(s["power_offset"]), int(s["factor"])) for s in inner]
                if sig != csig:
                    rep.add("G_TRACE_CHAIN", False,
                            f"第 {k + 1} 条（下标 {k}）轨迹的内层消项签名与其 quotient 不对应", step=k,
                            expected=sig[:10], claimed=csig[:10])
                    chain_ok = False
                    break
            cur_l, cur_r = cur_r, rk
        if chain_ok:
            rep.add("G_TRACE_CHAIN", True,
                    f"{len(steps)} 条欧几里得历史全部满足 left=q·right+r 且余式界成立")
            # 链终点：cur_l 是最后一个非零余式（gcd 的非首一相伴），cur_r 应为零
            if not cur_r and ia.monic(p, cur_l) == g:
                rep.add("G_TRACE_FINAL", True,
                        "轨迹末端非零余式首一化后等于声明 gcd",
                        terminal_remainder=list(cur_l))
            else:
                rep.add("G_TRACE_FINAL", False,
                        "轨迹终点与声明 gcd 不衔接",
                        terminal_left=list(cur_l), terminal_right=list(cur_r), claimed_gcd=list(g),
                        monic_terminal=list(ia.monic(p, cur_l)))
    else:
        rep.add("G_TRACE_CHAIN", False, "steps 不是轨迹数组", steps_type=type(steps).__name__)

    # 独立最大性判据
    if maximality == "enum":
        try:
            commons = ia.monic_common_divisors(p, a, b)
            best = max(commons, key=ia.degree) if commons else (1,)
            higher = [d for d in commons if ia.degree(d) > ia.degree(g)]
            #  gcd 的刻画性质：每个枚举到的首一公因式 d 都必须整除声明 g
            #  （注意 divides(p, divisor, dividend) 的参数顺序）
            not_covered = [d for d in commons if g and not ia.divides(p, d, g)]
            ok_max = bool(g) and not higher and not not_covered and ia.degree(g) == ia.degree(best)
            rep.add("G_MAXIMAL_ENUM", ok_max,
                    f"穷举 {len(commons)} 个首一公因式：声明 gcd 次数 {ia.degree(g)}，"
                    f"枚举最大次数 {ia.degree(best)}",
                    common_divisor_count=len(commons),
                    claimed_gcd=list(g), claimed_degree=ia.degree(g),
                    best_gcd=list(best), best_degree=ia.degree(best),
                    higher_common_divisors=[list(d) for d in higher[:8]],
                    common_divisors_not_dividing_claimed=[list(d) for d in not_covered[:8]])
        except ia.OracleInconsistency as exc:
            rep.add("G_MAXIMAL_ENUM", False, f"穷举最大性判定预言机自检失败：{exc}")
    elif maximality == "oracle":
        g_indep = ia.gcd_monic(p, a, b)
        if g_indep == g:
            rep.add("G_MAXIMAL_ORACLE", True,
                    f"独立递归欧几里得给出相同首一 gcd（deg={ia.degree(g_indep)}）",
                    oracle_gcd=list(g_indep))
        else:
            mm = _first_coeff_mismatch(p, g_indep, g)
            rep.add("G_MAXIMAL_ORACLE", False,
                    "独立欧几里得第二意见与声明 gcd 不同：声明值不是最大公因式",
                    oracle_gcd=list(g_indep), claimed_gcd=list(g), **mm)
    return rep


# ---------------------------------------------------------------------------
# power 判据
# ---------------------------------------------------------------------------

def _bits_of(exponent: int) -> list[int]:
    if exponent == 0:
        return []
    return [int(ch) for ch in bin(exponent)[2:]]


def validate_power(p: int, arguments: dict[str, Any], result: dict[str, Any],
                  *, direct_prefix: bool = False) -> Report:
    rep = Report("power", p, dict(arguments))
    required = ("residue", "steps")
    if not isinstance(result, dict) or any(k not in result for k in required):
        rep.add("P_SHAPE", False, "power 结果缺少 residue/steps",
                got=sorted(result) if isinstance(result, dict) else type(result).__name__)
        return rep
    try:
        base = ia.as_poly(p, arguments.get("base"))
        m = ia.as_poly(p, arguments.get("modulus"))
        exponent = arguments.get("exponent")
        if type(exponent) is not int:
            raise ValueError("exponent 必须是整数")
        residue = ia.as_poly(p, result["residue"])
        steps = result["steps"]
    except (ValueError, TypeError) as exc:
        rep.add("P_SHAPE", False, f"参数/结果无法规范化：{exc}")
        return rep
    rep.add("P_SHAPE", True, "产物字段齐全且参数可规范化")

    if ia.degree(m) < 1:
        rep.add("P_MODULUS_DEGREE", False, "余式幂的模必须是正次数多项式（常数模应被服务拒绝）",
                modulus=list(m))
        return rep
    rep.add("P_MODULUS_DEGREE", True, f"模次数 {ia.degree(m)}（正次数）", modulus=list(m))

    # 规范形与次数界：最终余式 + 每条前缀
    bound_bad: list[dict[str, Any]] = []
    canon_bad: list[dict[str, Any]] = []
    if not (isinstance(result["residue"], list) and
            list(residue) == [int(c) % p for c in result["residue"]]):
        canon_bad.append({"path": "result.residue", "raw": result["residue"]})
    if ia.degree(residue) >= ia.degree(m):
        bound_bad.append({"path": "result.residue", "degree": ia.degree(residue),
                          "residue": list(residue)})
    if isinstance(steps, list):
        for k, s in enumerate(steps):
            if not isinstance(s, dict) or "residue" not in s:
                canon_bad.append({"path": f"result.steps[{k}]", "raw": s})
                continue
            try:
                rk = ia.as_poly(p, s["residue"])
            except ValueError:
                canon_bad.append({"path": f"result.steps[{k}].residue", "raw": s.get("residue")})
                continue
            raw = s["residue"]
            if isinstance(raw, list) and list(rk) == [int(c) % p for c in raw]:
                pass
            else:
                canon_bad.append({"path": f"result.steps[{k}].residue", "raw": raw})
            if ia.degree(rk) >= ia.degree(m):
                bound_bad.append({"path": f"result.steps[{k}].residue", "degree": ia.degree(rk),
                                  "residue": list(rk)})
    rep.add("P_CANONICAL", not canon_bad,
            "最终与全部前缀余式系数均规范" if not canon_bad else "存在未归约/非法前缀余式",
            bad=canon_bad[:10])
    rep.add("P_RESIDUE_BOUND", not bound_bad,
            "最终与全部前缀余式次数均严格小于模次数" if not bound_bad
            else f"{len(bound_bad)} 个余式违反次数界",
            modulus_degree=ia.degree(m), violations=bound_bad[:10])

    expected_bits = _bits_of(exponent)
    claimed_bits = [s.get("bit") for s in steps] if isinstance(steps, list) else None
    if claimed_bits == expected_bits:
        rep.add("P_BITS", True, f"步骤位序列与 exponent={exponent} 的二进制展开一致（{len(expected_bits)} 位）",
                exponent=exponent, bits=expected_bits)
    else:
        first = next((k for k in range(max(len(expected_bits), len(claimed_bits or [])))
                      if (expected_bits[k] if k < len(expected_bits) else None) !=
                      ((claimed_bits or [])[k] if k < len(claimed_bits or []) else None)), None)
        rep.add("P_BITS", False, "前缀位序列与指数二进制展开不一致",
                exponent=exponent, expected_bits=expected_bits, claimed_bits=claimed_bits,
                first_mismatch_step=first)

    # 前缀同余链（使用证据自报的 bit，先证明轨迹内部代数连贯；P_BITS 再绑定指数）
    if isinstance(steps, list):
        prev: ia.Poly = (1,)
        chain_failed_at: int | None = None
        for k, s in enumerate(steps):
            if not isinstance(s, dict):
                break
            bit = s.get("bit")
            try:
                rk = ia.as_poly(p, s["residue"])
            except ValueError:
                chain_failed_at = k
                rep.add("P_PREFIX_CHAIN", False, f"第 {k} 步余式无法规范化", step=k)
                break
            if bit not in (0, 1):
                rep.add("P_PREFIX_CHAIN", False, f"第 {k} 步 bit 非法：{bit!r}", step=k, bit=bit)
                chain_failed_at = k
                break
            t = ia.mul(p, prev, prev)
            if bit == 1:
                t = ia.mul(p, t, base)
            try:
                # 一次自检除法同时给出 T 的规范余式 red_t 与商 qt；
                # 其自检关系 T = m·qt + red_t 使 red_t==rk 等价于
                # T ≡ rk (mod m)，且 congruence_quotient 就是 qt。
                qt, red_t = ia.divmod_checked(p, t, m)
            except ia.OracleInconsistency as exc:
                rep.add("P_PREFIX_CHAIN", False, f"第 {k} 步转移核验预言机自检失败：{exc}", step=k)
                chain_failed_at = k
                break
            if red_t == rk:
                prev = rk
                continue
            rep.add("P_PREFIX_CHAIN", False,
                    f"第 {k + 1} 条前缀（steps 下标 {k}）转移断裂：R_{k} 不满足 "
                    f"R_k ≡ R_{{k-1}}²·base^{bit} (mod m)（首个断裂步即篡改/错误位置）",
                    step=k, bit=bit,
                    predecessor=list(prev), base=list(base), modulus=list(m),
                    transition_product=list(t), claimed_residue=list(rk),
                    expected_reduction=list(red_t), congruence_quotient=list(qt)[:16])
            chain_failed_at = k
            break
        if chain_failed_at is None:
            rep.add("P_PREFIX_CHAIN", True,
                    f"{len(steps)} 个前缀全部满足局部同余链（R_-1=1，逐步平方/乘底并归约）",
                    step_count=len(steps))

    # 最终结果与末前缀链接（专门捕获“前缀错、终值对”）
    if exponent == 0:
        link_ok = isinstance(steps, list) and steps == [] and residue == (1,)
        rep.add("P_FINAL_LINK", link_ok,
                "e=0：轨迹为空且 residue 为单位元 (1)" if link_ok
                else "e=0 契约错误：应为空轨迹 + 单位元余式",
                residue=list(residue), steps=steps)
    else:
        last_r = None
        if isinstance(steps, list) and steps and isinstance(steps[-1], dict):
            try:
                last_r = ia.as_poly(p, steps[-1].get("residue"))
            except ValueError:
                last_r = None
        if last_r is not None and last_r == residue:
            rep.add("P_FINAL_LINK", True, "result.residue 与最后一条前缀余式完全链接")
        else:
            rep.add("P_FINAL_LINK", False,
                    "最终 residue 与最后一条前缀不一致：前缀证据错误而顶层终值可能独立正确",
                    final_residue=list(residue),
                    last_prefix_residue=list(last_r) if last_r is not None else None,
                    last_step=steps[-1] if isinstance(steps, list) and steps else None)

    # 独立终值预言机（LSB 路径，与 MSB 前缀证据不同代码路径）
    try:
        oracle_r = ia.pow_mod_lsb(p, base, exponent, m)
        if oracle_r == residue:
            rep.add("P_ORACLE_FINAL", True, "独立 LSB 模幂复算终值一致", oracle_residue=list(oracle_r))
        else:
            mm = _first_coeff_mismatch(p, oracle_r, residue)
            rep.add("P_ORACLE_FINAL", False, "独立模幂终值与声明 residue 不一致",
                    oracle_residue=list(oracle_r), claimed_residue=list(residue), **mm)
    except (ValueError, ia.OracleInconsistency) as exc:
        rep.add("P_ORACLE_FINAL", False, f"独立模幂失败：{exc}")

    # 小指数层：逐前缀重复乘直接核验（第三套风格，证明级逐前缀相等）
    if direct_prefix and exponent >= 0:
        try:
            naive = ia.naive_prefix_residues(p, base, exponent, m)
            claimed_prefixes = [ia.as_poly(p, s["residue"]) for s in steps] if isinstance(steps, list) else []
            bad_k = None
            for k, (exp_r, got_r) in enumerate(zip(naive, claimed_prefixes)):
                if exp_r != got_r:
                    bad_k = k
                    break
            if len(naive) != len(claimed_prefixes):
                rep.add("P_DIRECT_PREFIX", False, "直接前缀计算条数与证据条数不同",
                        expected_count=len(naive), claimed_count=len(claimed_prefixes))
            elif bad_k is None:
                rep.add("P_DIRECT_PREFIX", True,
                        f"{len(naive)} 个前缀均经重复乘直接计算逐一枚举核验")
            else:
                rep.add("P_DIRECT_PREFIX", False,
                        f"第 {bad_k} 个前缀的重复乘直接值与证据不符",
                        step=bad_k, expected=list(naive[bad_k]),
                        claimed=list(claimed_prefixes[bad_k]))
        except (ValueError, ia.OracleInconsistency) as exc:
            rep.add("P_DIRECT_PREFIX", False, f"直接前缀核验失败：{exc}")
    return rep


VALIDATORS: dict[str, Callable[..., Report]] = {
    "divide": validate_division,
    "gcd": validate_gcd,
    "power": validate_power,
}


def validate_receipt(receipt: dict[str, Any], *, gcd_maximality: str = "enum",
                     power_direct_prefix: bool = False,
                     replay_trace: bool = True) -> Report:
    """从密封凭证中取规范请求与结果做独立判定。"""
    request = receipt["request"]
    op = request["operation"]
    p = int(request["p"])
    args = request["arguments"]
    result = receipt["result"]
    if op == "gcd":
        return validate_gcd(p, args, result, maximality=gcd_maximality)
    if op == "power":
        return validate_power(p, args, result, direct_prefix=power_direct_prefix)
    if op == "divide":
        return validate_division(p, args, result, replay_trace=replay_trace)
    raise KeyError(f"本套件只验证 divide/gcd/power，收到 {op}")
