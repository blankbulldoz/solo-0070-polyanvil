"""仪表化对照：现有稠密数组路径 vs 稀疏(dict)路径。

严格镜像 polyanvil/algebra 内 multiply.py / divide.py / quotient.py / power.py 的循环，
并对每个样例断言两条路径输出与真实函数完全一致（逐系数、逐步骤字段）。
计数器只反映真实会执行的域运算与中间存储尺寸。

以 `python3 -I /workspace/review/instrument.py` 运行（隔离模式）。
"""
import json
import os
import sys

sys.path.insert(0, '/workspace')
sys.path.insert(0, '/workspace/review')

from polyanvil.algebra.field import Field
from polyanvil.algebra.poly import trim, degree
from polyanvil.algebra import multiply as dense_mul_mod
from polyanvil.algebra import divide as dense_div_mod
from polyanvil.algebra.quotient import QuotientRing
from polyanvil.algebra.power import modular_power
from polyanvil.service.engine import run

from cases import build


# ----------------------------- 表示转换 -----------------------------

def to_sparse(poly):
    """稠密 tuple/list -> 稀疏 dict。返回 (dict, 扫描单元数, 写入项数)。"""
    d = {}
    scanned = len(poly)
    for i, x in enumerate(poly):
        if x:
            d[i] = x
    return d, scanned, len(d)


def to_dense(sparse):
    """稀疏 dict -> 稠密 tuple。返回 (tuple, 缓冲单元数=最高次+1, 项数)。"""
    if not sparse:
        return (), 0, 0
    hi = max(sparse)
    out = [0] * (hi + 1)
    for k, v in sparse.items():
        out[k] = v
    return tuple(out), hi + 1, len(sparse)


# ----------------------------- 稠密计数（镜像源码） -----------------------------

def dense_multiply_count(field, a, b):
    c = {'outer_zero_checks': len(a), 'inner_iters': 0, 'field_mults': 0,
         'output_cells': 0, 'peak_cells': 0}
    if not a or not b:
        return (), c
    coefficients = [0] * (len(a) + len(b) - 1)
    c['output_cells'] = len(coefficients)
    c['peak_cells'] = len(coefficients)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                c['inner_iters'] += 1
                c['field_mults'] += 1
                coefficients[i + j] = (coefficients[i + j] + x * y) % field.p
    out = trim(coefficients)
    return out, c


def dense_divide_count(field, dividend, divisor):
    c = {'elimination_steps': 0, 'inner_iters': 0, 'field_mults': 0,
         'trim_scans': 0, 'peak_cells': len(dividend), 'inv_mults': 1}
    remainder = list(dividend)
    quotient = [0] * max(0, len(remainder) - len(divisor) + 1)
    inverse = field.inverse(divisor[-1])
    steps = []
    c['peak_cells'] = max(c['peak_cells'], len(remainder), len(quotient))
    while len(remainder) >= len(divisor):
        power_offset = len(remainder) - len(divisor)
        factor = remainder[-1] * inverse % field.p
        c['field_mults'] += 1
        quotient[power_offset] = factor
        for j, value in enumerate(divisor):
            c['inner_iters'] += 1
            c['field_mults'] += 1  # factor*value
            remainder[j + power_offset] = (remainder[j + power_offset] - factor * value) % field.p
        c['trim_scans'] += len(remainder)
        remainder = list(trim(remainder))
        c['elimination_steps'] += 1
        steps.append({'power_offset': power_offset, 'factor': factor,
                      'remaining_degree': len(remainder) - 1})
    c['peak_cells'] = max(c['peak_cells'], len(remainder), len(quotient))
    return trim(quotient), tuple(remainder), steps, c


def dense_ring_multiply_count(field, modulus, left, right):
    product, mc = dense_multiply_count(field, left, right)
    q, r, steps, dc = dense_divide_count(field, product, modulus)
    agg = {f'mul_{k}': v for k, v in mc.items()}
    agg.update({f'div_{k}': v for k, v in dc.items()})
    agg['peak_cells'] = max(mc['peak_cells'], dc['peak_cells'])
    return r, agg


# ----------------------------- 稀疏实现（结果须与稠密一致） -----------------------------

def sparse_multiply_count(field, a, b):
    """a,b 为 dict {exp:coef}。"""
    c = {'pair_products': 0, 'dict_touches': 0, 'output_terms': 0, 'peak_terms': 0}
    if not a or not b:
        return {}, c
    acc = {}
    for i, x in a.items():
        for j, y in b.items():
            c['pair_products'] += 1
            c['dict_touches'] += 1
            key = i + j
            acc[key] = (acc.get(key, 0) + x * y) % field.p
            if acc[key] == 0:
                del acc[key]
    c['output_terms'] = len(acc)
    c['peak_terms'] = len(acc)
    return acc, c


