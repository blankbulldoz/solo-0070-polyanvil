"""过程证据边界的分层演示：同一套内核在不同调用范围内收集到的记录。

四个场景对应计算状态、证据收集、操作层三层职责：
  1. 非首一除法 —— 操作层收集逐次消项；只要结果的内部调用零记录。
  2. 多轮公因式 —— 每轮商余式及嵌套消项；重因子判定复用同一实现而零记录。
  3. 高次余式幂 —— 公开证据只有前缀余式；带追踪的环量出被节省的内部记录。
  4. 交错调用 —— 多个计算状态逐步交错，证据各归其范围，互不混入。

运行：python3 -m examples.evidence
"""
from polyanvil.algebra.field import Field
from polyanvil.algebra.trace import Trace
from polyanvil.algebra.divide import Division, divide
from polyanvil.algebra.gcd import Euclid, extended
from polyanvil.algebra.crt import Merge, merge
from polyanvil.algebra.quotient import QuotientRing
from polyanvil.algebra.power import modular_power
from polyanvil.operations.division import division
from polyanvil.operations.euclid import euclid
from polyanvil.operations.multiplicity import multiplicity
from polyanvil.operations.residue_power import residue_power
from polyanvil.proof.identity import canonical


def measure(entries):
    """记录条数（嵌套子范围一并计入）与规范化字节数。"""
    def count(items):
        total = 0
        for item in items:
            total += 1
            if isinstance(item, dict) and item.get('steps'):
                total += count(item['steps'])
        return total
    return count(entries), len(canonical(entries).encode('utf-8'))


def show(scope, entries):
    count, size = measure(entries)
    print(f'    {scope}：{count} 条记录，规范化后 {size} 字节')
    return count, size


def non_monic_division():
    print('1. 非首一除法（除式首项系数 2，域特征 7）')
    field = Field(7)
    dividend, divisor = (5, 0, 3, 1, 6, 2), (3, 1, 2)
    trace = Trace()
    quotient, remainder = divide(field, dividend, divisor, trace)
    # 操作层发布的正是它创建的范围所收集的记录
    _, result = division(field, {'a': list(dividend), 'b': list(divisor)})
    assert result['steps'] == trace.entries
    assert (result['quotient'], result['remainder']) == (quotient, remainder)
    show('操作层证据范围（逐次消项）', trace.entries)
    print(f'    首条消项 {trace.entries[0]}：因子 = 余式首项 × 首项系数 2 的逆元 4')
    # 同一实现，只要结果的内部调用（请求校验、整除检查）不构造记录
    assert divide(field, dividend, divisor) == (quotient, remainder)
    print('    内部调用（无追踪范围）：商与余式相同，构造记录 0 条')


def multi_round_gcd():
    print('2. 多轮公因式（4 轮辗转相除，域特征 7）')
    field = Field(7)
    a, b = (1, 0, 1, 0, 1, 1), (1, 1, 0, 1)
    trace = Trace()
    gcd, _, _ = extended(field, a, b, trace)
    _, result = euclid(field, {'a': list(a), 'b': list(b)})
    assert result['steps'] == trace.entries
    rounds = len(trace.entries)
    nested = sum(len(entry['steps']) for entry in trace.entries)
    total, size = show('操作层证据范围（轮次 + 嵌套消项）', trace.entries)
    print(f'    {rounds} 条轮次记录各含子范围，嵌套消项共 {nested} 条')
    # 重因子判定调用同一实现：不进入任何证据范围，过程记录全部节省
    assert extended(field, a, b)[0] == gcd
    _, judged = multiplicity(field, {'poly': list(a)})
    assert 'steps' not in judged
    print(f'    重因子判定（无追踪范围）：公因式相同，构造记录 0 条，节省 {total} 条 / {size} 字节')


def high_degree_power():
    print('3. 高次余式幂（模次数 96，指数 45 位，域特征 1009）')
    field = Field(1009)
    modulus = tuple((3 * i * i + 5 * i + 7) % 1009 for i in range(96)) + (1,)
    base, exponent = (2, 3, 5, 7, 11), 2**44 + 10829253
    # 生产范围：环不携带追踪，只有幂运算层的前缀余式进入证据
    bit_trace = Trace()
    residue = modular_power(QuotientRing(field, modulus), base, exponent, bit_trace)
    _, result = residue_power(field, {'base': list(base), 'modulus': list(modulus),
                                      'exponent': exponent})
    assert result['steps'] == bit_trace.entries and result['residue'] == residue
    show('操作层证据范围（二进制前缀余式）', bit_trace.entries)
    # 测量范围：同一实现换成带追踪的环，量出生产范围未分配的内部记录
    deep = Trace()
    assert modular_power(QuotientRing(field, modulus, trace=deep), base, exponent) == residue
    count, size = measure(deep.entries)
    print(f'    内部归约（生产范围不分配）：{count} 条消项记录 / {size} 字节中间空间全部节省')


def interleaved_calls():
    print('4. 交错调用（四个计算状态逐步交错，域特征 7）')
    field = Field(7)
    entries = (((6, 1), (5,)), ((5, 1), (2,)))
    states = [(Division(field, (5, 0, 3, 1, 6, 2), (3, 1, 2)), Trace()),
              (Merge(field, entries), None),
              (Euclid(field, (1, 0, 1, 0, 1, 1), (1, 1, 0, 1)), Trace()),
              (Division(field, (1, 2, 0, 1, 0, 1), (3, 0, 2, 1)), Trace())]
    steps = 0
    while any(not state.done for state, _ in states):
        for state, trace in states:
            if not state.done:
                state.step(trace)
                steps += 1
    (left, t_left), (merging, _), (euclid_state, t_euclid), (right, t_right) = states
    # 交错执行的结果与证据，和各自一次性运行完全一致
    check = Trace()
    assert left.result() == divide(field, (5, 0, 3, 1, 6, 2), (3, 1, 2), check)
    assert t_left.entries == check.entries
    check = Trace()
    assert right.result() == divide(field, (1, 2, 0, 1, 0, 1), (3, 0, 2, 1), check)
    assert t_right.entries == check.entries
    check = Trace()
    assert euclid_state.result() == extended(field, (1, 0, 1, 0, 1, 1), (1, 1, 0, 1), check)
    assert t_euclid.entries == check.entries
    boundary = Trace()
    assert merging.result() == merge(field, entries, boundary)
    assert all(set(record) == {'modulus', 'residue', 'correction'} for record in boundary.entries)
    print(f'    交错推进 {steps} 步：两个除法范围各 {len(t_left.entries)}、{len(t_right.entries)} 条消项，'
          f'公因式范围 {len(t_euclid.entries)} 条轮次，与一次性运行逐条相同')
    print(f'    合并计算交错其间但未持有范围：构造记录 0 条；'
          f'其一次性运行的公开边界也只有 {len(boundary.entries)} 条合并层记录')


if __name__ == '__main__':
    non_monic_division()
    multi_round_gcd()
    high_degree_power()
    interleaved_calls()
    print('证据边界演示通过：各层收集范围与节省空间如上')
