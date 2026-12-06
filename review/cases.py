"""两组、两个域下接近输入次数上限(<=128)的可执行样例。

所有输入都能通过 polyanvil.algebra.poly.parse 的 MAX_DEGREE=128 校验；
系数数组按低次到高次排列（公共格式）。
- A 组：输入仅含少数非零高次项（稀疏），经模归约后可能变稠密。
- B 组：稠密输入起步，重复余式（欧几里得链 / 幂链）逐步缩小。
"""


def _lcg(seed, p, n, a=1103515245, c=12345):
    out = []
    state = seed
    for _ in range(n):
        state = (a * state + c) % (2 ** 31)
        out.append(1 + state % (p - 1))  # 1..p-1，保证非零 => 真正稠密
    return out


def euclid_chain_pair(p, k=63, seed=20261206):
    """逆向构造可复现的长欧几里得链稠密输入（仅用 polyanvil 自身原语）。

    k 个首一 degree-2 商 + 1 个线性收尾商；从常数余数逆向递推 r_{i-1}=q_i*r_i+r_{i+1}。
    正向带余除法恰好产生 k+1 步、余式次数每次降 1（最后到 -1），输入最高次 2k+1=127。
    返回 (a 数组, b 数组, 期望步数)。
    """
    from polyanvil.algebra.field import Field
    from polyanvil.algebra.poly import trim
    from polyanvil.algebra.multiply import multiply
    from polyanvil.algebra.add import combine
    field = Field(p)
    rng = _lcg(seed, p, 512)
    idx = 0
    quotients = []
    for _ in range(k):
        coeff = [rng[(idx + j) % len(rng)] for j in range(2)] + [1]
        idx += 2
        quotients.append(trim(coeff))
    quotients.append(trim([rng[idx % len(rng)], 1]))  # 线性收尾商
    r_next, r_after = (1,), ()                        # r_n=常数 1, r_{n+1}=0
    for q in reversed(quotients):
        r_prev = combine(field, multiply(field, q, r_next), r_after)
        r_after, r_next = r_next, r_prev
    return list(r_next), list(r_after), k + 1


def sparse_high(terms, degree_hi):
    """以 [(指数, 系数), ...] 生成低次到高次数组，最高次为 degree_hi。"""
    arr = [0] * (degree_hi + 1)
    for power, coeff in terms:
        arr[power] = coeff
    return arr


def build():
    cases = {}

    # ============ A 组：稀疏高次输入，模归约后趋向稠密 ============

    # --- GF(5) ---
    # 乘积：a=3x^128+x^127 (2 项), b=4x^128+x^96 (2 项)；
    # 原始积 4 项、次数 256；模 m=x^63+4x+4（GF5 下 x^63 ≡ x+1）逐块归约后稠密化。
    m5 = [4, 4, 0] + [0] * 60 + [1]          # len=64, degree=63: x^63+4x+4（GF5 下 x^63 ≡ x+1）
    cases['A_mult_gf5'] = {
        'p': 5, 'operation': 'arithmetic',
        'arguments': {
            'a': sparse_high([(127, 1), (128, 3)], 128),
            'b': sparse_high([(96, 1), (128, 4)], 128),
        },
    }
    cases['A_div_gf5'] = {
        'p': 5, 'operation': 'divide',
        'arguments': {
            'a': sparse_high([(0, 2), (64, 3), (128, 1)], 128),  # 3 项稀疏被除式
            'b': m5,
        },
    }
    # 幂：底 2x^128+x^64+1（3 项），模 x^64+4x+4；指数 40 位全 1 => 每比特 2 次环乘
    cases['A_power_gf5'] = {
        'p': 5, 'operation': 'power',
        'arguments': {
            'base': sparse_high([(0, 1), (64, 1), (128, 2)], 128),
            'modulus': m5,
            'exponent': (1 << 40) - 1,
        },
    }

    # --- GF(101) ---
    m101 = [7, 11, 0] + [0] * 92 + [1]       # len=96, degree=95: x^95+11x+7
    cases['A_mult_gf101'] = {
        'p': 101, 'operation': 'arithmetic',
        'arguments': {
            'a': sparse_high([(64, 17), (128, 97)], 128),
            'b': sparse_high([(32, 53), (128, 61)], 128),
        },
    }
    cases['A_div_gf101'] = {
        'p': 101, 'operation': 'divide',
        'arguments': {
            'a': sparse_high([(0, 23), (95, 41), (128, 83)], 128),
            'b': m101,
        },
    }
    cases['A_power_gf101'] = {
        'p': 101, 'operation': 'power',
        'arguments': {
            'base': sparse_high([(0, 5), (47, 29), (128, 73)], 128),
            'modulus': m101,
            'exponent': (1 << 37) - 1,
        },
    }

    # ============ B 组：稠密输入起步，重复余式逐步缩小 ============

    # --- GF(5)：稠密长欧几里得链（逆向构造，64 步余式逐次降 1），输入最高次 127 ---
    g5_a, g5_b, g5_chain_len = euclid_chain_pair(5)
    cases['B_gcd_gf5'] = {
        'p': 5, 'operation': 'gcd',
        'arguments': {'a': g5_a, 'b': g5_b}, 'expected_chain_len': g5_chain_len,
    }
    # 稠密被除式（复用长链 a，127 次、密度 0.84）除稠密除式（96 次）
    cases['B_div_gf5'] = {
        'p': 5, 'operation': 'divide',
        'arguments': {'a': g5_a, 'b': _lcg(seed=7, p=5, n=97)},
    }
    # 稠密底（96 次非零）在 64 次模内的幂链，余式长度被模锁住，靠抵消/随机化降非零
    dense_base5 = _lcg(seed=123, p=5, n=64) + [0] * 32 + [1]
    cases['B_power_gf5'] = {
        'p': 5, 'operation': 'power',
        'arguments': {'base': dense_base5, 'modulus': m5, 'exponent': (1 << 36) - 1},
    }

    # --- GF(101)：同构 64 步稠密长链，密度接近 1.0 ---
    g101_a, g101_b, g101_chain_len = euclid_chain_pair(101)
    cases['B_gcd_gf101'] = {
        'p': 101, 'operation': 'gcd',
        'arguments': {'a': g101_a, 'b': g101_b}, 'expected_chain_len': g101_chain_len,
    }
    cases['B_div_gf101'] = {
        'p': 101, 'operation': 'divide',
        'arguments': {'a': g101_a, 'b': _lcg(seed=31, p=101, n=97)},
    }
    dense_base101 = _lcg(seed=555, p=101, n=94) + [0]
    cases['B_power_gf101'] = {
        'p': 101, 'operation': 'power',
        'arguments': {'base': dense_base101, 'modulus': m101, 'exponent': (1 << 33) - 1},
    }
    return cases


if __name__ == '__main__':
    import json
    for name, case in build().items():
        args = case['arguments']
        lens = {k: (len(v) if isinstance(v, list) and v and isinstance(v[0], int) else
                    {kk: len(vv) for kk, vv in v.items()} if k == 'constraints' else
                    len(v)) for k, v in args.items()}
        print(name, 'p=', case['p'], 'lens=', lens)
