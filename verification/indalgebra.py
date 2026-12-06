"""验证方独立的 GF(p)[x] 代数核心与预言机。

设计原则
--------
1. 判据的主体是**声明关系的直接系数核验**（``a == b*q + r``、
   ``u*a + v*b == g``、``R_k ≡ R_{k-1}^2·base^bit (mod m)``），而不是
   重新执行被测的带余除法/扩展欧几里得/模幂然后比对结果。
2. 仅在需要“判定某候选 d 是否整除”或“给出独立第二意见”时使用本模块自带的
   除法/欧几里得/模幂；这些例程的每个输出都经过关系自检
   （``b*q + r == a`` 且 ``deg r < deg b``），自检失败抛
   :class:`OracleInconsistency`，绝不静默返回。
3. 只用 Python 标准库；多项式统一为低次到高次的规范元组，空元组表示零多项式，
   ``deg(()) == -1``，与服务表示约定一致但代码独立书写。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

Poly = tuple[int, ...]


class OracleInconsistency(RuntimeError):
    """独立预言机的输出未能通过它自己的关系自检。"""


# ---------------------------------------------------------------------------
# 规范形与基础运算（独立实现，卷积风格与服务端不同：显式逐系数累加）
# ---------------------------------------------------------------------------

def trim(values: Iterable[int]) -> Poly:
    out = list(values)
    while out and out[-1] == 0:
        out.pop()
    return tuple(out)


def as_poly(p: int, value: object) -> Poly:
    """把 JSON/列表/元组系数归约到 ``[0,p)`` 并删去尾部零。"""
    if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple)):
        raise ValueError(f"多项式系数必须是数组，得到 {type(value).__name__}")
    return trim(int(c) % p for c in value)


def degree(poly: Poly) -> int:
    return len(poly) - 1


def monomial(p: int, coefficient: int, power: int) -> Poly:
    if power < 0:
        raise ValueError("幂次不能为负")
    c = coefficient % p
    if c == 0:
        return ()
    return (0,) * power + (c,)


def add(p: int, a: Poly, b: Poly) -> Poly:
    size = max(len(a), len(b))
    return trim(
        ((a[i] if i < len(a) else 0) + (b[i] if i < len(b) else 0)) % p
        for i in range(size)
    )


def sub(p: int, a: Poly, b: Poly) -> Poly:
    size = max(len(a), len(b))
    return trim(
        ((a[i] if i < len(a) else 0) - (b[i] if i < len(b) else 0)) % p
        for i in range(size)
    )


def scale(p: int, a: Poly, coefficient: int) -> Poly:
    c = coefficient % p
    if not a or c == 0:
        return ()
    return trim((x * c) % p for x in a)


def mul(p: int, a: Poly, b: Poly) -> Poly:
    """朴素卷积；每个系数位置独立累加并即时取模。"""
    if not a or not b:
        return ()
    out = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x == 0:
            continue
        for j, y in enumerate(b):
            if y:
                out[i + j] = (out[i + j] + x * y) % p
    return trim(out)


def monic(p: int, a: Poly) -> Poly:
    """返回首一相伴多项式；零多项式仍为 ``()``。"""
    if not a:
        return ()
    inv = pow(a[-1], -1, p)
    return scale(p, a, inv)


def coeff_eq(p: int, a: Poly, b: Poly) -> bool:
    return as_poly(p, a) == as_poly(p, b)


# ---------------------------------------------------------------------------
# 自检的带余除法（仅作预言机/整除判定；判据不依赖它复现服务算法）
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DivTraceStep:
    power_offset: int
    factor: int
    remaining_degree: int


def divmod_checked(p: int, a: Sequence[int], b: Sequence[int],
                   trace: bool = False):
    """独立带余除法，返回 ``(q, r)`` 或 ``(q, r, trace)``。

    返回前强制核验声明关系与余式次数界；这使所有后续整除判定都有可复核的
    关系支撑。
    """
    aa = as_poly(p, a)
    bb = as_poly(p, b)
    if not bb:
        raise ValueError("除式不能为零多项式")
    if degree(aa) < degree(bb):
        q: Poly = ()
        r = aa
        steps: list[DivTraceStep] = []
    else:
        rem = list(aa)
        qlen = len(aa) - len(bb) + 1
        qcoeff = [0] * qlen
        inv_lead = pow(bb[-1], -1, p)
        steps = []
        while len(rem) >= len(bb):
            offset = len(rem) - len(bb)
            factor = (rem[-1] * inv_lead) % p
            qcoeff[offset] = factor
            for j, bj in enumerate(bb):
                rem[j + offset] = (rem[j + offset] - factor * bj) % p
            rem = list(trim(rem))
            steps.append(DivTraceStep(offset, factor, len(rem) - 1))
        q = trim(qcoeff)
        r = tuple(rem)

    # —— 关系自检：判据层面的同一等式在此为预言机背书 ——
    if add(p, mul(p, bb, q), r) != aa:
        raise OracleInconsistency(
            f"独立除法关系不成立 p={p}: b*q+r={add(p, mul(p, bb, q), r)} "
            f"!= a={aa}"
        )
    if degree(r) >= degree(bb):
        raise OracleInconsistency(
            f"独立除法余式越界 p={p}: deg r={degree(r)} >= deg b={degree(bb)}"
        )
    if trace:
        return q, r, steps
    return q, r


def remainder(p: int, a: Sequence[int], m: Sequence[int]) -> Poly:
    return divmod_checked(p, a, m)[1]


def divides(p: int, d: Sequence[int], a: Sequence[int]) -> bool:
    """``d | a`` 的关系化判定：自检除法余式为零。"""
    if not as_poly(p, d):
        raise ValueError("整除判定的除子不能为零")
    return not divmod_checked(p, a, d)[1]


# ---------------------------------------------------------------------------
# 独立欧几里得（递归书写，与服务的迭代扩展欧几里得代码路径不同）
# ---------------------------------------------------------------------------

def gcd_monic(p: int, a: Sequence[int], b: Sequence[int]) -> Poly:
    """返回首一最大公因式；``gcd(0,0) = ()``。"""
    aa = as_poly(p, a)
    bb = as_poly(p, b)
    if not bb:
        return monic(p, aa)
    _, r = divmod_checked(p, aa, bb)
    return gcd_monic(p, bb, r)


def extended_oracle(p: int, a: Sequence[int], b: Sequence[int]):
    """递归扩展欧几里得，返回 ``(g_monic, u, v)`` 满足 ``u*a+v*b=g``。

    与服务返回的见证系数不必相同（贝祖系数不唯一），只用于独立第二意见。
    """
    aa = as_poly(p, a)
    bb = as_poly(p, b)
    if not bb:
        if not aa:
            return (), (), ()
        g = monic(p, aa)
        inv = pow(aa[-1], -1, p)
        return g, scale(p, (1,), inv), ()
    q, r = divmod_checked(p, aa, bb)
    g, u1, v1 = extended_oracle(p, bb, r)
    # aa = q*bb + r  =>  r = aa - q*bb
    u = v1
    v = sub(p, u1, mul(p, q, v1))
    # 递归得到的 g 已首一（基例首一化，递归中 g 不变）；核验关系
    if add(p, mul(p, aa, u), mul(p, bb, v)) != g:
        raise OracleInconsistency("独立扩展欧几里得贝祖关系自检失败")
    return g, u, v


# ---------------------------------------------------------------------------
# 独立模幂：LSB 二进制循环（服务端证据驱动的是 MSB 前缀循环）
# ---------------------------------------------------------------------------

def reduce_mod(p: int, x: Sequence[int], m: Sequence[int]) -> Poly:
    return remainder(p, x, m)


def pow_mod_lsb(p: int, base: Sequence[int], exponent: int,
                modulus: Sequence[int]) -> Poly:
    """独立的 LSB 平方-乘模幂，返回规范余式。``e=0`` 返回单位元余式。"""
    if exponent < 0:
        raise ValueError("指数不能为负")
    m = as_poly(p, modulus)
    if degree(m) < 1:
        raise ValueError("模多项式次数必须为正")
    result = reduce_mod(p, (1,), m)
    cur = reduce_mod(p, as_poly(p, base), m)
    e = exponent
    while e:
        if e & 1:
            result = reduce_mod(p, mul(p, result, cur), m)
        cur = reduce_mod(p, mul(p, cur, cur), m)
        e >>= 1
    return result


def naive_prefix_residues(p: int, base: Sequence[int], exponent: int,
                          modulus: Sequence[int]) -> list[Poly]:
    """对每个 MSB 二进制前缀，用最直白的重复乘计算 ``base^prefix mod m``。

    仅用于小指数穷举层（前缀值很小），作为逐前缀的第三套计算风格证据。
    """
    if exponent == 0:
        return []
    bits = [int(ch) for ch in bin(exponent)[2:]]
    b = as_poly(p, base)
    m = as_poly(p, modulus)
    prefix = 0
    out: list[Poly] = []
    for bit in bits:
        prefix = prefix * 2 + bit
        r: Poly = (1,)
        for _ in range(prefix):
            r = reduce_mod(p, mul(p, r, b), m)
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# 有限空间枚举（完整覆盖域的构造基础）
# ---------------------------------------------------------------------------

def all_polys(p: int, max_degree: int) -> list[Poly]:
    """所有次数 ``<= max_degree`` 的规范多项式，恰好 ``p^(D+1)`` 个。

    枚举方式是遍历 ``F_p^(D+1)`` 系数向量再规范修剪；向量与规范多项式之间
    通过“尾部补零”双射，因此无遗漏、无重复。
    """
    count = p ** (max_degree + 1)
    out: list[Poly] = []
    for code in range(count):
        coeffs = []
        x = code
        for _ in range(max_degree + 1):
            coeffs.append(x % p)
            x //= p
        out.append(trim(coeffs))
    return out


def all_monic(p: int, max_degree: int) -> list[Poly]:
    """所有次数 ``0..D`` 的首一多项式，数量 ``sum_{k=0}^D p^k``。"""
    out: list[Poly] = [(1,)]  # 首一常数 1
    for k in range(1, max_degree + 1):
        for code in range(p ** k):
            low = [0] * k
            x = code
            for i in range(k):
                low[i] = x % p
                x //= p
            out.append(tuple(low) + (1,))
    return out


def monic_common_divisors(p: int, a: Poly, b: Poly) -> list[Poly]:
    """枚举 a,b 的全部首一公因式（穷举证明用）。

    非零多项式的任意公因式都有唯一首一相伴元，而整除性在非零数乘下不变，
    所以枚举首一候选即覆盖全部公因式类。候选次数上界为
    ``min(deg a, deg b)``；零输入一侧按 ``deg(())=-1`` 特殊处理。
    """
    da, db = degree(a), degree(b)
    if da < 0 and db < 0:
        # (0,0)：每个非零多项式都整除 0，不存在有限次数上界，
        # 该情形由服务契约（两零返回零）单独判定，不做枚举。
        return []
    bound = min(da if da >= 0 else db, db if db >= 0 else da)
    result = []
    for d in all_monic(p, bound):
        if divides(p, d, a) and divides(p, d, b):
            result.append(d)
    return result


# ---------------------------------------------------------------------------
# 边界案例构造工具（GF(5) 近 128 次边界的可控代数结构）
# ---------------------------------------------------------------------------

def lcg_poly(p: int, degree: int, seed: int, *, leading: int | None = 1,
             salt: int = 0) -> Poly:
    """确定性线性同余生成的规范多项式（可复现，无随机源依赖）。

    ``leading=None`` 时最高系数也由伪随机决定（必非零）；否则强制为指定
    非零首系数（用于构造非首一除式）。
    """
    state = (seed * 6364136223846793005 + 1442695040888963407 + salt) & ((1 << 64) - 1)

    def nxt() -> int:
        nonlocal state
        state = (state * 6364136223846793005 + 1442695040888963407) & ((1 << 64) - 1)
        return (state >> 33) % p

    coeffs = [nxt() for _ in range(degree)]
    if degree >= 0:
        coeffs.append(leading if leading is not None and leading % p != 0 else nxt() % (p - 1) + 1)
    return trim(coeffs)


def product(p: int, factors: Sequence[Poly]) -> Poly:
    out: Poly = (1,)
    for f in factors:
        out = mul(p, out, as_poly(p, f))
    return out


def linear_factors(p: int, roots: Sequence[int], multiplicity: int = 1) -> list[Poly]:
    """生成 ``∏ (x - root)`` 形式的因子列表（每个线性因子重复 multiplicity 次）。"""
    factors: list[Poly] = []
    for root in roots:
        f = monomial(p, 1, 1)  # x
        f = sub(p, f, (root % p,))  # x - root
        factors.extend([f] * multiplicity)
    return factors
