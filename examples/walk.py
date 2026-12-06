"""Bounded demonstrations through the real HTTP interface."""
import json
import sys
from threading import Thread
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from polyanvil.web.server import create_server


def call(port, route, data=None, expected=200):
    request = Request(f'http://127.0.0.1:{port}/anvil/v1/{route}',
                      data=None if data is None else json.dumps(data).encode(),
                      headers={'Content-Type':'application/json'})
    try:
        response = urlopen(request, timeout=10)
    except HTTPError as exc:
        response = exc
    with response:
        payload = json.load(response)
        assert response.status == expected, (response.status, expected, payload)
    return payload


def walkthrough(port, name):
    samples = call(port, 'samples')
    def run(operation, p=None, args=None, expected=200):
        sample = samples[operation]
        return call(port, 'run', {'p': sample['p'] if p is None else p,
                         'operation': operation, 'arguments': sample['arguments'] if args is None else args}, expected)

    if name == 'normalize':
        r = run('normalize')
        assert r['result']['poly'] == [6] and r == run('normalize', 7, {'poly':[6]})
        run('normalize', 9, expected=422)
    elif name == 'arithmetic':
        assert run('arithmetic')['result']['product'] == [4,2,2,1]
        assert run('arithmetic', 5, {'a':[], 'b':[3]})['result']['product'] == []
        run('arithmetic', args={'a':[True],'b':[1]}, expected=422)
    elif name == 'divide':
        result = run('divide')['result']
        assert result['quotient'] == [4,1,3] and result['remainder'] == [3] and result['identity']
        assert run('divide', 5, {'a':[1], 'b':[0,1]})['result']['quotient'] == []
        run('divide', args={'a':[1],'b':[5]}, expected=422)
    elif name == 'gcd':
        result = run('gcd')['result']
        assert result['gcd'] == [1,1] and result['combination'] and result['divides']
        assert run('gcd', args={'a':[], 'b':[]})['result']['gcd'] == []
        run('gcd', args={'a':[1],'b':'bad'}, expected=422)
    elif name == 'evaluate':
        assert [r['y'] for r in run('evaluate')['result']['rows']] == [2,6,4,6,4]
        run('evaluate',args={'poly':[1],'xs':[]}, expected=422)
    elif name == 'interpolate':
        result = run('interpolate')['result']
        assert result['poly'] == [2,1,3] and result['matches']
        assert run('interpolate',args={'points':[[3,4],[0,2],[1,6]]}) == run('interpolate')
        run('interpolate',7,{'points':[[1,2],[8,3]]},422)
    elif name == 'multiplicity':
        assert run('multiplicity')['result']['status'] == 'inseparable'
        assert run('multiplicity', 5, {'poly':[1,2,1]})['result']['status'] == 'repeated'
        assert run('multiplicity', 5, {'poly':[1,1]})['result']['status'] == 'squarefree'
        run('multiplicity', args={'poly':[0]*130}, expected=422)
    elif name == 'power':
        assert run('power')['result']['residue'] == [0,1]
        assert run('power', 5, {'base':[], 'modulus':[2,0,1], 'exponent':0})['result']['residue'] == [1]
        run('power', args={'base':[1],'modulus':[1],'exponent':2}, expected=422)
    elif name == 'power_batch':
        from polyanvil.algebra.field import Field
        from polyanvil.algebra.poly import parse
        from polyanvil.algebra.quotient import QuotientRing
        from polyanvil.algebra.power import modular_power, standalone_cost

        def batch(p=5, args=None, expected=200):
            return run('power_batch', p, args, expected)

        sample_args = samples['power_batch']['arguments']
        shared = batch(args=sample_args)['result']
        # 预算足够：全部五项给出精确结果，按原请求位置返回
        assert shared['completed'] == 5 and shared['required_completed'] == 2
        assert shared['multiplications_used'] == 9 and shared['budget_remaining'] == 0
        positions = [item['position'] for item in shared['items']]
        assert positions == [0, 1, 2, 3, 4]
        ring = QuotientRing(Field(5), parse(Field(5), sample_args['modulus']))
        base = parse(Field(5), sample_args['base'])
        for item, entry in zip(shared['items'], sample_args['exponents']):
            assert item['exponent'] == entry['exponent'] and item['status'] == 'complete'
            # 每项独立用旧单指数算法核对，即便共享平方链证据也不丢失
            expected_residue, _ = modular_power(ring, base, entry['exponent'])
            assert item['residue'] == list(expected_residue)
        # 重复指数各自承担私有乘法，重复计算不计作复用
        dup = [item for item in shared['items'] if item['exponent'] == 17]
        assert dup[0]['multiplications_used'] == 5 and dup[1]['multiplications_used'] == 1
        assert dup[0]['residue'] == dup[1]['residue']
        # 工作量恒等式：逐项记账之和等于真实乘法计数
        assert sum(item['multiplications_used'] for item in shared['items']) == 9
        assert sum(item['accumulations_used'] for item in shared['items']) == 5
        assert len(shared['chain']) == 4
        # 平方链证据可逐步独立核对：chain[i] = chain[i-1]^2
        chain_residues = [shared['base']] + [step['residue'] for step in shared['chain']]
        for step in shared['chain']:
            left = chain_residues[step['left_chain_index']]
            assert step['residue'] == list(ring.multiply(left, left))
        # 每项的私有乘法链也可从共享余式逐步独立核对
        for item in shared['items']:
            if item['exponent'] == 0:
                assert item['residue'] == [1]
                continue
            value = chain_residues[item['anchor_chain_index']]
            for move in item['accumulations']:
                assert move['left_residue'] == value
                assert move['right_residue'] == chain_residues[move['right_chain_index']]
                value = list(ring.multiply(value, chain_residues[move['right_chain_index']]))
                assert move['residue'] == value
            assert item['residue'] == value

        def entry(e, required=False):
            return {'exponent': e, 'required': required}

        # 二进制高位相同：16、17、18 共用同一条平方链，预算 6 全部完成
        same_high = {'base':[0,1], 'modulus':[2,0,1],
                     'exponents':[entry(16), entry(17), entry(18)], 'budget':6}
        result_a = batch(args=same_high)['result']
        assert result_a['completed'] == 3 and result_a['multiplications_used'] == 6
        assert len(result_a['chain']) == 4
        # 高位不同但低位相近：3、11、19 需多次延长平方链，同预算只完成两项
        diff_high = {'base':[0,1], 'modulus':[2,0,1],
                     'exponents':[entry(3), entry(11), entry(19)], 'budget':6}
        result_b = batch(args=diff_high)['result']
        assert result_b['completed'] == 2 and result_b['multiplications_used'] <= 6
        assert result_b['chain'] and result_b['items'][-1]['status'] == 'incomplete'
        # 未完成指数不产生任何确定结果
        assert 'residue' not in result_b['items'][-1]
        assert not result_b['items'][-1].get('accumulations')
        # 小集合核对贪心策略：先做最便宜的 3，再做 11，19 因预算不足搁置
        assert [item['exponent'] for item in result_b['items'] if item['status'] == 'complete'] == [3, 11]
        # 独立成本与共享成本差异可核对
        assert sum(standalone_cost(e) for e in (3, 11, 19)) == 13
        assert result_b['multiplications_used'] < 13

        # 必需指数优先：必需的 19 先于可选的 3 完成，预算不足时必需项也只能搁置
        priority = {'base':[0,1], 'modulus':[2,0,1],
                    'exponents':[entry(19, True), entry(3, False), entry(16, False)], 'budget':3}
        result_p = batch(args=priority)['result']
        assert result_p['required_total'] == 1 and result_p['required_completed'] == 0
        assert result_p['items'][0]['status'] == 'incomplete'
        assert 'residue' not in result_p['items'][0]
        assert [item['exponent'] for item in result_p['items'] if item['status'] == 'complete'] == [3]
        assert result_p['multiplications_used'] == 2 and result_p['budget_remaining'] == 1

        # 零指数与指数 1 不消耗余式环乘法，零预算也能交付
        zeros = {'base':[0,1], 'modulus':[2,0,1],
                 'exponents':[entry(0), entry(1), entry(2, True)], 'budget':0}
        result_z = batch(args=zeros)['result']
        assert [item['status'] for item in result_z['items']] == ['complete', 'complete', 'incomplete']
        assert result_z['items'][0]['residue'] == [1] and result_z['items'][1]['residue'] == [0,1]
        assert result_z['multiplications_used'] == 0 and result_z['completed'] == 2

        # 拒绝路径：字段缺失、布尔错误、预算越界、常数模、空指数组
        run('power_batch', args={'base':[0,1],'modulus':[2,0,1],
                                 'exponents':[entry(3)],'budget':1,'extra':1}, expected=422)
        run('power_batch', args={'base':[0,1],'modulus':[2,0,1],
                                 'exponents':[{'exponent':3,'required':'yes'}],'budget':1}, expected=422)
        run('power_batch', args={'base':[0,1],'modulus':[2,0,1],
                                 'exponents':[entry(3)],'budget':-1}, expected=422)
        run('power_batch', args={'base':[1],'modulus':[1],
                                 'exponents':[entry(2)],'budget':4}, expected=422)
        run('power_batch', args={'base':[0,1],'modulus':[2,0,1],
                                 'exponents':[],'budget':4}, expected=422)
    elif name == 'crt':
        result = run('crt')['result']
        assert result['residue'] == [0,2] and result['matches'] == [True,True]
        run('crt',5,{'constraints':[{'modulus':[1,1],'residue':[1]}, {'modulus':[2,2],'residue':[1]}]},422)
    elif name == 'verify':
        r = run('gcd')
        assert call(port,'verify',r) == r
        r['result']['gcd'] = [1]
        call(port,'verify',r,422)
        # 批量余式幂凭证同样从规范请求完整复算，篡改未完成状态会被拒绝
        batch_receipt = run('power_batch')
        assert call(port,'verify',batch_receipt) == batch_receipt
        batch_receipt['result']['budget_remaining'] += 1
        call(port,'verify',batch_receipt,422)
    elif name == 'compare':
        a = run('multiplicity')
        b = run('multiplicity',5,{'poly':[1,2,1]})
        compared = call(port,'compare',{'left':a,'right':b})
        assert not compared['same_domain'] and any(d['field']=='status' for d in compared['differences'])
        call(port,'compare',{'left':a,'right':run('divide')},422)
    else:
        raise ValueError(name)
    print(f'{name}: 生产流程正常及拒绝路径通过')


if __name__ == '__main__':
    names = ['normalize','arithmetic','divide','gcd','evaluate','interpolate','multiplicity','power','power_batch','crt','verify','compare']
    chosen = sys.argv[1] if len(sys.argv) > 1 else 'all'
    with create_server(0) as server:
        thread = Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            for name in names if chosen == 'all' else [chosen]:
                walkthrough(server.server_port,name)
        finally:
            server.shutdown()
            thread.join()