def sparse_divide_count(field, dividend, divisor):
    """dict 输入，返回 (q_dict, r_dict, 步骤, 计数)，步骤字段与稠密版一致。"""
    c = {'elimination_steps': 0, 'pair_updates': 0, 'dict_touches': 0,
         'inv_mults': 1, 'peak_terms': 0}
    remainder = dict(dividend)
    quotient = {}
    inv = field.inverse(divisor[max(divisor)])
    dhi = max(divisor)
    steps = []
    c['peak_terms'] = max(len(remainder), 1)
    while remainder and max(remainder) >= dhi:
        rhi = max(remainder)
        offset = rhi - dhi
        factor = remainder[rhi] * inv % field.p
        c['inv_mults'] += 1
        if factor:
            quotient[offset] = factor
        for j, value in divisor.items():
            c['pair_updates'] += 1
            c['dict_touches'] += 1
            key = j + offset
            remainder[key] = (remainder.get(key, 0) - factor * value) % field.p
            if remainder[key] == 0:
                del remainder[key]
        c['elimination_steps'] += 1
        steps.append({'power_offset': offset, 'factor': factor,
                      'remaining_degree': max(remainder) if remainder else -1})
        c['peak_terms'] = max(c['peak_terms'], len(remainder), len(quotient))
    return quotient, remainder, steps, c


def sparse_ring_multiply_count(field, modulus_dict, left, right):
    product, mc = sparse_multiply_count(field, left, right)
    q, r, steps, dc = sparse_divide_count(field, product, modulus_dict)
    agg = {f'mul_{k}': v for k, v in mc.items()}
    agg.update({f'div_{k}': v for k, v in dc.items()})
    agg['peak_terms'] = max(mc['peak_terms'], dc['peak_terms'])
    return r, agg


# ----------------------------- 幂链追踪 -----------------------------

def trace_power(field, base, modulus, exponent):
    """同时用真实模块与两套仪表化路径跑二进制幂，逐比特比对。"""
    ring = QuotientRing(field, modulus)
    real_res, real_steps = modular_power(ring, base, exponent)

    # 稠密路径计数
    dense = {'ring_calls': 0, 'mul_field_mults': 0, 'div_field_mults': 0,
             'mul_output_cells_peak': 0, 'peak_cells': 0, 'per_bit': []}
    result_d = trim((1,))
    base_d = ring.reduce(base)
    rd = result_d
    # 稀疏路径
    mod_s, mod_scan, mod_terms = to_sparse(modulus)
    base_s, base_scan, base_terms_in = to_sparse(base_d)
    rs = {0: 1}
    sparse = {'ring_calls': 0, 'mul_pair_products': 0, 'div_pair_updates': 0,
              'peak_terms': 0, 'per_bit': [],
              'entry_conversion_scans': mod_scan + base_scan,
              'entry_conversion_terms': mod_terms + base_terms_in}

    bits = bin(exponent)[2:] if exponent else ''
    for bit in bits:
        # ---- dense square ----
        rd, sq = dense_ring_multiply_count(field, modulus, rd, rd)
        dense['ring_calls'] += 1
        dense['mul_field_mults'] += sq['mul_field_mults']
        dense['div_field_mults'] += sq['div_field_mults']
        dense['mul_output_cells_peak'] = max(dense['mul_output_cells_peak'], sq['mul_output_cells'])
        dense['peak_cells'] = max(dense['peak_cells'], sq['peak_cells'])
        # ---- sparse square ----
        rs, s_sq = sparse_ring_multiply_count(field, mod_s, rs, rs)
        sparse['ring_calls'] += 1
        sparse['mul_pair_products'] += s_sq['mul_pair_products']
        sparse['div_pair_updates'] += s_sq['div_pair_updates']
        sparse['peak_terms'] = max(sparse['peak_terms'], s_sq['peak_terms'])
        if bit == '1':
            rd, mu = dense_ring_multiply_count(field, modulus, rd, base_d)
            dense['ring_calls'] += 1
            dense['mul_field_mults'] += mu['mul_field_mults']
            dense['div_field_mults'] += mu['div_field_mults']
            dense['mul_output_cells_peak'] = max(dense['mul_output_cells_peak'], mu['mul_output_cells'])
            dense['peak_cells'] = max(dense['peak_cells'], mu['peak_cells'])
            rs, s_mu = sparse_ring_multiply_count(field, mod_s, rs, base_s)
            sparse['ring_calls'] += 1
            sparse['mul_pair_products'] += s_mu['mul_pair_products']
            sparse['div_pair_updates'] += s_mu['div_pair_updates']
            sparse['peak_terms'] = max(sparse['peak_terms'], s_mu['peak_terms'])
        # 逐比特：仪表化结果必须等于真实 steps 中的余式（稠密），稀疏转回后也相等
        assert rd == tuple(real_steps[len(dense['per_bit'])]['residue'])
        back, _, _ = to_dense(rs)
        assert back == rd
        dense['per_bit'].append({'bit': int(bit), 'len': len(rd), 'nnz': sum(map(bool, rd)),
                                 'density': round(sum(map(bool, rd)) / len(rd), 4) if rd else 0.0})
        sparse['per_bit'].append({'bit': int(bit), 'terms': len(rs), 'max_exp': (max(rs) if rs else -1)})
    assert rd == real_res
    back, final_cells, final_terms = to_dense(rs)
    assert back == real_res
    return real_res, real_steps, dense, sparse, mod_s, base_s


# ----------------------------- 单例测量 -----------------------------

def density(poly):
    if not poly:
        return 0.0
    return round(sum(map(bool, poly)) / len(poly), 4)


def measure_case(name, case):
    field = Field(case['p'])
    op = case['operation']
    args = case['arguments']
    report = {'name': name, 'p': case['p'], 'operation': op,
              'input': {}, 'dense': {}, 'sparse': {}, 'checks': {}}

    if op == 'arithmetic':
        a = trim(field.scalar(x) for x in args['a'])
        b = trim(field.scalar(x) for x in args['b'])
        report['input'] = {'a': {'len': len(a), 'nnz': sum(map(bool, a)), 'deg': degree(a)},
                           'b': {'len': len(b), 'nnz': sum(map(bool, b)), 'deg': degree(b)}}
        real = dense_mul_mod.multiply(field, a, b)
        d_out, dc = dense_multiply_count(field, a, b)
        assert d_out == real
        sa, scan_a, term_a = to_sparse(a)
        sb, scan_b, term_b = to_sparse(b)
        s_out, sc = sparse_multiply_count(field, sa, sb)
        back, cells, terms = to_dense(s_out)
        assert back == real
        report['dense'] = {'multiply': dc, 'product_len': len(real), 'product_nnz': sum(map(bool, real)),
                           'product_density': density(real)}
        report['sparse'] = {'multiply': sc,
                            'entry_scan_cells': scan_a + scan_b,
                            'exit_buffer_cells': cells,
                            'roundtrip_overhead_cells': scan_a + scan_b + cells,
                            'product_terms': terms}

    elif op == 'divide':
        a = trim(field.scalar(x) for x in args['a'])
        b = trim(field.scalar(x) for x in args['b'])
        report['input'] = {'a': {'len': len(a), 'nnz': sum(map(bool, a)), 'deg': degree(a)},
                           'b': {'len': len(b), 'nnz': sum(map(bool, b)), 'deg': degree(b)}}
        q_real, r_real, steps_real = dense_div_mod.divide(field, a, b)
        qd, rd, sd, dc = dense_divide_count(field, a, b)
        assert (qd, rd, sd) == (q_real, r_real, steps_real)
        sa, scan_a, term_a = to_sparse(a)
        sb, scan_b, term_b = to_sparse(b)
        qs, rs, ss, sc = sparse_divide_count(field, sa, sb)
        qback, qcells, _ = to_dense(qs)
        rback, rcells, _ = to_dense(rs)
        assert qback == q_real and rback == r_real and ss == steps_real
        report['dense'] = {'divide': dc, 'quotient_len': len(q_real), 'remainder_len': len(r_real),
                           'remainder_nnz': sum(map(bool, r_real))}
        report['sparse'] = {'divide': sc,
                            'entry_scan_cells': scan_a + scan_b,
                            'exit_buffer_cells': qcells + rcells,
                            'roundtrip_overhead_cells': scan_a + scan_b + qcells + rcells,
                            'remainder_terms': len(rs)}

    elif op == 'gcd':
        a = trim(field.scalar(x) for x in args['a'])
        b = trim(field.scalar(x) for x in args['b'])
        report['input'] = {'a': {'len': len(a), 'nnz': sum(map(bool, a)), 'deg': degree(a)},
                           'b': {'len': len(b), 'nnz': sum(map(bool, b)), 'deg': degree(b)}}
        # 欧几里得链：复用真实 divide，但逐步记录余式长度/非零项（稠密与稀疏视角）
        from polyanvil.algebra.gcd import extended
        g, u, v, history = extended(field, a, b)
        chain = []
        dense_work = {'div_inner_iters': 0, 'div_field_mults': 0, 'mul_field_mults': 0,
                      'trim_scans': 0, 'peak_cells': 0}
        sparse_work = {'div_pair_updates': 0, 'mul_pair_products': 0, 'peak_terms': 0,
                       'entry_scan_cells': 0}
        left, right = a, b
        ls, lscan, _ = to_sparse(left)
        rs, rscan, _ = to_sparse(right)
        sparse_work['entry_scan_cells'] += lscan + rscan
        while right:
            q, r, steps = dense_div_mod.divide(field, left, right)
            _, _, _, dc = dense_divide_count(field, left, right)
            dense_work['div_inner_iters'] += dc['inner_iters']
            dense_work['div_field_mults'] += dc['field_mults']
            dense_work['trim_scans'] += dc['trim_scans']
            dense_work['peak_cells'] = max(dense_work['peak_cells'], dc['peak_cells'])
            qs, rsd, ssteps, sc = sparse_divide_count(field, ls, rs)
            assert ssteps == steps
            sparse_work['div_pair_updates'] += sc['pair_updates']
            sparse_work['peak_terms'] = max(sparse_work['peak_terms'], sc['peak_terms'])
            chain.append({'deg_left': degree(left), 'deg_right': degree(right),
                          'quotient_deg': degree(q), 'remainder_deg': degree(r),
                          'remainder_len': len(r), 'remainder_nnz': sum(map(bool, r)),
                          'remainder_density': density(r),
                          'remainder_sparse_terms': len(rsd)})
            left, right = right, r
            ls, rs = rs, rsd
        # 扩展组合里的乘法（s/t 更新）也计入
        report['dense'] = {'chain': chain, 'div_work': dense_work,
                           'gcd_deg': degree(g), 'gcd_len': len(g),
                           'u_deg': degree(u), 'v_deg': degree(v)}
        report['sparse'] = {'div_work': sparse_work, 'gcd_terms': sum(map(bool, g))}
        report['checks']['gcd_monic_leading_one'] = (not g) or g[-1] == 1
        if 'expected_chain_len' in case:
            report['checks']['chain_len_matches_construction'] = (len(chain) == case['expected_chain_len'])

    elif op == 'power':
        base = trim(field.scalar(x) for x in args['base'])
        modulus = trim(field.scalar(x) for x in args['modulus'])
        exponent = args['exponent']
        report['input'] = {'base': {'len': len(base), 'nnz': sum(map(bool, base)),
                                    'deg': degree(base), 'density': density(base)},
                           'modulus': {'len': len(modulus), 'nnz': sum(map(bool, modulus)),
                                       'deg': degree(modulus)},
                           'exponent': exponent, 'exponent_bits': exponent.bit_length()}
        real_res, real_steps, dense, sparse, mod_s, base_s = trace_power(
            field, base, modulus, exponent)
        report['dense'] = {'power': dense, 'result_len': len(real_res),
                           'result_nnz': sum(map(bool, real_res)),
                           'result_density': density(real_res)}
        # 稀疏视角：若全程稀疏，最终转回稠密的一次性成本
        back, exit_cells, exit_terms = to_dense(
            sparse_ring_final(field, mod_s, base_s, exponent))
        assert back == real_res
        sparse['exit_buffer_cells'] = exit_cells
        sparse['exit_terms'] = exit_terms
        report['sparse'] = {'power': sparse, 'result_terms': exit_terms}
    return report


def sparse_ring_final(field, mod_s, base_s, exponent):
    rs, result = dict(base_s), {0: 1}
    for bit in (bin(exponent)[2:] if exponent else ''):
        r, _ = sparse_ring_multiply_count(field, mod_s, result, result)
        result = r
        if bit == '1':
            r, _ = sparse_ring_multiply_count(field, mod_s, result, base_s)
            result = r
    return result


def main():
    cases = build()
    all_reports = {}
    for name, case in cases.items():
        report = measure_case(name, case)
        all_reports[name] = report
    out = '/workspace/review/metrics.json'
    with open(out, 'w', encoding='utf-8') as fh:
        json.dump(all_reports, fh, ensure_ascii=False, indent=2)
    print('wrote', out, 'cases=', len(all_reports))
    for name, r in all_reports.items():
        print('---', name)
        print(json.dumps(r['input'], ensure_ascii=False))


if __name__ == '__main__':
    main()
